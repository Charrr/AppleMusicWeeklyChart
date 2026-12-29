"use strict";

const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");

// Load the same two standalone scripts in the same order as the HTML player.
const player = vm.createContext({TextDecoder, TextEncoder});
for (const name of ["artist-colors.js", "csv-import.js"]) {
  vm.runInContext(readFileSync(join(__dirname, "../visualization", name), "utf8"), player);
}
const header = "Track ID,Play Count,Total Played Minutes,Artist - Title\r\n";
const archive = {
  weeks: [{songs: [{id: "a", cover: 0}]}],
  leadArtists: {},
  csvRules: {
    header: header.trim().split(","),
    originals: {replacement: "a"},
    groups: ["Tyler, The Creator"],
    aliases: {"May Jailer": "Lana Del Rey"}
  }
};
const file = (name, contents) => ({name, async arrayBuffer() { return Buffer.from(contents) }});
const library = player.chartLibrary(archive);
const load = (...files) => player.importCharts(files, library);
const dates = ["2026.01.02", "2026.01.09", "2026.01.16", "2026.01.23", "2026.01.30", "2026.02.06"];
function week(i, ids) {
  return file("SongChart_" + dates[i + 1] + "_" + dates[i] + ".csv",
    header + [...ids].map(id => id + ",3,12.5,Artist - Song " + id).join("\n"));
}

test("sorts dates, preserves ties, caps at ten, and tracks curves and re-entries", async () => {
  const {weeks, title} = await load(week(2, "a"), week(0, "bcdaefghijk"),
    week(3, "ba"), week(1, "bca"));
  assert.equal(title, "Weekly Top 10");
  assert.equal(weeks[0].heading, "January 9, 2026");
  assert.equal(weeks[0].songs.length, 10);
  assert.equal(weeks[0].songs[3].id, "a");
  assert.equal(weeks[1].songs[2].slope, -4 / 3);
  assert.equal(weeks[1].songs[2].move, "1");
  assert.equal(weeks[2].songs[0].slope, 0);
  assert.equal(weeks[3].songs[0].move, "RE");
  assert.equal(weeks[3].songs[1].move, "-1");
});

test("handles BOM, escaped quotes, newlines and full credits while coloring by lead artist", async () => {
  const result = await load(file(week(0, "").name, "\uFEFF" + header +
    '1,3,9.5,"ROSALÍA, Guest - ""歌"", Part 1\r\nPart 2"\r\n' +
    '2,3,9,rosali\u0301a feat. Guest - </script>\r\n' +
    '3,3,8,"Tyler, The Creator & Guest - Title - Remix"\r\n' +
    '4,3,7,May Jailer - Title\r\n'));
  const [a, b, c, d] = result.weeks[0].songs;
  assert.equal(a.title, '"歌", Part 1\r\nPart 2');
  assert.equal(a.artist, "ROSALÍA, Guest");
  assert.equal(a.color, "61F579");
  assert.equal(b.color, a.color);
  assert.equal(b.title, "</script>");
  assert.equal(c.title, "Title - Remix");
  assert.equal(result.leadArtists[c.artist].name, "Tyler, The Creator");
  assert.equal(result.leadArtists[d.artist].key, "lana del rey");
});

test("reuses embedded cover zero and preserves coexisting track versions", async () => {
  const row = "replacement,3,10,Artist - Track\n";
  const {weeks} = await load(week(0, "a"), file(week(1, "").name, header + row),
    file(week(2, "").name, header + row + "a,3,9,Artist - Original"));
  assert.equal(weeks[1].songs[0].move, "0");
  assert.equal(weeks[1].songs[0].cover, 0);
  assert.equal(weeks[2].songs[0].id, "replacement");
  assert.equal(weeks[2].songs[0].cover, undefined);
  assert.equal(weeks[2].songs[1].id, "a");
});

test("rolling files advance weekly, skip companion artists, and break at missing dates", async () => {
  const song = name => file("SongChart_" + name + ".csv", header + "a,3,10,Artist - Song");
  const result = await load(song("2026.01.02_2025.12.05"), song("2026.01.09_2025.12.12"),
    song("2026.01.23_2025.12.26"), file("ArtistChart_2026.01.02_2025.12.05.csv", "55,Name"));
  assert.equal(result.windowWeeks, 4);
  assert.equal(result.skipped, 1);
  assert.equal(result.weeks[1].gap, false);
  assert.equal(result.weeks[2].gap, true);
  assert.equal(result.weeks[2].songs[0].move, "—");
});

test("reads both artist layouts, monthly dates and legacy play counts", async () => {
  const artists = await load(file("ArtistChart_2026.02.01_2026.01.01.csv", "One,13.50"),
    file("ArtistChart_2026.03.01_2026.02.01.csv", "10.8,One"));
  assert.equal(artists.artistsOnly, true);
  assert.equal(artists.unit, "Month");
  assert.equal(artists.weeks[1].songs[0].move, "0");
  const legacy = await load(file("Chart_2026.01.16_2026.01.02.csv", "a,57,Artist - Song"));
  assert.equal(legacy.plays, true);
  assert.equal(legacy.weeks[0].songs[0].minutes, 57);
});

test("reopening a shorter import retains only its dates, artists and movement history", async () => {
  const saved = new Map();
  const storage = {setItem: (key, value) => saved.set(key, value)};
  const replace = async (...files) => player.saveImport(storage, "latest", await load(...files));
  const earlier = file(week(0, "").name, header + "a,3,10,Old artist - Old title");
  await replace(earlier, week(1, "b"), week(2, "ba"), week(3, "a"));
  const reopen = () => player.readImport(saved.get("latest"), library);
  assert.equal(reopen().weeks[2].songs[1].move, "RE");
  await replace(week(3, "a"), week(2, "ba"));
  const chart = reopen();
  assert.equal(saved.size, 1);
  assert.doesNotMatch(saved.get("latest"), /Old artist|Old title|2026\.01\.09|2026\.01\.16/);
  assert.equal(chart.first, 0);
  assert.deepEqual(Array.from(chart.weeks, w => w.date), dates.slice(3, 5));
  assert.deepEqual(Object.keys(chart.leadArtists), ["Artist"]);
  assert.equal(chart.weeks[0].songs[1].move, "NEW");
  assert.equal(chart.weeks[0].songs[1].slope, 0);
  assert.equal(chart.weeks[1].songs[0].move, "1");
  assert.equal(chart.weeks[1].songs[0].cover, 0);
  const previous = saved.get("latest");
  await assert.rejects(replace(week(4, "aa")), /Duplicate track/);
  assert.equal(saved.get("latest"), previous);
});

test("rejects malformed or mixed selections without changing the saved chart", async () => {
  const saved = structuredClone(archive);
  const bad = contents => file(week(1, "").name, contents);
  await assert.rejects(load(), /at least one/);
  await assert.rejects(load(file("wrong.csv", "")), /YYYY.MM.DD/);
  await assert.rejects(load(file("SongChart_2026.02.30_2026.02.23.csv", "")), /invalid chart date/);
  await assert.rejects(load(week(0, "a"), week(0, "b")), /one chart ending/);
  await assert.rejects(load(week(0, "a"), file("SongChart_2026.01.30_2026.01.02.csv", "")), /one chart length/);
  await assert.rejects(load(week(0, "a"), bad("wrong,columns")), /SongChart_2026.01.16.*columns/);
  await assert.rejects(load(week(0, "")), /no entries/);
  await assert.rejects(load(week(1, "aa")), /Duplicate track/);
  await assert.rejects(load(bad(header + 'a,2,4,"Song')), /Unclosed/);
  await assert.rejects(load(bad(header + "a,2,NaN,Artist - Song")), /row 2/);
  assert.deepEqual(archive, saved);
});
