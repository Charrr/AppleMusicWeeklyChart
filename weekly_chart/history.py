"""Prepare a Top 10 timeline from the archived weekly song charts."""

import csv
import math
from colorsys import hls_to_rgb
from datetime import datetime, timedelta
from pathlib import Path
from zlib import crc32

from .charts import SONG_HEADER, first_artist_key, ignored_artist
from .exports import read_removed_duplicates


DATE_FORMAT = "%Y.%m.%d"
TRAIL_WEEKS = 4


def artist_color(credit):
    """Give each lead artist a stable, bright color independently of the date range."""
    value = crc32(first_artist_key(credit).encode("utf-8"))
    hue = (value % 10000) / 10000
    lightness = 0.66 + (value >> 24) / 255 * 0.10
    return "".join(f"{round(c * 255):02X}" for c in hls_to_rgb(hue, lightness, 0.88))


def chart_date(value):
    return datetime.strptime(value, DATE_FORMAT).date()


def read_top_ten(path, originals):
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file, strict=True)
        if next(rows, []) != list(SONG_HEADER):
            raise ValueError(f"{path}: unexpected song chart header")
        records = [row for row in rows if row]

    ids = {row[0] for row in records}
    if "" in ids or len(ids) != len(records):
        raise ValueError(f"{path}: missing or duplicate track ID")

    # Keep CSV order, including ties. Don't combine two versions charting together.
    songs = []
    for row in records:
        rank = len(songs) + 1
        try:
            pid, _, minutes, credit = row
            artist, title = credit.split(" - ", 1)
            if ignored_artist(artist):
                continue
            minutes = float(minutes)
            if not math.isfinite(minutes) or minutes < 0:
                raise ValueError
        except ValueError as exc:
            raise ValueError(f"{path}: invalid song at rank {rank}") from exc
        original = originals.get(pid)
        if original and original not in ids:
            pid = original
        songs.append(dict(id=pid, rank=rank, title=title, artist=artist, minutes=minutes))
        if len(songs) == 10:
            break
    if len({s["id"] for s in songs}) != len(songs):
        raise ValueError(f"{path}: ambiguous track replacement")
    return songs


def set_slopes(weeks):
    """Match the slope on both sides of each week without overshooting a rank."""
    by_id = [{s["id"]: s for s in week["songs"]} for week in weeks]
    for i, songs in enumerate(by_id):
        for pid, song in songs.items():
            song["slope"] = 0
            if i == 0 or i == len(weeks) - 1:
                continue
            before, after = by_id[i - 1].get(pid), by_id[i + 1].get(pid)
            if before and after:
                left = song["rank"] - before["rank"]
                right = after["rank"] - song["rank"]
                # A harmonic mean gives a continuous tangent on monotone runs.
                # Flatten only at a turn, a level section or a gap.
                if left * right > 0:
                    song["slope"] = 2 * left * right / (left + right)


def build_timeline(directory, start=None, end=None, duplicates=None, *, window_weeks=1, recovered=None):
    """Load prior weeks for accurate re-entry flags and the opening frame's history."""
    originals = read_removed_duplicates(duplicates) if duplicates else {}
    paths = {p.name: p for p in Path(directory).glob("SongChart_*.csv")}
    # Rebuilt charts may fill interior gaps, never replace or extend the archive.
    if recovered is not None and paths:
        earliest, latest = min(paths), max(paths)
        for path in Path(recovered).glob("SongChart_*.csv"):
            if earliest < path.name < latest:
                paths.setdefault(path.name, path)

    weeks = []
    seen = set()
    previous = {}
    last = None
    first = None
    for name in sorted(paths):
        path = paths[name]
        _, to_date, from_date = path.stem.split("_")
        day = chart_date(to_date)
        if end and day > end:
            break
        if day - chart_date(from_date) != timedelta(weeks=window_weeks):
            raise ValueError(f"{path}: expected a {window_weeks * 7}-day interval")
        # A rolling chart covers several weeks but still advances one week at a time.
        if last and day - last != timedelta(days=7):
            raise ValueError(f"{path}: expected the week following {last}")
        if first is None and (not start or day >= start):
            first = len(weeks)

        songs = read_top_ten(path, originals)
        for song in songs:
            pid = song["id"]
            song["color"] = artist_color(song["artist"])
            if pid in previous:
                song["move"] = str(previous[pid] - song["rank"])
            else:
                song["move"] = "RE" if pid in seen else "NEW"
        previous = {s["id"]: s["rank"] for s in songs}
        seen.update(previous)
        weeks.append({
            "date": to_date,
            "label": day.strftime("%b %d").upper(),
            "heading": f"{day:%B} {day.day}, {day.year}",
            "songs": songs,
        })
        last = day

    if first is None:
        raise ValueError(f"No weekly song charts for this date range in {directory}")
    begin = max(0, first - TRAIL_WEEKS)
    set_slopes(weeks)
    title = "Weekly Top 10" if window_weeks == 1 else f"{window_weeks}-Week Top 10"
    return dict(first=first - begin, weeks=weeks[begin:], title=title, windowWeeks=window_weeks)
