"""Render archived weekly Top 10s as a silent movie or an interactive chart."""

import argparse
import csv
import json
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory

from weekly_chart.history import build_timeline, chart_date


ROOT = Path(__file__).resolve().parent
WORKING = ROOT / "WorkingFolder"


def write_player(timeline, output):
    """Make a standalone page that can be opened locally, including offline."""
    template = (ROOT / "visualization" / "player.html").read_text(encoding="utf-8")
    # Even inside a JSON script block, a song title could close the element.
    payload = json.dumps(timeline, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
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
    parser.add_argument("--start", type=chart_date, metavar="YYYY.MM.DD", help="first week ending on or after this date")
    parser.add_argument("--end", type=chart_date, metavar="YYYY.MM.DD", help="last week ending on or before this date")
    args = parser.parse_args(argv)
    try:
        timeline = build_timeline(
            WORKING / "1️⃣周榜" / "SongCharts", args.start, args.end,
            WORKING / "AllExports" / "removed-duplicates.csv",
        )
        weeks = timeline["weeks"]
        start = weeks[timeline["first"]]["date"]
        end = weeks[-1]["date"]
        suffix = "html" if args.interactive else "mp4"
        output = WORKING / "Visualization" / f"Top10_{start}_{end}.{suffix}"
        print(f"Rendering {start} through {end}…", flush=True)
        if args.interactive:
            write_player(timeline, output)
        else:
            render(timeline, output)
        print(f"Wrote {output}")
    except (OSError, ValueError, csv.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
