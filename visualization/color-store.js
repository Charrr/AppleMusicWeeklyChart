"use strict";

const COLOR_PREFIX = "appleMusicWeeklyChart.artistColor.";
const COLOR_QUEUE = "appleMusicWeeklyChart.pendingColors.v1";
const validColor = value => typeof value === "string" && /^[0-9a-f]{6}$/i.test(value);

function parseArtistColors(text) {
  const values = JSON.parse(text.replace(/^\uFEFF/, ""))?.ARTIST_COLORS;
  if (!values || typeof values !== "object" || Array.isArray(values)) throw new Error("Missing ARTIST_COLORS.");
  const colors = new Map();
  for (const [artist, value] of Object.entries(values)) {
    const key = artistKey(artist);
    const color = typeof value === "string" && value.replace(/^#/, "");
    if (!key || colors.has(key) || !validColor(color)) throw new Error("Invalid artist or hex color.");
    colors.set(key, color.toUpperCase());
  }
  return colors;
}

function exportArtistColors(colors) {
  const entries = [...colors].sort(([a], [b]) => a.localeCompare(b));
  const values = Object.fromEntries(entries.map(([key, hex]) => [key, "#" + hex]));
  return JSON.stringify({ARTIST_COLORS: values}, null, 2) + "\n";
}

// Preserve the original storage keys, including colors for artists absent from
// this import. Only the private hosted player supplies a sync endpoint.
function createColorStore(storage, endpoint, changed, status) {
  const colors = new Map();
  const pending = new Map();
  let local = !!storage, timer, sending = false;
  try {
    for (let i = 0; i < storage.length; i++) {
      const key = storage.key(i);
      if (!key.startsWith(COLOR_PREFIX)) continue;
      const color = storage.getItem(key);
      if (validColor(color)) colors.set(artistKey(key.slice(COLOR_PREFIX.length)), color.toUpperCase());
    }
    if (endpoint) {
      const queued = JSON.parse(storage.getItem(COLOR_QUEUE) || "{}");
      for (const [key, color] of Object.entries(queued)) {
        if (color === null || validColor(color)) pending.set(key, color);
      }
    }
  } catch { local = false }

  function report() {
    if (endpoint) status("Saving colors…");
    else if (local) status("Colors saved in this browser.");
    else status("Storage unavailable. Download colors to keep a backup.", true);
  }
  function cache(key, color) {
    if (color === null) colors.delete(key);
    else colors.set(key, color);
    try {
      if (color === null) storage.removeItem(COLOR_PREFIX + key);
      else storage.setItem(COLOR_PREFIX + key, color);
    } catch { local = false }
  }
  function saveQueue() {
    try {
      if (pending.size) storage.setItem(COLOR_QUEUE, JSON.stringify(Object.fromEntries(pending)));
      else storage.removeItem(COLOR_QUEUE);
    } catch { local = false }
  }

  // First visits bring over old browser settings. Explicit edits and resets
  // win over older server values. Never undo edits made during a request.
  async function flush() {
    if (!endpoint || sending) return;
    clearTimeout(timer);
    sending = true;
    const sent = new Map(pending);
    const before = new Map(colors);
    try {
      const response = await fetch(endpoint, {
        method: "POST", headers: {"Content-Type": "application/json"},
        credentials: "same-origin", redirect: "error", keepalive: true,
        body: JSON.stringify({saved: Object.fromEntries(before), changes: Object.fromEntries(sent)})
      });
      if (!response.ok) throw new Error();
      const saved = await response.json();
      const entries = Object.entries(saved);
      if (entries.some(([, color]) => color !== null && !validColor(color))) throw new Error();
      for (const [key, color] of sent) if (pending.get(key) === color) pending.delete(key);
      saveQueue();
      let repaint = false;
      for (const [key, color] of entries) {
        if (pending.has(key) || before.get(key) !== colors.get(key) || (colors.get(key) ?? null) === color) continue;
        cache(key, color);
        repaint = true;
      }
      if (repaint) changed();
      if (pending.size) timer = setTimeout(flush, 150);
      else status("Colors saved to your private player.");
    } catch {
      status(local ? "Colors saved in this browser. Private sync will retry." :
        "Couldn’t save colors. Download a backup before leaving.", true);
    } finally { sending = false }
  }
  report();
  return {
    colors, flush,
    save(entries) {
      for (const [key, color] of entries) {
        cache(key, color);
        if (endpoint) pending.set(key, color);
      }
      report();
      if (endpoint) {
        saveQueue();
        clearTimeout(timer);
        timer = setTimeout(flush, 350);
      }
    },
    onStorage(event) {
      if (!event.key?.startsWith(COLOR_PREFIX)) return;
      const key = artistKey(event.key.slice(COLOR_PREFIX.length));
      if (validColor(event.newValue)) colors.set(key, event.newValue.toUpperCase());
      else colors.delete(key);
      pending.delete(key);
      changed();
    }
  };
}
