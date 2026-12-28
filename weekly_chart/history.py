"""Prepare a Top 10 timeline from the archived weekly song charts."""

import csv
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from .charts import SONG_HEADER
from .exports import read_removed_duplicates


DATE_FORMAT = "%Y.%m.%d"
TRAIL_WEEKS = 4
PALETTE = (
    "FF6188", "58D5FF", "FFC460", "9C91FF", "54E3AE", "FF915A", "E989FF",
    "659AFF", "D1E961", "44E6E0", "FF7770", "7BEB83", "F2ABCD", "C4ABFF", "57BFA2", "FBE488",
)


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
    for rank, row in enumerate(records[:10], 1):
        try:
            pid, _, minutes, credit = row
            artist, title = credit.split(" - ", 1)
            minutes = float(minutes)
            if not math.isfinite(minutes) or minutes < 0:
                raise ValueError
        except ValueError as exc:
            raise ValueError(f"{path}: invalid song at rank {rank}") from exc
        original = originals.get(pid)
        if original and original not in ids:
            pid = original
        songs.append(dict(id=pid, rank=rank, title=title, artist=artist, minutes=minutes))
    if len({s["id"] for s in songs}) != len(songs):
        raise ValueError(f"{path}: ambiguous track replacement")
    return songs


def assign_colors(weeks):
    """Keep long runs recognizable and avoid reusing a color in the same week."""
    appearances = defaultdict(list)
    for index, week in enumerate(weeks):
        for song in week["songs"]:
            appearances[song["id"]].append(index)

    used = [set() for week in weeks]
    colors = {}
    for pid in sorted(appearances, key=lambda key: -len(appearances[key])):
        # A simultaneous appearance matters more than a nearby one.
        concurrent = Counter()
        nearby = Counter()
        for index in appearances[pid]:
            concurrent.update(used[index])
            left = max(0, index - TRAIL_WEEKS)
            right = min(len(weeks), index + TRAIL_WEEKS + 1)
            for other in range(left, right):
                for color in used[other]:
                    nearby[color] += TRAIL_WEEKS + 1 - abs(index - other)
        colors[pid] = min(PALETTE, key=lambda color: (concurrent[color], nearby[color]))
        for index in appearances[pid]:
            used[index].add(colors[pid])
    for week in weeks:
        for song in week["songs"]:
            song["color"] = colors[song["id"]]


def build_timeline(directory, start=None, end=None, duplicates=None):
    """Load prior weeks for accurate re-entry flags and the opening frame's history."""
    originals = read_removed_duplicates(duplicates) if duplicates else {}
    weeks = []
    seen = set()
    previous = {}
    last = None
    first = None
    for path in sorted(Path(directory).glob("SongChart_*.csv")):
        _, to_date, from_date = path.stem.split("_")
        day = chart_date(to_date)
        if end and day > end:
            break
        if day - chart_date(from_date) != timedelta(days=7):
            raise ValueError(f"{path}: expected a seven-day interval")
        if last and day - last != timedelta(days=7):
            raise ValueError(f"{path}: expected the week following {last}")
        if first is None and (not start or day >= start):
            first = len(weeks)

        songs = read_top_ten(path, originals)
        for song in songs:
            pid = song["id"]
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
    weeks = weeks[begin:]
    assign_colors(weeks)
    return dict(first=first - begin, weeks=weeks)
