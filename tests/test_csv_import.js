"use strict";

const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");
const vm = require("node:vm");

// Load the standalone scripts in the same order as the HTML player.
const player = vm.createContext({TextDecoder, TextEncoder, URLSearchParams});
for (const name of ["artist-colors.js", "artist-rules.js", "csv-import.js", "artist-photos.js"]) {
  vm.runInContext(readFileSync(join(__dirname, "../visualization", name), "utf8"), player);
}
const header = "Track ID,Play Count,Total Played Minutes,Artist - Title\r\n";
const archive = {
  weeks: [{songs: [{id: "a", cover: 0}]}],
  leadArtists: {},
  csvRules: {
    ignore: [],
    header: header.trim().split(","),
    originals: {replacement: "a"},
    groups: ["Tyler, The Creator", "Black Country, New Road", "Years & Years"],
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

test("sorts dates, preserves ties, caps at ten, and tracks rank changes and re-entries", async () => {
  const {weeks, title} = await load(week(2, "a"), week(0, "bcdaefghijk"),
    week(3, "ba"), week(1, "bca"));
  assert.equal(title, "Weekly Top 10");
  assert.equal(weeks[0].heading, "January 9, 2026");
  assert.equal(weeks[0].songs.length, 10);
  assert.equal(weeks[0].songs[3].id, "a");
  assert.deepEqual(Array.from(weeks, week => week.songs.find(song => song.id === "a").rank), [4, 3, 1, 2]);
  assert.equal(weeks[1].songs[2].move, "1");
  assert.equal(weeks[2].songs[0].move, "2");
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

test("the header follows each rolling window, including saved dates across New Year", async () => {
  const song = dates => file("SongChart_" + dates + ".csv", header + "a,3,10,Artist - Song");
  const chart = await load(song("2026.12.25_2026.11.27"), song("2027.01.01_2026.12.04"));
  const [dec, jan] = chart.weeks;
  assert.deepEqual({...player.chartDates(dec, chart, false)},
    {start: "2026.11.27", from: "November 27", to: "December 25, 2026"});
  assert.deepEqual({...player.chartDates(dec, chart, true)},
    {start: "2026.11.27", from: "Nov 27", to: "Dec 25, 2026"});
  assert.equal(jan.start, "2026.12.04");
  const legacy = JSON.parse(JSON.stringify(chart.source));
  for (const week of legacy.weeks) delete week.start;
  const saved = player.readImport(JSON.stringify(legacy), library);
  assert.deepEqual({...player.chartDates(saved.weeks[1], saved.source, true)},
    {start: "2026.12.04", from: "Dec 4, 2026", to: "Jan 1, 2027"});
  assert.equal(player.chartStart({date: "2024.03.07"}, {windowWeeks: 1}), "2024.02.29");
});

test("a partial month keeps its exact start through saving and reopening", async () => {
  const partial = await load(file("ArtistChart_2026.02.01_2026.01.05.csv", "11,A"),
    file("ArtistChart_2026.03.01_2026.02.01.csv", "10,A"));
  const restored = player.readImport(JSON.stringify(partial.source), library);
  assert.equal(restored.unit, "Month");
  assert.equal(player.chartDates(restored.weeks[0], restored.source, false).from, "January 5");
  assert.equal(player.chartStart({date: "2026.01.01"}, {unit: "Month"}), "2025.12.01");
  assert.equal(player.chartStart({date: "2025.01.01"}, {unit: "Year"}), "2024.01.01");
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

test("artist imports skip collaborations before ranking without changing minutes or song credits", async () => {
  const first = file("ArtistChart_2026.01.09_2026.01.02.csv",
    '150,"ROSALÍA, Björk & Yves Tumor"\n130,Björk & ROSALÍA\n120,Björk feat. Yves Tumor\n' +
    '90,ROSALÍA\n88,Björk\n86,Yves Tumor\n80,"Tyler, The Creator"\n79,Years & Years\n' +
    '78,"Black Country, New Road"\n77,"Tyler, The Creator & Guest"\n' +
    '76,A\n75,B\n74,C\n73,D\n72,E');
  const second = file("ArtistChart_2026.01.16_2026.01.09.csv",
    '"ROSALÍA, Björk",110\nBjörk,90\nROSALÍA,88\nYves Tumor,85');
  const chart = await load(first, second);
  const [a, b] = chart.weeks;
  assert.deepEqual(Array.from(a.songs, s => s.title), ["ROSALÍA", "Björk", "Yves Tumor",
    "Tyler, The Creator", "Years & Years", "Black Country, New Road", "A", "B", "C", "D"]);
  assert.equal(a.songs[0].minutes, 90);
  assert.equal(a.songs[9].rank, 10);
  assert.equal(b.songs[0].move, "1");
  assert.equal(b.songs[1].move, "-1");
  assert.equal(Object.keys(chart.leadArtists).length, 10);
  await assert.rejects(load(file(first.name, "20,A & B")), /No individual artists/);
  const song = await load(file(week(0, "").name, header + '1,3,10,"ROSALÍA, Björk & Yves Tumor - Track"'));
  assert.equal(song.weeks[0].songs[0].artist, "ROSALÍA, Björk & Yves Tumor");
});

test("older saved artist charts drop combined entries and recalculate movement", async () => {
  const raw = await load(file("ArtistChart_2026.01.09_2026.01.02.csv", "11,A\n10,B"),
    file("ArtistChart_2026.01.16_2026.01.09.csv", "12,B"));
  raw.weeks[0].songs[0].artist = "A & B";
  const chart = player.readImport(JSON.stringify({...raw, fullRows: false, source: undefined}), library);
  assert.equal(chart.needsRefill, true);
  assert.equal(chart.weeks[0].songs[0].rank, 1);
  assert.equal(chart.weeks[1].songs[0].move, "0");
  assert.deepEqual(Object.keys(chart.leadArtists), ["B"]);
});

const custom = {
  ARTISTS_TO_IGNORE: ["Solo"],
  ARTIST_ALIASES: {"Alias": "Original", "Old Name": "Solo"},
  GROUP_NAMES: ["A & B"]
};
const customLibrary = player.withArtistRules(library, player.parseArtistRules(JSON.stringify(custom)));

test("validates the shared JSON format and rejects invalid replacements", () => {
  const defaults = readFileSync(join(__dirname, "../artist-rules.json"), "utf8");
  assert.equal(JSON.stringify(player.parseArtistRules("\uFEFF" + defaults)), JSON.stringify(JSON.parse(defaults)));
  assert.throws(() => player.parseArtistRules("{"), /Invalid JSON/);
  assert.throws(() => player.parseArtistRules("{}"), /exactly/);
  for (const invalid of [{GROUP_NAMES: ["A", " a "]}, {GROUP_NAMES: [" "]}, {header: []},
    {ARTISTS_TO_IGNORE: [3]}, {ARTIST_ALIASES: []}, {ARTIST_ALIASES: {A: ""}},
    {ARTIST_ALIASES: {A: "B", a: "C"}}]) {
    assert.throws(() => player.parseArtistRules(JSON.stringify({...custom, ...invalid})));
  }
});

test("changing rules refills the top ten, merges aliases and is reversible on reload", async () => {
  const files = [file("ArtistChart_2026.01.09_2026.01.02.csv",
    "100,A & B\n95,A & B & Guest\n90,Solo\n85,Old Name\n80,Original\n70,ALIAS\n" +
    "60,C\n55,D\n50,E\n45,F\n40,G\n35,H\n30,I\n25,J"),
    file("ArtistChart_2026.01.16_2026.01.09.csv", "100,A & B\n90,Alias\n80,Solo")];
  const before = await load(...files);
  assert.equal(before.weeks[0].songs[0].artist, "Solo");
  const changed = player.prepareImport(before.source, customLibrary);
  assert.deepEqual(Array.from(changed.weeks[0].songs, s => s.title),
    ["Original", "A & B", "C", "D", "E", "F", "G", "H", "I", "J"]);
  assert.equal(changed.weeks[0].songs[0].minutes, 150);
  assert.equal(changed.weeks[1].songs[0].move, "1");
  assert.equal(changed.needsRefill, false);
  assert.deepEqual((await player.importCharts(files, customLibrary)).weeks, changed.weeks);
  const saved = new Map();
  player.saveImport({setItem: saved.set.bind(saved)}, "chart", changed);
  assert.deepEqual(player.readImport(saved.get("chart"), customLibrary).weeks, changed.weeks);
  assert.deepEqual(player.readImport(saved.get("chart"), library).weeks, before.weeks);
});

test("song credits stay intact while artist rules update colors, rank, and cover matching", async () => {
  const csv = file(week(0, "").name, header + "0,3,40,solo - Skip\n" +
    "replacement,3,30,A & B & Guest - Title\n2,3,20,Alias feat. Guest - Two\n3,3,10,Original - Three");
  const chart = await player.importCharts([csv], customLibrary);
  const [first, second, third] = chart.weeks[0].songs;
  assert.equal(first.artist, "A & B & Guest");
  assert.equal(first.rank, 1);
  assert.equal(first.cover, 0);
  assert.equal(chart.leadArtists[first.artist].name, "A & B");
  assert.equal(second.artist, "Alias feat. Guest");
  assert.equal(second.color, third.color);
  assert.equal(player.prepareImport(chart.source, library).weeks[0].songs[0].artist, "solo");
});

test("artist pictures use music pages, follow redirects and link back to Commons", async () => {
  const src = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a1/Test.jpg/160px-Test.jpg";
  const page = {title: "Rosalía", description: "Spanish singer-songwriter",
    pageimage: "Test portrait.jpg", thumbnail: {source: src}};
  const query = {redirects: [{from: "Example", to: "Example (band)"}], pages: [
    page, {...page, title: "Example (band)", description: "British rock band"},
    {...page, title: "Other", description: "American city"},
    {...page, title: "Single", description: "Song by a singer"},
    {...page, title: "Unsafe", thumbnail: {source: "https://example.org/avatar.jpg"}},
    {...page, title: "Ambiguous", pageprops: {disambiguation: ""}}
  ]};
  const results = player.matchPortraits(["ROSALÍA", "Example", "Other", "Single", "Unsafe", "Ambiguous"], query);
  assert.deepEqual([...results.keys()], ["ROSALÍA", "Example"]);
  assert.equal(results.get("ROSALÍA").src, src);
  assert.equal(results.get("ROSALÍA").credit, "https://commons.wikimedia.org/wiki/File:Test%20portrait.jpg");
  assert.equal(player.artistInitials("Yves Tumor"), "YT");
  assert.equal(player.artistInitials("Björk"), "B");
  player.fetch = async (url, options) => {
    const request = new URL(url);
    assert.equal(request.origin, "https://en.wikipedia.org");
    assert.equal(request.searchParams.get("pilicense"), "free");
    assert.equal(options.credentials, "omit");
    assert.equal(options.referrerPolicy, "no-referrer");
    assert.ok(request.searchParams.get("titles").startsWith("Example|"));
    return {ok: true, json: async () => ({query})};
  };
  assert.equal((await player.lookupPortraits(["ROSALÍA", "Example"])).size, 2);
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
  assert.doesNotMatch(saved.get("latest"), /Old artist|Old title|2026\.01\.09|"date":"2026\.01\.16"/);
  assert.equal(chart.weeks[0].start, "2026.01.16");
  assert.equal(chart.first, 0);
  assert.deepEqual(Array.from(chart.weeks, w => w.date), dates.slice(3, 5));
  assert.deepEqual(Object.keys(chart.leadArtists), ["Artist"]);
  assert.equal(chart.weeks[0].songs[1].move, "NEW");
  assert.equal(chart.weeks[0].songs[1].rank, 2);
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
