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
