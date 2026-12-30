"use strict";

function artistInitials(name) {
  const words = name.trim().split(/\s+/);
  return [words[0], ...(words.length > 1 ? [words.at(-1)] : [])]
    .map(word => [...word][0]).join("").toUpperCase();
}

function portraitTitles(name) {
  // Wikimedia titles are case sensitive, while credits can be all caps.
  const title = name === name.toUpperCase() ?
    name.toLowerCase().replace(/(^|\s)\p{L}/gu, c => c.toUpperCase()) : name;
  return [...new Set([name, title, ...["singer", "musician", "band", "rapper"].map(role => title + " (" + role + ")")])];
}

function matchPortraits(names, query) {
  const redirects = new Map([...(query.normalized || []), ...(query.redirects || [])]
    .map(entry => [entry.from, entry.to]));
  const pages = new Map(query.pages.map(page => [page.title, page]));
  const photos = new Map();
  for (const name of names) {
    for (let title of portraitTitles(name)) {
      for (let i = 0; i < 3 && redirects.has(title); i++) title = redirects.get(title);
      const page = pages.get(title);
      if (!page?.thumbnail || !page.pageimage || page.pageprops?.disambiguation != null) continue;
      // Avoid unrelated people, albums and places with the same name.
      if (!/\b(singer|songwriter|musician|rapper|vocalist|composer|band|musical (group|duo|act)|rock group|pop group|record producer|DJ)\b/i.test(page.description) ||
          /\b(album|song by|single by|discography|soundtrack)\b/i.test(page.description)) continue;
      if (!/\.(jpe?g|png|webp)$/i.test(page.pageimage) || /logo|signature|wordmark/i.test(page.pageimage)) continue;
      const src = page.thumbnail.source;
      if (!/^https:\/\/(upload|thumb)\.wikimedia\.org\/wikipedia\/commons\//.test(src)) continue;
      photos.set(name, {src, credit: "https://commons.wikimedia.org/wiki/File:" + encodeURIComponent(page.pageimage)});
      break;
    }
  }
  return photos;
}

async function lookupPortraits(names, signal) {
  // Alphabetize each batch. Do not send dates, ranks, minutes or file names.
  const titles = names.flatMap(portraitTitles).sort();
  const params = new URLSearchParams({
    action: "query", format: "json", formatversion: 2, origin: "*", redirects: 1,
    prop: "pageimages|description|pageprops", ppprop: "disambiguation",
    piprop: "name|thumbnail", pithumbsize: 160, pilimit: "max", pilicense: "free",
    titles: titles.join("|")
  });
  const response = await fetch("https://en.wikipedia.org/w/api.php?" + params, {
    signal, credentials: "omit", referrerPolicy: "no-referrer",
    headers: {"Api-User-Agent": "ChartPlayer/1.0 (https://github.com/Charrr/AppleMusicWeeklyChart)"}
  });
  if (!response.ok) throw new Error("Wikipedia unavailable");
  return matchPortraits(names, (await response.json()).query);
}

// Keep requests off the animation loop. Only the currently visible tiles
// matter after a drag, and one tile can represent different artists over time.
function createArtistPhotos() {
  const tiles = new Map(), cache = new Map();
  let timer, pending, stopped = false;
  function display(tile, name, photo) {
    if (!photo) return;
    const image = new Image();
    image.alt = "";
    image.referrerPolicy = "no-referrer";
    image.onload = () => {
      if (stopped || tiles.get(tile) !== name) return;
      const link = document.createElement("a");
      link.href = photo.credit;
      link.rel = "noopener noreferrer";
      link.target = "_blank";
      link.title = name + " · Photo credits and license on Wikimedia Commons";
      link.setAttribute("aria-label", link.title);
      link.append(image);
      tile.replaceChildren(link);
    };
    image.src = photo.src;
  }
  function schedule() {
    if (pending || timer || stopped) return;
    timer = setTimeout(loadVisible, 150);
  }
  async function loadVisible() {
    timer = null;
    const visible = [...tiles].filter(([tile, name]) => !tile.closest("[hidden]") && !cache.has(name));
    // At most six candidate titles per artist, under the API's 50-title limit.
    const names = [...new Set(visible.map(([, name]) => name))].slice(0, 8);
    if (!names.length) return;
    pending = new AbortController();
    const timeout = setTimeout(() => pending.abort(), 8000);
    try {
      const photos = await lookupPortraits(names, pending.signal);
      if (stopped) return;
      for (const name of names) cache.set(name, photos.get(name) || null);
      for (const [tile, name] of tiles) if (photos.has(name)) display(tile, name, photos.get(name));
    } catch {
      // Remain usable offline. Toggling photos or reimporting allows a retry.
      for (const name of names) cache.set(name, null);
    } finally {
      clearTimeout(timeout);
      pending = null;
      schedule();
    }
  }
  return {
    // Export has no on-screen tiles to bind. Reuse earlier lookups and only
    // request missing artists from the exported Top 10s, in the same batches.
    async sources(names, signal) {
      const missing = names.filter(name => !cache.has(name) && name.length <= 100 && !name.includes("|"));
      for (let i = 0; i < missing.length; i += 8) {
        signal.throwIfAborted();
        const batch = missing.slice(i, i + 8);
        try {
          const photos = await lookupPortraits(batch, AbortSignal.any([signal, AbortSignal.timeout(8000)]));
          for (const name of batch) cache.set(name, photos.get(name) || null);
        } catch {
          signal.throwIfAborted();
          break; // Offline. Use initials for any remaining artists.
        }
      }
      return new Map(names.map(name => [name, cache.get(name)?.src]));
    },
    bind(tile, name) {
      if (tiles.get(tile) === name) return;
      tiles.set(tile, name);
      tile.replaceChildren();
      if (name.length > 100 || name.includes("|")) cache.set(name, null);
      if (cache.has(name)) display(tile, name, cache.get(name));
      else schedule();
    },
    stop() {
      stopped = true;
      clearTimeout(timer);
      pending?.abort();
      tiles.clear();
    }
  };
}
