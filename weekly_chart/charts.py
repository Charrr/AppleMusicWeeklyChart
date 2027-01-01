"""Rank songs and artists by estimated listening time, independently of Music."""

import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .artist_rules import ARTIST_ALIASES, ARTISTS_TO_IGNORE, GROUP_NAMES, normalize_name

MIN_PLAYCOUNT = 3
SONG_HEADER = ("Track ID", "Play Count", "Total Played Minutes", "Artist - Title")

# Match the longest known name first, including aliases with punctuation.
_NAMES = "|".join(map(re.escape, sorted((*GROUP_NAMES, *ARTIST_ALIASES), key=len, reverse=True)))
_NAME = rf"(?:{_NAMES}|.+?)" if _NAMES else r".+?"
_CREDIT = re.compile(rf"(?:^|, | & )({_NAME})(?=, | & |$)", re.IGNORECASE)
_LEAD_CREDIT = re.compile(rf"({_NAME})(?=,| (?:&|feat\.?|ft\.?|featuring) |$)", re.IGNORECASE)
_ALIAS_NAMES = {name.casefold(): alias for name, alias in ARTIST_ALIASES.items()}
_IGNORED = {name.casefold() for name in ARTISTS_TO_IGNORE}


def canonical_artist(name):
    name = normalize_name(name)
    return _ALIAS_NAMES.get(name.casefold(), name)


def ignored_artist(name):
    return normalize_name(name).casefold() in _IGNORED or canonical_artist(name).casefold() in _IGNORED


def first_artist_name(credit):
    """Match the first billing, preserving known names like Tyler, The Creator."""
    credit = normalize_name(credit)
    match = _LEAD_CREDIT.match(credit)
    name = match.group(1) if match else credit
    return canonical_artist(name)


def first_artist_key(credit):
    return first_artist_name(credit).casefold()


@dataclass(frozen=True)
class TrackInfo:
    artist: str
    title: str
    seconds: int


def credited_artists(artist):
    """Keep the combined credit and count each individual artist once."""
    artist = normalize_name(artist)
    names = [artist]
    if " & " in artist:
        names.extend(_CREDIT.findall(artist))
    canonical = (canonical_artist(name) for name in names if not ignored_artist(name))
    return list(dict.fromkeys(canonical))


def build_charts(play_counts, lookup, *, progress=None, extra_credits=()):
    """Build both charts, skipping tracks for which lookup returns None."""
    songs = []
    artist_minutes = defaultdict(float)

    played = [(pid, plays) for pid, plays in play_counts if plays > 0]
    if progress:
        unit = "track" if len(played) == 1 else "tracks"
        progress(f"Found {len(played):,} {unit} with new plays.")
    for index, (pid, plays) in enumerate(played, 1):
        track = lookup(pid)
        if track is None:
            if progress:
                unit = "play" if plays == 1 else "plays"
                progress(f"[{index:03d}/{len(played)}] Missing track {pid}. Skipping {plays} {unit}.")
            continue
        minutes = round(track.seconds * plays / 60, 2)
        if progress:
            artist = re.sub(r"[\r\n\t]+", " ", track.artist)
            title = re.sub(r"[\r\n\t]+", " ", track.title)
            unit = "play" if plays == 1 else "plays"
            progress(
                f"[{index:03d}/{len(played)}] {plays} {unit}\t{minutes:.2f} min\t{artist}\t{title}"
            )
        if ignored_artist(track.artist):
            continue
        if plays >= MIN_PLAYCOUNT:
            songs.append((pid, plays, minutes, f"{track.artist} - {track.title}"))
        for artist in credited_artists(track.artist):
            artist_minutes[artist] += minutes

    for artist, minutes in extra_credits:
        for name in credited_artists(artist):
            artist_minutes[name] += minutes

    songs.sort(key=lambda row: row[2], reverse=True)
    ranked = sorted(artist_minutes.items(), key=lambda item: item[1], reverse=True)
    artists = [(f"{minutes:.2f}", artist) for artist, minutes in ranked]
    return songs, artists


def write_csv(path, rows, header=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        if header:
            writer.writerow(header)
        writer.writerows(rows)


def read_pids_from_csv(csv_path):
    with open(csv_path, encoding="utf-8-sig", newline="") as file:
        return [row[0] for row in csv.reader(file) if row and row[0] not in ("", SONG_HEADER[0])]
