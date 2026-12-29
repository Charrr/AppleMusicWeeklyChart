"use strict";

const normalizeArtist = name => name.normalize("NFC").trim().replace(/\s+/g, " ");
const artistKey = name => normalizeArtist(name).toLowerCase();

// Keep the file format identical to weekly_chart/artist_rules.py. Never
// accept chart metadata, track IDs or column definitions from a rules file.
function parseArtistRules(text) {
  let data;
  try { data = JSON.parse(text.replace(/^\uFEFF/, "")) }
  catch { throw new Error("Invalid JSON. Check the quotes, commas and brackets.") }
  const keys = ["ARTISTS_TO_IGNORE", "ARTIST_ALIASES", "GROUP_NAMES"];
  if (!data || typeof data !== "object" || Object.keys(data).length !== keys.length ||
      !keys.every(key => Object.hasOwn(data, key))) {
    throw new Error("Expected exactly ARTISTS_TO_IGNORE, ARTIST_ALIASES and GROUP_NAMES.");
  }
  function names(field, entries, allowEmpty = false) {
    if (!Array.isArray(entries) || entries.some(s => typeof s !== "string")) {
      throw new Error(field + " must be an array of names.");
    }
    const list = entries.map(normalizeArtist);
    if (!allowEmpty && list.includes("")) throw new Error(field + " cannot contain empty names.");
    if (new Set(list.map(artistKey)).size !== list.length) throw new Error(field + " contains duplicate names.");
    return list;
  }
  const aliases = data.ARTIST_ALIASES;
  if (!aliases || typeof aliases !== "object" || Array.isArray(aliases) ||
      Object.values(aliases).some(s => typeof s !== "string" || !s.trim())) {
    throw new Error("ARTIST_ALIASES must map names to nonempty names.");
  }
  const sources = names("ARTIST_ALIASES", Object.keys(aliases));
  return {
    ARTISTS_TO_IGNORE: names("ARTISTS_TO_IGNORE", data.ARTISTS_TO_IGNORE, true),
    ARTIST_ALIASES: Object.fromEntries(Object.values(aliases).map((s, i) => [sources[i], normalizeArtist(s)])),
    GROUP_NAMES: names("GROUP_NAMES", data.GROUP_NAMES)
  };
}

function defaultArtistRules({ignore = [], aliases, groups}) {
  return {ARTISTS_TO_IGNORE: ignore, ARTIST_ALIASES: aliases, GROUP_NAMES: groups};
}

function withArtistRules(library, data) {
  const {ARTISTS_TO_IGNORE: ignore, ARTIST_ALIASES: aliases, GROUP_NAMES: groups} = data;
  const aliasMap = new Map(Object.entries(aliases).map(([name, target]) => [artistKey(name), target]));
  const ignored = new Set(ignore.map(artistKey));
  const protectedNames = [...groups, ...Object.keys(aliases)].sort((a, b) => b.length - a.length);
  const singleActs = new Set(protectedNames.map(artistKey));
  const csvRules = {...library.csvRules, ignore, aliases, groups, aliasMap, ignored, protectedNames, singleActs};
  return {...library, csvRules};
}

function canonicalArtist(name, rules) {
  return rules.aliasMap.get(artistKey(name)) ?? normalizeArtist(name);
}

function importLead(credit, rules) {
  const normalized = normalizeArtist(credit);
  const lower = normalized.toLowerCase();
  const group = rules.protectedNames.find(name => lower.startsWith(name.toLowerCase()) &&
    /^(?:$|,| (?:&|feat\.?|ft\.?|featuring) )/.test(lower.slice(name.length)));
  const first = group || normalized.split(/,| (?:&|feat\.?|ft\.?|featuring) /i, 1)[0];
  const name = canonicalArtist(first, rules);
  return {key: artistKey(name), name};
}

function isCollaboration(credit, rules) {
  const name = artistKey(credit);
  if (rules.singleActs.has(name)) return false;
  return /[,，、;；＆×]|\s&\s|\s(?:x|vs\.?|ft\.?|feat\.?|featuring|with)\s|\s\((?:ft\.?|feat\.?|featuring|with)\s/.test(name);
}

function rankEntries(entries, artistsOnly, rules) {
  const top = [], byArtist = new Map();
  let merged = false;
  for (const entry of entries) {
    const name = canonicalArtist(entry.artist, rules);
    const key = artistKey(name);
    if (rules.ignored.has(artistKey(entry.artist)) || rules.ignored.has(key)) continue;
    if (!artistsOnly) {
      // Full track credits stay visible. Only lead-artist colors use aliases.
      top.push({...entry});
      if (top.length === 10) break;
      continue;
    }
    // Drop joint credits before merging aliases. The exported individual
    // rows already include their contributions to collaborations.
    if (isCollaboration(entry.artist, rules)) continue;
    if (byArtist.has(key)) {
      const previous = byArtist.get(key);
      previous.minutes = Math.round((previous.minutes + entry.minutes) * 100) / 100;
      merged = true;
    } else {
      const artist = {id: key, artist: name, title: name, minutes: entry.minutes};
      top.push(artist);
      byArtist.set(key, artist);
    }
  }
  if (merged) top.sort((a, b) => b.minutes - a.minutes);
  return top.slice(0, 10);
}
