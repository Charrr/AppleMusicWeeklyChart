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

// Dated players and older browser saves only contain the ending date.
// Always prefer the filename when available, including a partial first month.
function chartStart({start, date}, {windowWeeks = 1, unit}) {
  if (start) return start;
  const day = new Date(date.replaceAll(".", "-") + "T00:00:00Z");
  if (unit === "Month") day.setUTCMonth(day.getUTCMonth() - 1);
  else if (unit === "Year") day.setUTCFullYear(day.getUTCFullYear() - 1);
  else day.setUTCDate(day.getUTCDate() - 7 * windowWeeks);
  return day.toISOString().slice(0, 10).replaceAll("-", ".");
}

function formatHeading({heading}, compact) {
  return compact ? heading.replace(/^([A-Za-z]{3})[a-z]+ /, "$1 ") : heading;
}

function chartDates(week, period, compact) {
  const start = chartStart(week, period);
  const day = new Date(start.replaceAll(".", "-") + "T00:00:00Z");
  const from = day.toLocaleDateString("en-US", {
    month: compact ? "short" : "long", day: "numeric", timeZone: "UTC",
    year: start.slice(0, 4) === week.date.slice(0, 4) ? undefined : "numeric"
  });
  return {start, from, to: formatHeading(week, compact)};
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
  const entries = [];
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
    const artist = artists ? credit : credit.slice(0, separator);
    const title = artists ? credit : credit.slice(separator + 3);
    entries.push({id, artist, title, minutes: Number(value)});
  }
  return entries;
}

function setTrends(weeks) {
  const ranks = weeks.map(week => new Map(week.songs.map(song => [song.id, song.rank])));
  const seen = new Set();
  for (const [i, week] of weeks.entries()) {
    for (const song of week.songs) {
      const before = !week.gap && ranks[i - 1]?.get(song.id);
      song.move = week.gap ? "—" : before ? String(before - song.rank) : seen.has(song.id) ? "RE" : "NEW";
      seen.add(song.id);
    }
  }
}

// The importer can look up artwork, but never sees previous rankings or weeks.
function chartLibrary({csvRules, weeks}) {
  const covers = new Map();
  for (const week of weeks) {
    for (const song of week.songs) if (song.cover != null) covers.set(song.id, song.cover);
  }
  return withArtistRules({csvRules, covers}, defaultArtistRules(csvRules));
}

// Leave source rows intact so changing rules can promote entries below #10.
function prepareImport(source, library) {
  const {csvRules: rules, covers} = library;
  const leadArtists = Object.create(null);
  let needsRefill = false;
  const weeks = source.weeks.map(week => {
    const songs = rankEntries(week.songs, source.artistsOnly, rules);
    if (!source.fullRows && songs.length < week.songs.length) needsRefill = true;
    const ids = new Set(week.songs.map(s => s.id));
    for (const [index, song] of songs.entries()) {
      const lead = leadArtists[song.artist] ??= source.artistsOnly ?
        {name: song.artist, key: song.id} : importLead(song.artist, rules);
      song.rank = index + 1;
      song.color = defaultArtistColor(lead.key);
      if (!source.artistsOnly) {
        const old = Object.hasOwn(rules.originals, song.id) && rules.originals[song.id];
        if (old && !ids.has(old)) song.id = old;
        if (covers.has(song.id)) song.cover = covers.get(song.id);
      }
    }
    if (new Set(songs.map(s => s.id)).size !== songs.length) throw new Error("Ambiguous track replacement.");
    return {...week, songs};
  });
  setTrends(weeks);
  return {...source, source, weeks, first: source.first ?? 0, leadArtists, needsRefill};
}

// Keep the latest selection only. Colors, ranks, photos and movement are derived.
function saveImport(storage, key, data) {
  storage.setItem(key, JSON.stringify(data.source));
}

function readImport(json, library) {
  if (!json) return null;
  const data = JSON.parse(json);
  if (!Array.isArray(data?.weeks) || !data.weeks.length || !data.weeks.every(week =>
    typeof week.date === "string" && Array.isArray(week.songs) &&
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
    const {file, date, start, end} = chart;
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
    weeks.push({date, start, label, heading, songs, gap});
  }
  const chart = prepareImport({...period, weeks, fullRows: true,
    artistsOnly: type === "artistchart", plays: type === "chart"}, library);
  if (!chart.weeks.some(week => week.songs.length)) {
    throw new Error(chart.artistsOnly ? "No individual artists or groups found in these charts." :
      "No songs match your artist rules.");
  }
  chart.skipped = selected.length - charts.length;
  return chart;
}
