"use strict";

function darkBadge(color) {
  const rgb = color.match(/../g).map(pair => parseInt(pair, 16) / 255);
  const [r, g, b] = rgb.map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const light = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return light < 0.18;
}

function paintRow(row, song) {
  row.style.setProperty("--color", "#" + song.color);
  row.style.setProperty("--rank-ink", darkBadge(song.color) ? "255 255 255" : "0 0 0");
}

// Hue runs clockwise from red at the top. Radius is saturation.
function toHSV(hex) {
  const [r, g, b] = hex.match(/../g).map(pair => parseInt(pair, 16) / 255);
  const v = Math.max(r, g, b);
  const d = v - Math.min(r, g, b);
  if (!d) return {h: 0, s: 0, v};
  const sector = v === r ? (g - b) / d : v === g ? 2 + (b - r) / d : 4 + (r - g) / d;
  return {h: (sector * 60 + 360) % 360, s: d / v, v};
}

function toHex({h, s, v}) {
  return [5, 3, 1].map(offset => {
    const k = (offset + h / 60) % 6;
    const channel = v * (1 - s * Math.max(0, Math.min(k, 4 - k, 1)));
    return Math.round(channel * 255).toString(16).padStart(2, "0");
  }).join("").toUpperCase();
}

// Map the pointer through the centered object-fit: cover crop. Keep original
// image coordinates so the lens and the saved color use the same JPEG pixel.
function chartSampleAt(x, y) {
  for (const row of document.querySelectorAll(".song:not([hidden])")) {
    if (Number(row.style.opacity || 1) < 0.5) continue;
    for (const item of row.querySelectorAll(".rank, .cover img")) {
      const box = item.getBoundingClientRect();
      if (x < box.left || x >= box.right || y < box.top || y >= box.bottom) continue;
      if (item.classList.contains("rank")) return {box, color: row.style.getPropertyValue("--color")};
      // Remote artist photos require the system screen picker.
      if (!item.src.startsWith("data:image/jpeg;") || !item.naturalWidth || !item.naturalHeight) continue;
      const scale = Math.max(box.width / item.naturalWidth, box.height / item.naturalHeight);
      const left = box.left + (box.width - item.naturalWidth * scale) / 2;
      const top = box.top + (box.height - item.naturalHeight * scale) / 2;
      return {box, image: item, x: Math.floor((x - left) / scale), y: Math.floor((y - top) / scale)};
    }
  }
}

function drawSample(ctx, {image, x, y}) {
  const size = ctx.canvas.width;
  const center = Math.floor(size / 2);
  ctx.clearRect(0, 0, size, size);
  ctx.drawImage(image, center - x, center - y);
  const [r, g, b] = ctx.getImageData(center, center, 1, 1).data;
  return "#" + [r, g, b].map(c => c.toString(16).padStart(2, "0")).join("").toUpperCase();
}

function setupMagnifier(sampler, setHex) {
  const lens = $("#sample-lens");
  const zoom = $("#sample-zoom");
  const ctx = zoom.querySelector("canvas").getContext("2d", {willReadFrequently: true});
  const readout = $("#sample-value");
  const controls = sampler.querySelector(".menu-row");
  let sample, pointerX, pointerY;

  function hide() {
    sample = null;
    lens.hidden = true;
  }
  function render() {
    zoom.hidden = !sample.image;
    if (sample.image) sample.color = drawSample(ctx, sample);
    readout.textContent = sample.color;
    lens.style.setProperty("--sample", sample.color);
    lens.hidden = false;
  }
  function preview(event) {
    if (!event.isPrimary) return;
    if (event.target !== sampler) return hide();
    const {clientX: x, clientY: y} = event;
    // A click without movement must keep any one-pixel keyboard adjustments.
    if (sample && x === pointerX && y === pointerY) return;
    sample = chartSampleAt(x, y);
    if (!sample) return hide();
    pointerX = x;
    pointerY = y;
    render();

    // Keep the lens off the cover and clear of the sampling controls.
    const {box} = sample;
    const w = lens.offsetWidth, h = lens.offsetHeight;
    const right = sampler.clientWidth - w - 10;
    const bottom = controls.getBoundingClientRect().top - h - 10;
    let left = Math.max(x + 36, box.right + 12), top = y - h / 2;
    if (left > right) left = Math.min(x - 36, box.left - 12) - w;
    if (left < 10 || event.pointerType === "touch") {
      left = x - w / 2;
      const above = Math.min(y - 40, box.top - 12) - h;
      top = above >= 10 ? above : Math.max(y + 40, box.bottom + 12);
    }
    lens.style.left = Math.round(Math.max(10, Math.min(left, right))) + "px";
    lens.style.top = Math.round(Math.max(10, Math.min(top, bottom))) + "px";
  }
  function accept() {
    if (sample && setHex(sample.color)) sampler.close();
  }
  sampler.addEventListener("pointermove", preview);
  sampler.addEventListener("pointerdown", event => {
    if (!event.isPrimary || event.button !== 0 || event.target !== sampler) return;
    sampler.setPointerCapture(event.pointerId);
    preview(event);
  });
  sampler.addEventListener("pointerup", event => {
    if (!event.isPrimary || !sampler.hasPointerCapture(event.pointerId)) return;
    preview(event);
    accept();
  });
  sampler.addEventListener("keydown", event => {
    if (event.key === "Tab") hide();
    if (!sample?.image) return;
    if (event.key === "Enter") {
      event.preventDefault();
      return accept();
    }
    const {image, x, y} = sample;
    if (event.key === "ArrowLeft") sample.x = Math.max(0, x - 1);
    else if (event.key === "ArrowRight") sample.x = Math.min(image.naturalWidth - 1, x + 1);
    else if (event.key === "ArrowUp") sample.y = Math.max(0, y - 1);
    else if (event.key === "ArrowDown") sample.y = Math.min(image.naturalHeight - 1, y + 1);
    else return;
    event.preventDefault();
    render();
  });
  for (const event of ["pointerleave", "pointercancel", "close"]) sampler.addEventListener(event, hide);
  window.addEventListener("resize", hide);
}

function createColorMenu(repaint) {
  const dialog = $("#colors");
  const select = $("#artist");
  const wheel = $("#wheel");
  const hex = $("#hex");
  const nativeColor = $("#native-color");
  const sampler = $("#sample-chart");
  const screenPicker = $("#sample-screen");
  const brightness = $("#brightness");
  const artists = new Map();
  const endpoint = $('meta[name="color-sync"]')?.content;
  let storage;
  try { storage = window.localStorage } catch {}
  const preferences = createColorStore(storage, endpoint, refreshColors, (message, error) => {
    $("#color-status").textContent = message;
    $("#color-status").classList.toggle("error", !!error);
  });
  window.addEventListener("storage", preferences.onStorage);
  if (endpoint) {
    preferences.flush();
    window.addEventListener("online", preferences.flush);
    window.addEventListener("pagehide", preferences.flush);
    dialog.addEventListener("close", preferences.flush);
  }
  let selected, hsv, sorted, leads;
  function apply(artist, color) {
    artist.color = color;
    for (const song of artist.songs) song.color = color;
  }
  function setData(weeks, leadArtists) {
    selected = null;
    select.replaceChildren();
    leads = leadArtists;
    artists.clear();
    for (const week of weeks) {
      for (const song of week.songs) {
        const {key, name} = leads[song.artist];
        if (!artists.has(key)) artists.set(key, {key, name, original: song.color, songs: []});
        artists.get(key).songs.push(song);
      }
    }
    $("#options").disabled = !artists.size;
    sorted = [...artists.values()].sort((a, b) => a.name.localeCompare(b.name));
    applyPreferences();
  }
  function applyPreferences() {
    for (const artist of sorted) apply(artist, preferences.colors.get(artistKey(artist.key)) ?? artist.original);
  }
  function refreshColors() {
    if (!sorted) return;
    applyPreferences();
    if (selected) chooseArtist();
    repaint();
  }

  function updateControls() {
    const angle = hsv.h * Math.PI / 180;
    $("#picker").style.left = (50 + 50 * hsv.s * Math.sin(angle)) + "%";
    $("#picker").style.top = (50 - 50 * hsv.s * Math.cos(angle)) + "%";
    const hue = Math.round(hsv.h) % 360;
    wheel.setAttribute("aria-valuenow", hue);
    wheel.setAttribute("aria-valuetext", hue + "° hue, " + Math.round(100 * hsv.s) + "% saturation");
    dialog.style.setProperty("--selected", "#" + selected.color);
    nativeColor.value = "#" + selected.color;
    dialog.style.setProperty("--original", "#" + selected.original);
    dialog.style.setProperty("--bright", "#" + toHex({...hsv, v: 1}));
    brightness.value = hsv.v * 100;
    $("#level").textContent = Math.round(hsv.v * 100) + "%";
    if (document.activeElement !== hex) hex.value = "#" + selected.color;
    hex.removeAttribute("aria-invalid");
    $("#reset-color").disabled = selected.color === selected.original;
  }

  function chooseArtist() {
    selected = artists.get(select.value);
    hsv = toHSV(selected.color);
    updateControls();
  }

  function changeColor() {
    const color = toHex(hsv);
    if (selected.color !== color) {
      apply(selected, color);
      preferences.save([[artistKey(selected.key), color === selected.original ? null : color]]);
      repaint();
    }
    updateControls();
  }

  function setHex(value) {
    const color = value.trim().replace(/^#/, "");
    if (!validColor(color)) return false;
    hsv = toHSV(color);
    changeColor();
    return true;
  }
  nativeColor.addEventListener("input", () => setHex(nativeColor.value));

  // Keep the color dialog open so sampling doesn't resume playback. Hide
  // both the dialog and its backdrop so the underlying pixels stay true.
  $("#eyedropper").addEventListener("click", () => {
    screenPicker.hidden = typeof window.EyeDropper !== "function";
    const hasCovers = !!$(".song:not([hidden]) .cover img[src^='data:image/jpeg;']");
    $("#sample-tip").textContent = hasCovers ? "Pick a color from a cover or rank." : "Pick a color from a rank.";
    $("#sample-hint").hidden = !hasCovers;
    $("#sample-hint").textContent = matchMedia("(pointer: coarse)").matches ?
      "Drag to preview · Release to pick" : "Arrow keys to refine · Enter to pick";
    sampler.showModal();
    dialog.classList.add("sampling");
  });
  setupMagnifier(sampler, setHex);
  screenPicker.addEventListener("click", async () => {
    const request = new AbortController();
    sampler.addEventListener("close", () => request.abort(), {once: true});
    try {
      const {sRGBHex} = await new window.EyeDropper().open({signal: request.signal});
      if (sampler.open && !request.signal.aborted && setHex(sRGBHex)) sampler.close();
    } catch (error) {
      if (error.name === "AbortError" || !sampler.open) return;
      screenPicker.hidden = true;
      $("#sample-tip").textContent = "Screen picker unavailable. " + $("#sample-tip").textContent;
    }
  });
  $("#sample-cancel").addEventListener("click", () => sampler.close());
  sampler.addEventListener("close", () => dialog.classList.remove("sampling"));

  $("#export-colors").addEventListener("click", event => {
    event.currentTarget.href = "data:application/json;charset=utf-8," +
      encodeURIComponent(exportArtistColors(preferences.colors));
  });
  $("#import-colors").addEventListener("click", () => $("#colors-file").click());
  $("#colors-file").addEventListener("change", async event => {
    const [file] = event.target.files;
    event.target.value = "";
    if (!file) return;
    try {
      const imported = parseArtistColors(await file.text());
      if (!imported.size) throw new Error();
      preferences.save(imported);
      refreshColors();
      $("#color-result").textContent = "Imported " + imported.size + " artist color" + (imported.size === 1 ? "." : "s.");
    } catch {
      $("#color-result").textContent = "Choose an artist-colors.json backup with six-digit hex colors.";
    }
  });

  function pick(event) {
    const bounds = wheel.getBoundingClientRect();
    const x = 2 * (event.clientX - bounds.left) / bounds.width - 1;
    const y = 2 * (event.clientY - bounds.top) / bounds.height - 1;
    hsv.s = Math.min(1, Math.hypot(x, y));
    if (hsv.s) hsv.h = (Math.atan2(x, -y) * 180 / Math.PI + 360) % 360;
    changeColor();
  }
  wheel.addEventListener("pointerdown", event => {
    if (!event.isPrimary || event.button !== 0) return;
    wheel.setPointerCapture(event.pointerId);
    pick(event);
  });
  wheel.addEventListener("pointermove", event => {
    if (wheel.hasPointerCapture(event.pointerId)) pick(event);
  });
  wheel.addEventListener("keydown", event => {
    const n = event.shiftKey ? 10 : 1;
    if (event.key === "ArrowRight") hsv.h = (hsv.h + n) % 360;
    else if (event.key === "ArrowLeft") hsv.h = (hsv.h - n + 360) % 360;
    else if (event.key === "ArrowUp") hsv.s = Math.min(1, hsv.s + n / 100);
    else if (event.key === "ArrowDown") hsv.s = Math.max(0, hsv.s - n / 100);
    else return;
    event.preventDefault();
    changeColor();
  });
  brightness.addEventListener("input", () => {
    hsv.v = brightness.valueAsNumber / 100;
    changeColor();
  });
  hex.addEventListener("focus", () => hex.select());
  hex.addEventListener("input", () => {
    if (!setHex(hex.value)) hex.setAttribute("aria-invalid", "true");
  });
  hex.addEventListener("blur", () => {
    hex.value = "#" + selected.color;
    hex.removeAttribute("aria-invalid");
  });
  hex.addEventListener("keydown", event => {
    if (event.key === "Enter") hex.blur();
  });
  select.addEventListener("change", chooseArtist);
  $("#reset-color").addEventListener("click", () => {
    hsv = toHSV(selected.original);
    changeColor();
  });
  $("#done").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", event => {
    if (event.target !== dialog) return;
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right ||
        event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
  });

  function group(label, entries) {
    if (!entries.length) return;
    const list = document.createElement("optgroup");
    list.label = label;
    for (const artist of entries) list.append(new Option(artist.name, artist.key));
    select.append(list);
  }
  return {
    setData,
    open(week, song) {
      $("#color-result").textContent = "";
      const current = new Set(week.songs.map(s => leads[s.artist].key));
      select.replaceChildren();
      group("Current chart", [...current].map(key => artists.get(key)));
      group("Other artists", sorted.filter(a => !current.has(a.key)));
      if (song) select.value = leads[song.artist].key;
      chooseArtist();
      dialog.showModal();
    }
  };
}
