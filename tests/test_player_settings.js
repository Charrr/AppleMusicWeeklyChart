"use strict";

const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");
const {webcrypto} = require("node:crypto");

function player(fetch) {
  const context = vm.createContext({fetch, TextEncoder, crypto: webcrypto, setTimeout, clearTimeout});
  for (const script of ["artist-rules", "color-store", "artist-colors", "song-covers", "playback"]) {
    vm.runInContext(readFileSync(join(__dirname, "../visualization", script + ".js"), "utf8"), context);
  }
  return context;
}

function localStorage() {
  const values = new Map();
  return {
    get length() { return values.size },
    key: index => [...values.keys()][index],
    setItem: (key, value) => values.set(key, value),
    getItem: key => values.get(key) ?? null,
    removeItem: key => values.delete(key)
  };
}

const ignore = () => {};
const prefix = "appleMusicWeeklyChart.artistColor.";

test("ranks settle before and after each date, including entries, exits and gaps", () => {
  const {rowItems} = player();
  const weeks = ["bcda", "bea", "a", "ba"].map(ids => ({
    songs: [...ids].map((id, i) => ({id, rank: i + 1}))
  }));
  const byId = weeks.map(week => new Map(week.songs.map(song => [song.id, song])));
  const rows = (index, x) => rowItems({weeks, byId}, index, x);
  for (const gap of [false, true]) {
    weeks[2].gap = gap;
    for (const index of [1, 2]) {
      for (const offset of [-0.1, -0.05, 0, 0.05, 0.1]) {
        const items = offset < 0 ? rows(index - 1, 1 + offset) : rows(index, offset);
        assert.deepEqual(Array.from(items, item => item.song), weeks[index].songs);
        for (const item of items) {
          assert.equal(item.rank, item.song.rank);
          assert.equal(item.opacity, 1);
          assert.equal(item.number ?? 1, 1);
        }
      }
    }
  }
  assert.equal(rows(3, 0).length, 2);
  assert.ok(rows(0, 0.15).find(item => item.song.id === "a").rank < 4);
  assert.ok(rows(0, 0.15).find(item => item.song.id === "c").rank > 2);
  assert.ok(rows(0, 0.85).find(item => item.song.id === "e").rank > 2);
});

test("rank trails follow one cubic between the two 10% holds", () => {
  const {rankProgress, rankPath} = player();
  const path = [];
  rankPath({
    beginPath() {},
    moveTo: (...point) => path.push(point),
    lineTo: (...point) => path.push(point),
    bezierCurveTo: (...points) => path.push(points)
  }, 0, 150, 9, 1);
  assert.deepEqual(path, [[0, 9], [15, 9], [55, 9, 95, 1, 135, 1], [150, 1]]);

  // Evaluate the drawn Bézier independently of the rank interpolation.
  const [x0, y0] = path[1];
  const [x1, y1, x2, y2, x3, y3] = path[2];
  for (let i = 0; i <= 100; i++) {
    const t = i / 100, u = 1 - t;
    const cubic = (a, b, c, d) => u ** 3 * a + 3 * u ** 2 * t * b + 3 * u * t ** 2 * c + t ** 3 * d;
    const time = cubic(x0, x1, x2, x3) / 150;
    assert.ok(Math.abs(cubic(y0, y1, y2, y3) - (9 - 8 * rankProgress(time))) < 1e-10);
  }
  for (const [time, expected] of [[0, 0], [0.1, 0], [0.3, 0.15625], [0.5, 0.5], [0.7, 0.84375], [0.9, 1], [1, 1]]) {
    assert.ok(Math.abs(rankProgress(time) - expected) < 1e-10);
  }
});

test("exit and entry tails ease along the same cubic in opposite directions", () => {
  const {rowItems} = player();
  const weeks = ["out", "in"].map(id => ({songs: [{id, rank: 1}]}));
  const byId = weeks.map(week => new Map(week.songs.map(song => [song.id, song])));
  const rank = x => rowItems({weeks, byId}, 0, x)[0].rank;
  // Rank one changes hands at 0.32. Sample halfway along each moving tail.
  assert.ok(Math.abs(rank(0.21) - (1 + 0.38 / 2)) < 1e-10);
  assert.ok(Math.abs(rank(0.61) - (1 + 0.56 / 2)) < 1e-10);
});

test("speed is the number of dates per second, including at the limits", () => {
  const p = player();
  for (const [speed, ms] of [[0.1, 10000], [0.5, 2000], [1, 1000], [2, 500], [5, 200], [10, 100]]) {
    const clock = p.createPlaybackClock(speed);
    clock.start(6.75, 1000);
    assert.equal(clock.positionAt(995), 6.75);
    assert.equal(clock.positionAt(1000 + ms / 4), 7);
    assert.equal(clock.positionAt(1000 + ms), 7.75);
  }
});

test("live multiplier changes preserve elapsed progress and replay uses the latest speed", () => {
  const clock = player().createPlaybackClock(1);
  clock.start(0, 100);
  clock.setSpeed(5, 1600);
  assert.equal(clock.positionAt(1600), 1.5);
  assert.equal(clock.positionAt(1700), 2);
  clock.setSpeed(0.1, 1800);
  assert.equal(clock.positionAt(1800), 2.5);
  assert.equal(clock.positionAt(6800), 3);
  clock.start(0, 20500);
  assert.equal(clock.positionAt(30500), 1);
});

test("playback starts at ×1 and rounds saved multipliers and old intervals to tenths", () => {
  const p = player();
  assert.equal(p.loadPlaybackSpeed(), 1);
  p.localStorage = localStorage();
  assert.equal(p.loadPlaybackSpeed(), 1);
  p.localStorage.setItem("appleMusicWeeklyChart.secondsBetweenDates", "1.5");
  assert.equal(p.loadPlaybackSpeed(), 0.7);
  p.localStorage.setItem("appleMusicWeeklyChart.playbackSpeed", "1.25");
  assert.equal(p.loadPlaybackSpeed(), 1.3);
  p.localStorage.setItem("appleMusicWeeklyChart.playbackSpeed", "9.99");
  assert.equal(p.loadPlaybackSpeed(), 10);
  p.localStorage.setItem("appleMusicWeeklyChart.playbackSpeed", "5");
  assert.equal(p.loadPlaybackSpeed(), 5);
  p.localStorage.setItem("appleMusicWeeklyChart.playbackSpeed", "0");
  p.localStorage.setItem("appleMusicWeeklyChart.secondsBetweenDates", "bad");
  assert.equal(p.loadPlaybackSpeed(), 1);
});

test("the eyedropper copies visible rank colors and samples only embedded cover pixels", () => {
  const p = player();
  const box = left => ({left, top: 10, right: left + 40, bottom: 50, width: 40, height: 40});
  const badge = {classList: {contains: name => name === "rank"}, getBoundingClientRect: () => box(0)};
  const image = {classList: {contains: () => false}, getBoundingClientRect: () => box(50),
    naturalWidth: 160, naturalHeight: 80, src: "https://example.com/portrait.jpg"};
  const row = {style: {opacity: "1", getPropertyValue: () => "#431ABC"}, querySelectorAll: () => [badge, image]};
  p.document = {querySelectorAll: () => [row]};
  assert.equal(p.chartSampleAt(20, 30).color, "#431ABC");
  assert.equal(p.chartSampleAt(45, 30), undefined);
  assert.equal(p.chartSampleAt(70, 30), undefined);
  image.src = "data:image/jpeg;base64,/9j/AAAA";
  // The wide source is center-cropped to a square. The visible left edge
  // starts at source pixel 40, not the edge of the original JPEG.
  const point = (x, y) => {
    const sample = p.chartSampleAt(x, y);
    assert.equal(sample.image, image);
    return [sample.x, sample.y];
  };
  assert.deepEqual(point(50, 10), [40, 0]);
  assert.deepEqual(point(70, 30), [80, 40]);
  assert.deepEqual(point(89.9, 49.9), [119, 79]);
  assert.equal(p.chartSampleAt(90, 30), undefined);
  image.naturalWidth = 80;
  image.naturalHeight = 160;
  assert.deepEqual(point(50, 10), [0, 40]);
  row.style.opacity = "0";
  assert.equal(p.chartSampleAt(20, 30), undefined);
});

test("the magnifier clears old pixels and reads the exact center of the unscaled artwork crop", () => {
  const p = player();
  const image = {};
  const calls = [];
  const context = {
    canvas: {width: 41},
    clearRect: (...args) => calls.push(["clear", ...args]),
    drawImage: (...args) => calls.push(["draw", ...args]),
    getImageData: (...args) => {
      calls.push(["read", ...args]);
      return {data: [0, 7, 255, 255]};
    }
  };
  assert.equal(p.drawSample(context, {image, x: 80, y: 1}), "#0007FF");
  assert.deepEqual(calls, [
    ["clear", 0, 0, 41, 41], ["draw", image, -60, 19], ["read", 20, 20, 1, 1]
  ]);
});

test("restores legacy overrides, including absent artists, and round trips a color file", () => {
  const p = player();
  const storage = localStorage();
  storage.setItem(prefix + "bjo\u0308rk", "aa11bb");
  storage.setItem(prefix + "unseen", "FF0000");
  storage.setItem("other", "123456");
  const original = p.createColorStore(storage, null, ignore, ignore);
  assert.equal(original.colors.get("björk"), "AA11BB");
  original.save([["new artist", "442288"]]);
  const reopened = p.createColorStore(storage, null, ignore, ignore);
  const backup = p.exportArtistColors(reopened.colors);
  assert.deepEqual(Object.fromEntries(p.parseArtistColors(backup)),
    {"björk": "AA11BB", "new artist": "442288", "unseen": "FF0000"});
  for (const data of [{}, {ARTIST_COLORS: ["#ff0000"]}, {ARTIST_COLORS: {x: 112233}},
    {ARTIST_COLORS: {x: "#ABCDEF", " X ": "0099AA"}}, {ARTIST_COLORS: {x: "#ABC"}}]) {
    assert.throws(() => p.parseArtistColors(JSON.stringify(data)));
  }
});

async function privateSite() {
  const {createChartWorker} = await import("../visualization/site-worker.mjs");
  const site = createChartWorker("<head></head>");
  const files = new Map();
  const BUCKET = {
    async get(key) {
      const file = files.get(key);
      return file && {etag: file.etag, json: async () => JSON.parse(file.text)};
    },
    async put(key, text, {onlyIf}) {
      const current = files.get(key);
      if (current && current.etag !== onlyIf.etagMatches) return null;
      const etag = (current?.etag || 0) + 1;
      files.set(key, {etag, text});
      return {etag};
    }
  };
  return (user, headers = {}) => (path, init = {}) => {
    const request = new Request("https://player.test" + path, {...init,
      headers: {...init.headers, ...(user && {"oai-authenticated-user-id": user}), ...headers}});
    return site.fetch(request, {BUCKET});
  };
}

const endpoint = "/api/artist-colors";
const post = (changes, saved = {}) => ({method: "POST", headers: {"Content-Type": "application/json"},
  body: JSON.stringify({saved, changes})});

test("private sync separates users, accepts only colors and merges concurrent writes", async () => {
  const site = await privateSite();
  const user = site("first");
  assert.match(await (await user("/")).text(), /meta name="color-sync"/);
  assert.equal((await site(null)(endpoint, post({}))).status, 401);
  assert.equal((await site("first", {"sec-fetch-site":"cross-site"})(endpoint, post({}))).status, 403);
  assert.equal((await user(endpoint, post({a:"invalid"}))).status, 400);
  await Promise.all([user(endpoint, post({a:"112233"})), user(endpoint, post({b:"AA2233"}))]);
  assert.deepEqual(await (await user(endpoint, post({}))).json(), {a:"112233", b:"AA2233"});
  assert.deepEqual(await (await site("second")(endpoint, post({}))).json(), {});
});

test("recovers a queued offline change, restores on a clean browser and remembers resets", async () => {
  const site = await privateSite();
  const storage = localStorage();
  storage.setItem(prefix + "legacy", "DEEDEE");
  const offline = player(async () => { throw Error("offline") });
  const first = offline.createColorStore(storage, endpoint, ignore, ignore);
  first.save([["a", "112233"]]);
  await first.flush();
  const online = player(site("user"));
  const reopen = s => online.createColorStore(s, endpoint, ignore, ignore);
  await reopen(storage).flush();
  const fresh = reopen(localStorage());
  await fresh.flush();
  assert.deepEqual(Object.fromEntries(fresh.colors), {a:"112233", legacy:"DEEDEE"});
  fresh.save([["a", null]]);
  await fresh.flush();
  const older = reopen(storage);
  await older.flush();
  assert.deepEqual(Object.fromEntries(older.colors), {legacy:"DEEDEE"});
});

test("a late sync response cannot overwrite a more recent color edit", async () => {
  let reply;
  const p = player(() => new Promise(resolve => { reply = resolve }));
  const store = p.createColorStore(localStorage(), endpoint, ignore, ignore);
  const loading = store.flush();
  store.save([["a","FFFFFF"]]);
  reply(Response.json({a:"000000"}));
  await loading;
  assert.equal(store.colors.get("a"), "FFFFFF");
  const saving = store.flush();
  reply(Response.json({a:"FFFFFF"}));
  await saving;
});

test("song artwork matches opaque IDs, covers at index zero and reused rows", async () => {
  const p = player();
  const key = await p.coverKey("abc");
  assert.equal(key, await p.coverKey("ABC"));
  const catalog = p.parseCoverCatalog(JSON.stringify({byId: {[key]: 0}, images: ["/9j/AAAA"]}));
  const covers = p.createSongCovers(catalog, ["embedded"]);
  assert.equal(await covers.source({id: "abc"}), "data:image/jpeg;base64,/9j/AAAA");
  assert.equal(await covers.source({id: "abc", cover: 0}), "data:image/jpeg;base64,embedded");
  assert.equal(await covers.source({id: "unmatched"}), undefined);
  let loaded;
  const done = new Promise(resolve => { loaded = resolve });
  const image = {
    removeAttribute() { this.value = null },
    set src(value) { this.value = value; loaded(value) },
    get src() { return this.value }
  };
  covers.show(image, {id: "abc"});
  assert.equal(await done, "data:image/jpeg;base64,/9j/AAAA");
  covers.show(image, {id: "abc"});
  covers.show(image, {id: "def", cover: 0});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(image.src, "data:image/jpeg;base64,embedded");
  assert.throws(() => p.parseCoverCatalog(JSON.stringify({byId: {[key]: 0}, images: ["https://example.com"]})));
  assert.throws(() => p.parseCoverCatalog(JSON.stringify({byId: {[key]: 1}, images: ["/9j/AAAA"]})));
});
