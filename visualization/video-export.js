"use strict";

// Capture the viewport once. H.264 requires even pixel dimensions. Prefer
// exact multiples of the aspect ratio within a 1080p pixel budget.
function videoPlan(w, h, first, last, speed) {
  const fps = 60;
  const limit = Math.min(1920 / Math.max(w, h), Math.sqrt(1920 * 1080 / (w * h)));
  const gcd = (a, b) => b ? gcd(b, a % b) : a;
  const multiple = 2 / gcd(w, h);
  const exact = Math.floor(limit / multiple) * multiple;
  const scale = exact >= 0.8 * limit ? exact : limit;
  const even = n => Math.max(2, 2 * Math.round(n * scale / 2));
  // Match Replay from the first selectable date, including its incoming
  // trails. A single-date import gets one still interval.
  const frames = Math.round(Math.max(1, last - first) * fps / speed);
  return {
    width: even(w), height: even(h), frames, fps, speed,
    position: i => first + (last - first) * i / (frames - 1)
  };
}

async function videoArtwork(scene, signal) {
  const images = new Map();
  if (!scene.cover || (scene.artistsOnly && !portraits)) return images;
  const songs = new Map();
  for (const week of scene.weeks.slice(scene.first)) {
    for (const song of week.songs) songs.set(song.id, song);
  }
  const sources = scene.artistsOnly ?
    await portraits.sources([...songs.values()].map(song => song.artist), signal) : null;
  // Decode before frame zero. A missing or cross-origin image must never
  // taint the canvas or cause a thumbnail to pop in midway through a date.
  const pending = songs.values();
  async function load() {
    for (const song of pending) {
      signal.throwIfAborted();
      const url = sources ? sources.get(song.artist) : await covers.source(song);
      if (!url) continue;
      const image = new Image();
      image.crossOrigin = "anonymous";
      image.referrerPolicy = "no-referrer";
      image.src = url;
      try {
        await image.decode();
        images.set(song.id, image);
      } catch {} // Leave the same initials or note as a missing player tile.
    }
  }
  await Promise.all(Array.from({length: 6}, load));
  return images;
}

// Freeze the responsive layout and colors before any async encoder or image
// work. The live player can resize or rotate without changing the movie.
function videoScene() {
  const chart = $(".chart").getBoundingClientRect();
  const list = $("ol").getBoundingClientRect();
  const {compact, rowHeight, topMargin} = graph;
  const sample = rows.find(row => !row.hidden) || rows[0];
  const size = element => parseFloat(getComputedStyle(element).fontSize);
  const badge = 2 * (chart.left + graph.width - list.left);
  const cover = artistsOnly || covers.available ?
    parseFloat(getComputedStyle(sample.querySelector(".cover")).height) || rowHeight * 0.5 : 0;
  const heading = size($("main h1"));
  const footer = compact ? 54 : Math.max(54, rowHeight);
  const header = Math.max(48, heading * 1.9);
  return {
    ...structuredClone(graph), artistsOnly, plays, first, last,
    title: $("main h1").textContent.trim(), heading, header, footer,
    dates: weeks.map(week => chartDates(week, activeSource, compact)),
    dateSize: size($(".date")),
    viewWidth: document.documentElement.clientWidth, viewHeight: window.innerHeight,
    left: chart.left, right: chart.right, badge, cover, type: size(sample),
    inset: parseFloat(getComputedStyle($("#credit-label")).paddingLeft),
    moveWidth: $(".fields span:nth-child(3)").getBoundingClientRect().width,
    timeWidth: $("#metric").getBoundingClientRect().width,
    chartHeight: topMargin + rowHeight * 10
  };
}

function videoPainter(canvas, scene, images) {
  const ctx = canvas.getContext("2d", {alpha: false});
  const {compact, artistsOnly, plays, weeks, first, last, badge, cover, type, inset, heading,
    left, right, rowHeight, topMargin, chartHeight, header, footer, moveWidth, timeWidth} = scene;
  const content = header + chartHeight + footer;
  const scale = Math.min(canvas.width / scene.viewWidth, canvas.height / Math.max(content, scene.viewHeight));
  const rankX = left + scene.width;
  const creditX = rankX + badge / 2 + inset;
  const moveX = right - timeWidth - moveWidth / 2;
  const ink = "#f9f9ff", muted = "#a9aabe", accent = "#ff526f";
  const background = ctx.createLinearGradient(0, 0, canvas.width, canvas.height);
  background.addColorStop(0, "#15101f");
  background.addColorStop(0.43, "#0a0b13");
  background.addColorStop(1, "#111321");

  const labels = new Map();
  function text(value, x, y, size, weight, color, align = "left", max = Infinity) {
    if (max <= 0) return;
    ctx.font = weight + " " + size + "px system-ui";
    ctx.textAlign = align;
    ctx.fillStyle = color;
    let label = String(value);
    if (Number.isFinite(max)) {
      const key = ctx.font + "|" + max + "|" + label;
      if (!labels.has(key)) {
        if (ctx.measureText(label).width > max) {
          const chars = Array.from(label);
          let start = 0, end = chars.length;
          while (start + 1 < end) {
            const mid = Math.floor((start + end) / 2);
            if (ctx.measureText(chars.slice(0, mid).join("") + "…").width <= max) start = mid;
            else end = mid;
          }
          label = chars.slice(0, start).join("") + "…";
        }
        labels.set(key, label);
      }
      label = labels.get(key);
    }
    ctx.fillText(label, x, y);
  }

  function circle(x, y, radius, color) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.fill();
  }

  function thumbnail(song, y) {
    if (!cover) return;
    const image = images.get(song.id);
    ctx.save();
    ctx.beginPath();
    ctx.roundRect(creditX, y - cover / 2, cover, cover, cover * (artistsOnly ? 0.5 : 0.13));
    ctx.clip();
    ctx.fillStyle = "#" + song.color + "30";
    ctx.fillRect(creditX, y - cover / 2, cover, cover);
    if (image) {
      const {naturalWidth: w, naturalHeight: h} = image;
      const side = Math.min(w, h);
      ctx.drawImage(image, (w - side) / 2, (h - side) * (artistsOnly ? 0.27 : 0.5),
        side, side, creditX, y - cover / 2, cover, cover);
    } else {
      text(artistsOnly ? artistInitials(song.artist) : "♪", creditX + cover / 2, y,
        cover * (artistsOnly ? 0.4 : 0.56), 680, "#" + song.color, "center");
    }
    ctx.restore();
  }

  function paintRow({song, rank, opacity, number = 1}) {
    if (opacity <= 0) return;
    ctx.save();
    ctx.globalAlpha = opacity;
    const y = topMargin + (rank - 0.5) * rowHeight;
    const radius = badge / 2 * (0.45 + 0.55 * number);
    circle(rankX, y, radius + 3, "#0b0b13");
    circle(rankX, y, radius, "#" + song.color);
    ctx.globalAlpha *= number;
    text(song.rank, rankX, y, compact ? 13 : type, 820, darkBadge(song.color) ? "white" : "black", "center");
    ctx.globalAlpha = opacity;

    const change = Number(song.move);
    const arrow = change > 0 ? "▲" : change < 0 ? "▼" : change === 0 ? "—" : song.move;
    const color = change > 0 ? "#5cdead" : change < 0 ? "#ff7188" : song.move === "NEW" ? "#ffcc79" : "#b5b3cf";
    const value = plays ? song.minutes : song.minutes.toFixed(1);
    const detailsY = compact ? y - (artistsOnly ? 8 : 13) : y;
    thumbnail(song, detailsY);
    if (compact) {
      const minutes = value + (plays ? " plays" : " min");
      text(minutes, right, detailsY, 9.5, 520, "#c0bed2", "right");
      text(arrow, right - ctx.measureText(minutes).width - 4, detailsY, 10.5, 720, color, "right");
      const titleY = y + (artistsOnly ? Math.max(10, cover / 2 + 1) : cover / 2 - 6);
      text(song.title, creditX, titleY, type, 680, ink, "left", right - creditX);
      if (!artistsOnly) text(song.artist, creditX, titleY + 13, 11, 500, "#b0b0c4", "left", right - creditX);
    } else {
      const x = creditX + (cover ? cover + inset * 0.7 : 0);
      const room = right - timeWidth - moveWidth - x;
      text(song.title, x, y - (artistsOnly ? 0 : type * 0.47), type, 680, ink, "left", room);
      if (!artistsOnly) text(song.artist, x, y + type * 0.65, Math.max(12, type * 0.76), 500, "#b0b0c4", "left", room);
      text(change ? arrow + " " + Math.abs(change) : arrow, moveX, y, Math.max(11, type * 0.7), 720, color, "center");
      text(value, right, y, type, 620, ink, "right");
    }
    ctx.restore();
  }

  return position => {
    const current = Math.round(position);
    const index = Math.floor(position);
    ctx.fillStyle = background;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.save();
    ctx.translate((canvas.width - scale * scene.viewWidth) / 2, (canvas.height - scale * content) / 2);
    ctx.scale(scale, scale);
    ctx.translate(0, header);
    ctx.textBaseline = "middle";

    // Keep the date and progress visible without the interactive controls.
    const center = -header / 2;
    ctx.strokeStyle = accent;
    ctx.lineCap = "round";
    ctx.lineWidth = heading * 0.095;
    [0.26, 0.68, 0.96, 0.48, 0.8, 0.32].forEach((height, i) => {
      const x = left + (0.06 + i * 0.18) * heading;
      ctx.beginPath();
      ctx.moveTo(x, center - heading * height / 2);
      ctx.lineTo(x, center + heading * height / 2);
      ctx.stroke();
    });
    const titleX = left + 1.4 * heading;
    ctx.letterSpacing = -0.05 * heading + "px";
    text(scene.title, titleX, center, heading, 750, ink);
    const room = right - titleX - ctx.measureText(scene.title).width - 8;
    const {from, to} = scene.dates[current];
    const date = from + " – " + to;
    ctx.font = "700 " + scene.dateSize + "px system-ui";
    ctx.letterSpacing = -0.035 * scene.dateSize + "px";
    ctx.textAlign = "right";
    // Break long ranges at the dash, as in the compact player at New Year.
    if (ctx.measureText(date).width > room) {
      ctx.fillText(from + " –", right, center - scene.dateSize * 0.58, room);
      ctx.fillText(to, right, center + scene.dateSize * 0.58, room);
    } else {
      ctx.fillText(date, right, center);
    }
    ctx.letterSpacing = "0px";
    ctx.save();
    ctx.translate(left, 0);
    paintGraph(ctx, scene, position);
    ctx.restore();
    const small = compact ? 11 : clamp(type * 0.61, 10, 18);
    if (!compact) {
      text("RANK", rankX, topMargin / 2, small, 700, muted, "center");
      text(artistsOnly ? "ARTIST" : "SONG / ARTIST", creditX, topMargin / 2, small, 700, muted);
      text("MOVE", moveX, topMargin / 2, small, 700, muted, "center");
      text(plays ? "PLAYS" : "MINUTES", right, topMargin / 2, small, 700, muted, "right");
    }
    ctx.fillStyle = "#ffffff13";
    for (let i = 1; i <= 10; i++) ctx.fillRect(creditX, topMargin + i * rowHeight - 1, right - creditX, 1);
    for (const item of rowItems(scene, index, position - index)) paintRow(item);

    const rail = chartHeight + footer * 0.32;
    const fraction = first === last ? 1 : (position - first) / (last - first);
    ctx.fillStyle = "#36364a";
    ctx.fillRect(left, rail, right - left, 3);
    ctx.fillStyle = accent;
    ctx.fillRect(left, rail, (right - left) * fraction, 3);
    circle(left + (right - left) * fraction, rail + 1.5, small * 0.4, accent);
    const baseline = chartHeight + footer * 0.72;
    text(formatHeading(weeks[first], compact), left, baseline, small, 500, muted);
    if (first !== last) text(formatHeading(weeks[last], compact), right, baseline, small, 500, muted, "right");
    text(scene.unit + " " + (current - first + 1) + " / " + (last - first + 1),
      (left + right) / 2, baseline, small, 650, ink, "center");
    ctx.restore();
  };
}

async function exportVideo() {
  const dialog = $("#video-dialog");
  if (dialog.open) return;
  const plan = videoPlan(window.innerWidth, window.innerHeight, first, last, playback.speed);
  const resume = playing;
  seek(scrub?.target ?? position);
  const scene = videoScene();
  const controller = new AbortController();
  const {signal} = controller;
  const output = dialog.querySelector("canvas");
  const download = $("#video-download");
  const status = $("#video-status");
  const progress = $("#video-progress");
  const title = $("#video-title");
  const close = $("#video-close");
  title.textContent = "Exporting MP4";
  close.textContent = "Cancel";
  $("#video-info").textContent = [plan.width + " × " + plan.height, "×" + plan.speed,
    Number((plan.frames / plan.fps).toFixed(2)) + " s", "Silent"].join(" · ");
  status.textContent = "Checking video support…";
  progress.hidden = false;
  progress.removeAttribute("value");
  output.width = plan.width;
  output.height = plan.height;
  download.hidden = output.hidden = true;
  close.onclick = () => dialog.close();
  dialog.addEventListener("close", () => {
    controller.abort();
    if (download.href) URL.revokeObjectURL(download.href);
    download.removeAttribute("href");
    output.width = output.height = 0;
    if (resume && !document.hidden) toggle();
  }, {once: true});
  dialog.showModal();
  try {
    const config = await mp4Config(plan);
    signal.throwIfAborted();
    status.textContent = "Preparing artwork…";
    const images = await videoArtwork(scene, signal);
    signal.throwIfAborted();
    const paint = videoPainter(output, scene, images);
    output.hidden = false;
    function update(fraction) {
      progress.value = fraction;
      const label = "Rendering " + Math.floor(fraction * 100) + "%";
      if (status.textContent !== label) status.textContent = label;
    }
    update(0);
    const movie = await encodeMP4(output, plan, config, paint, update, signal);
    signal.throwIfAborted();
    title.textContent = "MP4 ready";
    status.textContent = "If the download didn’t start, use the link below.";
    download.href = URL.createObjectURL(movie);
    download.download = (scene.artistsOnly ? "Top10_Artists_" : "Top10_") +
      scene.weeks[scene.first].date + "_" + scene.weeks[scene.last].date + ".mp4";
    download.hidden = false;
    download.click();
  } catch (error) {
    if (signal.aborted) return;
    title.textContent = "Couldn’t export MP4";
    status.textContent = error.message || "Try a shorter chart or a smaller window.";
    output.hidden = true;
  } finally {
    if (!signal.aborted) {
      progress.hidden = true;
      close.textContent = "Done";
    }
  }
}
