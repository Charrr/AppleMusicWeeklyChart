"""Render archived weekly Top 10s as a silent H.264 movie on macOS."""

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
        output = WORKING / "Visualization" / f"Top10_{start}_{end}.mp4"
        print(f"Rendering {start} through {end}…", flush=True)
        render(timeline, output)
        print(f"Wrote {output}")
    except (OSError, ValueError, csv.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
