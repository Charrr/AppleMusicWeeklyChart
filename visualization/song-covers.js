"use strict";

// Covers exported by ChartVideo.py are local JPEGs, never executable URLs.
// The table uses the same opaque keys for original and replacement IDs.
function parseCoverCatalog(text) {
  const {byId, images} = JSON.parse(text);
  if (!Array.isArray(images) || !images.length ||
      images.some(jpeg => typeof jpeg !== "string" || !/^\/9j\/[A-Za-z0-9+/]+=*$/.test(jpeg)) ||
      !byId || typeof byId !== "object" || Array.isArray(byId) || !Object.keys(byId).length ||
      Object.entries(byId).some(([key, n]) => !/^[0-9a-f]{64}$/.test(key) ||
        !Number.isInteger(n) || n < 0 || n >= images.length)) {
    throw new Error("Invalid song cover file.");
  }
  return {byId, images};
}

async function coverKey(id) {
  const bytes = new TextEncoder().encode(id.toUpperCase());
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(digest, n => n.toString(16).padStart(2, "0")).join("");
}

// Keep large user-supplied cover packs away from the storage quota for
// preferences and charts. The bundled artwork never needs to be stored here.
function storedCovers(catalog) {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open("appleMusicWeeklyChart.artwork", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("covers");
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const db = open.result;
      const tx = db.transaction("covers", catalog ? "readwrite" : "readonly");
      const store = tx.objectStore("covers");
      const request = catalog ? store.put(catalog, "import") : store.get("import");
      tx.oncomplete = () => resolve(request.result);
      tx.onabort = () => reject(tx.error);
      db.close();
    };
  });
}

function createSongCovers(bundled, artwork) {
  const keys = new Map();
  const targets = new WeakMap();
  let extra;
  const src = jpeg => "data:image/jpeg;base64," + jpeg;
  async function source(song) {
    const embedded = artwork[song.cover];
    if (embedded) return src(embedded);
    if (!extra && !bundled) return;
    if (!keys.has(song.id)) keys.set(song.id, coverKey(song.id).catch(() => null));
    const key = await keys.get(song.id);
    const jpeg = extra?.images[extra.byId[key]] ?? bundled?.images[bundled.byId[key]];
    if (jpeg) return src(jpeg);
  }
  function show(image, song) {
    const previous = targets.get(image);
    targets.set(image, song);
    const jpeg = artwork[song.cover];
    if (jpeg) {
      if (previous?.cover !== song.cover) image.src = src(jpeg);
      return;
    }
    if (previous !== song) image.removeAttribute("src");
    if (!extra && !bundled) return;
    source(song).then(url => {
      // A slider drag or a new import can have reused this row already.
      if (targets.get(image) !== song) return;
      if (url) image.src = url;
      else image.removeAttribute("src");
    });
  }
  return {
    show, source,
    get available() { return !!(bundled || extra || artwork.length) },
    async restore() {
      const saved = await storedCovers();
      if (!extra && saved) extra = saved;
    },
    async import(catalog) {
      extra = catalog;
      await storedCovers(catalog);
    }
  };
}
