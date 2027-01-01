"""Build complete, overlapping weeks from the original play-count snapshots."""

import csv
import json
import math
from datetime import timedelta

from .charts import MIN_PLAYCOUNT, SONG_HEADER, TrackInfo
from .exports import read_removed_duplicates, track_candidates
from .music import get_track_metadata


FOLDERS = {1: "1️⃣周榜", 2: "2️⃣双周榜", 4: "4️⃣四周榜"}


def chart_windows(weeks, start, end):
    """The first date is a baseline. Each successive comparison moves seven days."""
    if weeks < 1:
        raise ValueError("Weeks must be a positive integer.")
    if end < start:
        raise ValueError("End date must be on or after start date.")
    available = (end - start).days // 7
    if available < weeks:
        raise ValueError(f"The date range must cover at least {weeks * 7} days.")
    return [
        (start + timedelta(weeks=i), start + timedelta(weeks=i + weeks))
        for i in range(available - weeks + 1)
    ]


def archived_tracks(path, wanted):
    """Recover whole seconds from song rows. Two-decimal rounding loses at most 0.3s."""
    tracks = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file, strict=True)
        if next(rows, []) != list(SONG_HEADER):
            raise ValueError(f"{path}: unexpected song chart header")
        for row in rows:
            if not row or row[0] not in wanted:
                continue
            try:
                pid, count, minutes, credit = row
                artist, title = credit.split(" - ", 1)
                plays, total = int(count), float(minutes)
                if plays < 1 or total < 0:
                    raise ValueError
                seconds = round(total * 60 / plays)
                if round(seconds * plays / 60, 2) != total:
                    raise ValueError
            except (ValueError, OverflowError) as exc:
                raise ValueError(f"{path}:{rows.line_num}: invalid song row") from exc
            tracks[pid] = TrackInfo(artist, title, seconds)
    return tracks


def load_artist_credits(path):
    if not path.is_file():
        return []
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError(f"{path}: expected a list of artist credits")
    for record in records:
        if not (
            isinstance(record, dict)
            and isinstance(record.get("artist"), str) and record["artist"]
            and isinstance(record.get("minutes"), (float, int))
            and math.isfinite(record["minutes"]) and record["minutes"] > 0
            and isinstance(record.get("plays"), dict) and record["plays"]
            and all(isinstance(n, int) and 0 < n < MIN_PLAYCOUNT for n in record["plays"].values())
        ):
            raise ValueError(f"{path}: invalid artist credit {record!r}")
    return records


def artist_credits(missing, records):
    """Apply exact matches, leaving only unresolved IDs in missing."""
    credits = []
    for record in records:
        group = record["plays"]
        if not group.items() <= missing.items():
            continue
        credits.append((record["artist"], record["minutes"]))
        for pid in group:
            del missing[pid]
    return credits


class TrackCache:
    """Share Music metadata across CsvHelper comparisons, including deleted IDs."""

    def __init__(self, working, progress=print):
        self.all_time = working / "ALL TIME" / "SongChart_Playlist_ALLTIME.csv"
        self.records = load_artist_credits(working / "AllExports" / "archived-artist-minutes.json")
        self.replacements = read_removed_duplicates(
            working / "AllExports" / "removed-duplicates.csv", old_to_new=True
        )
        self.library_ids = {}
        self.tracks = {}
        self.unavailable = set()
        self.progress = progress

    def resolve(self, deltas):
        plays = {pid: n for pid, n in deltas.items() if n > 0}
        needed = plays.keys() - self.tracks.keys() - self.unavailable
        if needed:
            # Music scans the whole library, so include possible replacements in the same scan.
            candidates = {pid: list(track_candidates(pid, self.replacements)) for pid in needed}
            requested = {key for ids in candidates.values() for key in ids}
            found = get_track_metadata(requested)
            self.tracks.update(found)
            for pid in needed - self.tracks.keys():
                for candidate in candidates[pid]:
                    if candidate in found:
                        self.tracks[pid] = found[candidate]
                        self.library_ids[pid] = candidate
                        break
            deleted = needed - self.tracks.keys()
            if deleted and self.all_time.is_file():
                recovered = archived_tracks(self.all_time, deleted)
                self.tracks.update(recovered)
                if recovered:
                    unit = "track" if len(recovered) == 1 else "tracks"
                    self.progress(f"  Recovered {len(recovered)} {unit} from {self.all_time.name}.")
            self.unavailable.update(deleted - self.tracks.keys())

        missing = {pid: plays.pop(pid) for pid in plays.keys() & self.unavailable}
        credits = artist_credits(missing, self.records)
        for artist, minutes in credits:
            self.progress(f"  Using {minutes:.2f} archived minutes for {artist}.")
        for pid, count in sorted(missing.items()):
            unit = "play" if count == 1 else "plays"
            self.progress(f"  Warning: Missing track metadata for {pid}. Skipping {count} {unit}.")
        return plays, self.tracks.__getitem__, credits
