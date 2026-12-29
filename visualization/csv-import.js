"use strict";

// Commas and newlines inside quoted credits belong to the same field.
function csvRows(text) {
  const rows = [];
  let row = [], field = "", quoted = false, closed = false;
  for (let i = text.startsWith("\uFEFF") ? 1 : 0; i <= text.length; i++) {
    const c = text[i] ?? "\n";
    if (quoted) {
      if (c !== '"') field += c;
      else if (text[i + 1] === '"') { field += '"'; i++ }
      else { quoted = false; closed = true }
    } else if (c === "," || c === "\n" || c === "\r") {
      if (row.length || field || closed || c === ",") row.push(field);
      if (c !== ",") {
        if (row.length) rows.push(row);
        row = [];
        if (c === "\r" && text[i + 1] === "\n") i++;
      }
      field = "";
      closed = false;
    } else if (closed) throw new Error("Unexpected text after a closing quote.");
    else if (!field && c === '"') quoted = true;
    else field += c;
  }
  if (quoted) throw new Error("Unclosed quoted field.");
  return rows;
}

// Match weekly_chart.history.artist_color for previously unseen lead artists.
function defaultArtistColor(key) {
  let crc = -1;
  for (const byte of new TextEncoder().encode(key)) {
    crc ^= byte;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  const hash = ~crc >>> 0;
  const lightness = 0.66 + (hash >>> 24) / 255 * 0.10;
  const v = lightness + 0.88 * (1 - lightness);
  return toHex({h: hash % 10000 * 0.036, s: 2 * (1 - lightness / v), v});
}

function importLead(credit, rules) {
  const normalized = credit.normalize("NFC").trim().replace(/\s+/g, " ");
  const lower = normalized.toLowerCase();
  const group = rules.groups.find(name => lower.startsWith(name.toLowerCase()) &&
    /^(?:$|,| (?:&|feat\.?|ft\.?|featuring) )/.test(lower.slice(name.length)));
  const name = group || normalized.split(/,| (?:&|feat\.?|ft\.?|featuring) /i, 1)[0];
  const alias = Object.keys(rules.aliases).find(a => a.toLowerCase() === name.toLowerCase());
  const display = alias ? rules.aliases[alias] : name;
  return {key: display.toLowerCase(), name: display};
}

function chartFile(file) {
  const match = /^(SongChart|ArtistChart|Chart)_(\d{4}\.\d{2}\.\d{2})_(\d{4}\.\d{2}\.\d{2})(?:_corrected)?\.csv$/i.exec(file.name);
  if (!match) throw new Error(file.name + " — expected SongChart_END_START.csv with YYYY.MM.DD dates.");
  const [, type, date, start] = match;
  function parse(value) {
    const iso = value.replaceAll(".", "-");
    const day = new Date(iso + "T00:00:00Z");
    if (!Number.isFinite(+day) || day.toISOString().slice(0, 10) !== iso) {
      throw new Error(file.name + " — invalid chart date.");
    }
    return day;
  }
  const end = parse(date);
  const days = (end - parse(start)) / 86400000;
  if (days <= 0) throw new Error(file.name + " — the ending date must come first in the filename.");
  return {file, type: type.toLowerCase(), date, start, end, days};
}

function chartPeriod(charts) {
  const days = charts[0].days;
  if (days % 7 === 0 && charts.every(c => c.days === days)) {
    const n = days / 7;
    return {title: n === 1 ? "Weekly Top 10" : n + "-Week Top 10", unit: "Week", windowWeeks: n};
  }
  // Monthly charts end on the first. The archive begins with a partial month.
  if (charts.every(c => c.end.getUTCDate() === 1 && c.days <= 31 &&
      (c.days >= 28 || c === charts[0] && c.days >= 25))) {
    return {title: "Monthly Top 10", unit: "Month"};
  }
  if (charts.every(c => [365, 366].includes(c.days))) return {title: "Yearly Top 10", unit: "Year"};
  throw new Error("Choose one chart length at a time, for example only weekly or only four-week charts.");
}

function readChart(text, type, rules) {
  const rows = csvRows(text);
  if (type === "songchart") {
    const header = rows.shift();
    if (!header || header.length !== rules.header.length ||
        rules.header.some((name, i) => header[i].trim() !== name)) {
      throw new Error("Expected the columns " + rules.header.join(", ") + ".");
    }
  }
  if (!rows.length) throw new Error("This chart has no entries.");
  const ids = new Set();
  const artists = type === "artistchart";
  // Older artist exports put the name first. Current exports put minutes first.
  const nameFirst = artists && rows.some(row => !Number.isFinite(Number(row[0])));
  const top = [];
  for (const [index, fields] of rows.entries()) {
    const row = index + (type === "songchart" ? 2 : 1);
    const invalid = () => new Error("Invalid " + (artists ? "artist" : "song") + " in row " + row + ".");
    if (fields.length !== (artists ? 2 : type === "chart" ? 3 : 4)) throw invalid();
    const value = fields[artists ? (nameFirst ? 1 : 0) : fields.length - 2].trim();
    if (!/^\d+(?:\.\d+)?$/.test(value) || !Number.isFinite(Number(value))) throw invalid();
    const credit = fields[artists && nameFirst ? 0 : fields.length - 1].trim();
    const separator = credit.indexOf(" - ");
    const id = artists ? credit : fields[0].trim();
    if (!id || (!artists && (separator < 1 || !/^\d+$/.test(fields[1].trim())))) throw invalid();
    if (ids.has(id)) throw new Error("Duplicate " + (artists ? "artist" : "track ID") + " in row " + row + ".");
    ids.add(id);
    if (index >= 10) continue;
    const artist = artists ? credit : credit.slice(0, separator);
    const title = artists ? credit : credit.slice(separator + 3);
    top.push({id, artist, title, minutes: Number(value)});
  }
  // Keep the CSV ordering, including ties and coexisting track versions.
  if (!artists) {
    const originals = new Map(Object.entries(rules.originals));
    for (const song of top) {
      const old = originals.get(song.id);
      if (old && !ids.has(old)) song.id = old;
    }
    if (new Set(top.map(s => s.id)).size !== top.length) throw new Error("Ambiguous track replacement.");
  }
  return top;
}

function setTrends(weeks) {
  const ranks = weeks.map(week => new Map(week.songs.map(song => [song.id, song.rank])));
  const seen = new Set();
  for (const [i, week] of weeks.entries()) {
    for (const song of week.songs) {
      const before = !week.gap && ranks[i - 1]?.get(song.id);
      const after = !weeks[i + 1]?.gap && ranks[i + 1]?.get(song.id);
      song.move = week.gap ? "—" : before ? String(before - song.rank) : seen.has(song.id) ? "RE" : "NEW";
      seen.add(song.id);
      if (before && after) {
        const left = song.rank - before, right = after - song.rank;
        if (left * right > 0) song.slope = 2 * left * right / (left + right);
      }
    }
  }
}

// The importer can look up artwork, but never sees previous rankings or weeks.
function chartLibrary({csvRules, weeks}) {
  const covers = new Map();
  for (const week of weeks) {
    for (const song of week.songs) if (song.cover != null) covers.set(song.id, song.cover);
  }
  return {csvRules, covers};
}

function prepareImport(data, library) {
  const leadArtists = Object.create(null);
  for (const week of data.weeks) {
    for (const [index, song] of week.songs.entries()) {
      const lead = leadArtists[song.artist] ??= importLead(song.artist, library.csvRules);
      song.rank = index + 1;
      song.slope = 0;
      song.color = defaultArtistColor(lead.key);
      if (!data.artistsOnly && library.covers.has(song.id)) song.cover = library.covers.get(song.id);
    }
  }
  setTrends(data.weeks);
  return {...data, first: 0, leadArtists};
}

// Keep a single selection per player. Save only the imported Top 10s, so a
// fresh visit rebuilds colors, artwork references and trends from that range.
function saveImport(storage, key, data) {
  const {title, unit, windowWeeks, artistsOnly, plays} = data;
  const weeks = data.weeks.map(({date, label, heading, gap, songs}) => ({
    date, label, heading, gap,
    songs: songs.map(({id, artist, title, minutes}) => ({id, artist, title, minutes}))
  }));
  storage.setItem(key, JSON.stringify({title, unit, windowWeeks, artistsOnly, plays, weeks}));
}

function readImport(json, library) {
  if (!json) return null;
  const data = JSON.parse(json);
  if (!data.weeks?.length || !data.weeks.every(week =>
    typeof week.date === "string" && week.songs.length && week.songs.length <= 10 &&
    week.songs.every(s => typeof s.id === "string" && typeof s.title === "string" &&
      typeof s.artist === "string" && Number.isFinite(s.minutes)))) {
    throw new Error("Invalid saved chart.");
  }
  return prepareImport(data, library);
}

async function importCharts(files, library) {
  const selected = Array.from(files, chartFile);
  if (!selected.length) throw new Error("Choose at least one dated chart CSV.");
  const type = selected.some(c => c.type === "songchart") ? "songchart" :
    selected.some(c => c.type === "chart") ? "chart" : "artistchart";
  const charts = selected.filter(c => c.type === type).sort((a, b) => a.end - b.end);
  const period = chartPeriod(charts);
  const weeks = [];
  const decoder = new TextDecoder("utf-8", {fatal: true});
  for (const [i, chart] of charts.entries()) {
    const {file, date, end} = chart;
    const prev = charts[i - 1]?.end;
    if (prev && +prev === +end) throw new Error("Choose just one chart ending " + date + ".");
    const gap = i > 0 && (period.unit === "Week" ?
      (end - prev) / 86400000 !== 7 : chart.start !== charts[i - 1].date);
    let songs;
    try {
      songs = readChart(decoder.decode(await file.arrayBuffer()), type, library.csvRules);
    } catch (error) {
      throw new Error(file.name + " — " + error.message);
    }
    const month = end.toLocaleString("en-US", {month: "long", timeZone: "UTC"});
    const label = period.unit === "Year" ? date.slice(0, 4) : month.slice(0, 3).toUpperCase() + " " + date.slice(-2);
    const heading = month + " " + end.getUTCDate() + ", " + end.getUTCFullYear();
    weeks.push({date, label, heading, songs, gap});
  }
  return prepareImport({...period, weeks, artistsOnly: type === "artistchart",
    plays: type === "chart", skipped: selected.length - charts.length}, library);
}
