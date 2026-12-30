"use strict";

// At ×1, one second advances the chart by one date. Anchor speed changes
// at the current fractional position so the chart never jumps or rewinds.
function createPlaybackClock(speed) {
  let anchor = 0, started = 0;
  function start(position, now) {
    anchor = position;
    started = now;
  }
  function positionAt(now) {
    return anchor + Math.max(0, now - started) * speed / 1000;
  }
  function setSpeed(value, now) {
    start(positionAt(now), now);
    speed = value;
  }
  return {start, positionAt, setSpeed, get speed() { return speed }};
}

const clamp = (n, low, high) => Math.max(low, Math.min(high, n));
const smooth = n => n * n * (3 - 2 * n);

// Only vertical motion pauses. Dates and the playhead advance uniformly.
// Short quadratic ramps around a steady glide keep the peak speed near
// the old cubic's 1.5 ranks per interval for a one-rank change.
const nodePadding = 0.1;
const ramp = 0.12;
const travel = 1 - 2 * nodePadding - ramp;

function rankProgress(x) {
  const t = Math.max(0, Math.min(x, 1 - x) - nodePadding);
  const distance = t < ramp ? t * t / (2 * ramp) : t - ramp / 2;
  const fraction = distance / travel;
  return x < 0.5 ? fraction : 1 - fraction;
}

// Linear x coordinates on each piece let the rank badge follow this path
// exactly, including the flat section on either side of each date.
function rankPath(ctx, x, step, start, end) {
  const flat = step * nodePadding;
  const ease = step * ramp;
  const rise = (end - start) * ramp / (2 * travel);
  const from = x + flat, to = x + step - flat;
  ctx.beginPath();
  ctx.moveTo(x, start);
  ctx.lineTo(from, start);
  ctx.quadraticCurveTo(from + ease / 2, start, from + ease, start + rise);
  ctx.lineTo(to - ease, end - rise);
  ctx.quadraticCurveTo(to - ease / 2, end, to, end);
  ctx.lineTo(x + step, end);
}

const handoff = rank => 0.32 + (rank - 1) * 0.04;
const drop = (rank, entering) => rank === 10 ? 0.32 : entering ? 0.56 : 0.38;

// Continuing songs follow their curves. Stagger entries and exits by rank so
// a complete turnover never blanks the whole list during playback.
function rowItems({weeks, byId}, index, x) {
  // The entire row, including its number and opacity, settles at the node.
  if (x <= nodePadding || x >= 1 - nodePadding) {
    return weeks[index + Math.round(x)].songs.map(song => ({song, rank: song.rank, opacity: 1}));
  }
  const items = [];
  const progress = rankProgress(x);
  for (const song of weeks[index].songs) {
    const next = !weeks[index + 1].gap && byId[index + 1].get(song.id);
    if (next) {
      const rank = song.rank + (next.rank - song.rank) * progress;
      const number = song.rank === next.rank ? 1 : smooth(clamp((Math.abs(x - 0.5) - 0.18) / 0.15, 0, 1));
      items.push({song: x < 0.5 ? song : next, rank, opacity: 1, number});
    }
  }
  for (const entering of [false, true]) {
    const other = byId[entering ? index : index + 1];
    for (const song of weeks[entering ? index + 1 : index].songs) {
      if (!weeks[index + 1].gap && other.has(song.id)) continue;
      const at = handoff(song.rank);
      const elapsed = entering ? 1 - x : x;
      const duration = entering ? 1 - at : at;
      const t = (elapsed - nodePadding) / (duration - nodePadding);
      if (t >= 1) continue;
      const rank = song.rank + drop(song.rank, entering) * t * t;
      items.push({song, rank, opacity: 1 - smooth(clamp((t - 0.77) / 0.23, 0, 1))});
    }
  }

  items.forEach((item, i) => {
    for (let j = 0; j < i; j++) {
      const distance = Math.abs(item.rank - items[j].rank);
      item.opacity *= 1 - items[j].opacity * (1 - smooth(clamp((distance - 0.65) / 0.32, 0, 1)));
    }
  });
  return items;
}

const speedKey = "appleMusicWeeklyChart.playbackSpeed";
const roundSpeed = value => Math.round(value * 10) / 10;

function loadPlaybackSpeed() {
  try {
    const saved = Number(localStorage.getItem(speedKey));
    if (saved >= 0.1 && saved <= 10) return roundSpeed(saved);
    // Keep an existing preference from the seconds-based player.
    const seconds = Number(localStorage.getItem("appleMusicWeeklyChart.secondsBetweenDates"));
    if (seconds >= 0.1 && seconds <= 10) return roundSpeed(1 / seconds);
  } catch {}
  return 1;
}

function setupPlaybackSpeed() {
  const button = $("#speed");
  const dialog = $("#speed-dialog");
  const slider = $("#speed-slider");
  const field = $("#multiplier");
  const presets = dialog.querySelectorAll(".speed-presets button");
  const initial = loadPlaybackSpeed();
  const clock = createPlaybackClock(initial);

  function update(speed, source) {
    const value = roundSpeed(speed);
    const duration = Number((1 / value).toFixed(2));
    if (source !== field || speed !== value) field.value = value;
    slider.value = value;
    slider.setAttribute("aria-valuetext", value + " times normal speed");
    button.textContent = "×" + value;
    button.title = "Playback speed · " + button.textContent;
    button.setAttribute("aria-label", button.title);
    $("#date-duration").textContent = duration + " s between dates";
    for (const preset of presets) preset.setAttribute("aria-pressed", Number(preset.value) === value);
    if (source) {
      clock.setSpeed(value, performance.now());
      try { localStorage.setItem(speedKey, String(value)) } catch {}
    }
  }
  update(initial);
  slider.addEventListener("input", () => update(slider.valueAsNumber, slider));
  for (const preset of presets) {
    preset.addEventListener("click", () => update(Number(preset.value), preset));
  }
  field.addEventListener("input", () => {
    const value = field.valueAsNumber;
    if (value >= 0.1 && value <= 10) update(value, field);
  });

  function close() {
    dialog.close();
    button.setAttribute("aria-expanded", "false");
  }
  button.addEventListener("click", () => {
    if (dialog.open) return close();
    field.value = slider.value;
    button.setAttribute("aria-expanded", "true");
    dialog.show();
  });
  dialog.addEventListener("keydown", event => {
    if (event.key !== "Escape" && !(event.key === "Enter" && event.target.tagName === "INPUT")) return;
    event.preventDefault();
    if (event.key === "Enter" && !field.reportValidity()) return;
    close();
    button.focus();
  });
  for (const name of ["pointerdown", "focusin"]) {
    document.addEventListener(name, event => {
      if (dialog.open && !dialog.contains(event.target) && event.target !== button) close();
    });
  }
  return clock;
}
