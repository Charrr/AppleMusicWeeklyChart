"""Render archived weekly or rolling Top 10s as a silent movie or an interactive chart."""

import argparse
import csv
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

from weekly_chart.charts import first_artist_key, first_artist_name
from weekly_chart.exports import read_removed_duplicates
from weekly_chart.history import build_timeline, chart_date
from weekly_chart.rolling import FOLDERS


ROOT = Path(__file__).resolve().parent
WORKING = ROOT / "WorkingFolder"


def load_artwork(tracks):
    """Request only the charted tracks from the read-only local Music library."""
    if sys.platform != "darwin" or not tracks:
        return {}
    try:
        result = subprocess.run(
            ["swift", ROOT / "visualization" / "Artwork.swift"],
            input=json.dumps(tracks).encode(), stdout=subprocess.PIPE, check=True,
        )
        return json.loads(result.stdout)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"Warning: exporting without album covers ({exc}).", file=sys.stderr)
        return {}


def add_artwork(timeline, duplicates):
    """Embed each distinct thumbnail once, even when an album spans many weeks."""
    visible = timeline["weeks"][timeline["first"]:]
    tracks = {}
    for week in visible:
        for song in week["songs"]:
            pid = song["id"]
            tracks[pid] = dict(id=pid, title=song["title"], artist=song["artist"], replacements=[])
    for replacement, original in read_removed_duplicates(duplicates).items():
        if original in tracks:
            tracks[original]["replacements"].append(replacement)

    images = load_artwork(list(tracks.values()))
    indexes = {}
    for week in visible:
        for song in week["songs"]:
            image = images.get(song["id"])
            if image:
                song["cover"] = indexes.setdefault(image, len(indexes))
    timeline["artwork"] = list(indexes)
    print(f"Found album covers for {len(images)} of {len(tracks)} tracks.", flush=True)


def write_player(timeline, output):
    """Make a standalone page that can be opened locally, including offline."""
    sources = ROOT / "visualization"
    template = (sources / "player.html").read_text(encoding="utf-8")
    template = template.replace("__ARTIST_COLORS__", (sources / "artist-colors.js").read_text(encoding="utf-8"))
    template = template.replace("__CHART_TITLE__", timeline["title"])
    template = template.replace("__ENDING__", "Week ending" if timeline["windowWeeks"] == 1 else "Period ending")
    # Use the same lead-artist rules for the menu and the default colors.
    credits = dict.fromkeys(song["artist"] for week in timeline["weeks"] for song in week["songs"])
    leads = {name: dict(key=first_artist_key(name), name=first_artist_name(name)) for name in credits}
    # Even inside a JSON script block, a song title could close the element.
    data = dict(timeline, leadArtists=leads)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace("__TIMELINE__", payload), encoding="utf-8")


def render(timeline, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    # Only replace an existing movie once AVFoundation finishes the new one.
    with TemporaryDirectory(dir=output.parent) as temp:
        renderer = Path(temp) / "render"
        movie = Path(temp) / "video.mp4"
        sources = ROOT / "visualization"
        subprocess.run(
            [
                "swiftc", "-O", "-target", f"{platform.machine()}-apple-macosx13.0",
                sources / "Chart.swift", sources / "main.swift", "-o", renderer,
            ],
            check=True,
        )
        subprocess.run([renderer, movie], input=json.dumps(timeline).encode(), check=True)
        movie.replace(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interactive", action="store_true", help="write a standalone HTML player")
    parser.add_argument("--no-artwork", action="store_true", help="skip the local Music artwork lookup")
    parser.add_argument("--weeks", type=int, choices=sorted(FOLDERS), default=1,
                        help="weeks of listening per chart (default: 1)")
    parser.add_argument("--start", type=chart_date, metavar="YYYY.MM.DD", help="first week ending on or after this date")
    parser.add_argument("--end", type=chart_date, metavar="YYYY.MM.DD", help="last week ending on or before this date")
    args = parser.parse_args(argv)
    try:
        directory = WORKING / FOLDERS[args.weeks]
        if args.weeks == 1:
            directory /= "SongCharts"
        destination = WORKING / "Visualization"
        duplicates = WORKING / "AllExports" / "removed-duplicates.csv"
        timeline = build_timeline(
            directory, args.start, args.end, duplicates,
            window_weeks=args.weeks,
            recovered=destination / "Recovered" / f"{args.weeks}WeekCharts",
        )
        weeks = timeline["weeks"]
        start = weeks[timeline["first"]]["date"]
        end = weeks[-1]["date"]
        suffix = "html" if args.interactive else "mp4"
        prefix = "Top10" if args.weeks == 1 else f"Top10_{args.weeks}Week"
        output = destination / f"{prefix}_{start}_{end}.{suffix}"
        print(f"Rendering {start} through {end}…", flush=True)
        if not args.no_artwork:
            add_artwork(timeline, duplicates)
        if args.interactive:
            write_player(timeline, output)
        else:
            render(timeline, output)
        print(f"Wrote {output}")
    except (OSError, ValueError, csv.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
