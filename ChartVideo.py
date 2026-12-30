"""Render archived weekly or rolling Top 10s as a silent movie or an interactive chart."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

from weekly_chart.artist_rules import ARTIST_ALIASES, ARTISTS_TO_IGNORE, GROUP_NAMES
from weekly_chart.charts import SONG_HEADER, first_artist_key, first_artist_name
from weekly_chart.exports import read_removed_duplicates
from weekly_chart.history import build_timeline, chart_date, read_top_ten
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


def cover_catalog(working):
    """Collect Top 10 artwork without exporting the listener's CSVs or track IDs."""
    duplicates = working / "AllExports" / "removed-duplicates.csv"
    originals = read_removed_duplicates(duplicates)
    tracks = {}
    for path in sorted(working.rglob("SongChart_????.??.??_????.??.??.csv")):
        if any(part.startswith("_") for part in path.relative_to(working).parts):
            continue
        for song in read_top_ten(path, originals):
            tracks[song["id"]] = song
    timeline = {"weeks": [{"songs": list(tracks.values())}], "first": 0}
    add_artwork(timeline, duplicates)
    images = timeline["artwork"]
    if not images:
        raise ValueError("No covers found. Check the dated song charts and Music library.")
    by_id = {pid: song["cover"] for pid, song in tracks.items() if "cover" in song}
    for replacement, original in originals.items():
        if original in by_id:
            by_id.setdefault(replacement, by_id[original])
    # Keep both the lookup table and JPEGs independent of chart order.
    ordered = sorted(images)
    index = {image: i for i, image in enumerate(ordered)}
    keys = {hashlib.sha256(pid.upper().encode()).hexdigest(): index[images[i]] for pid, i in by_id.items()}
    return {"byId": dict(sorted(keys.items())), "images": ordered}


def write_player(timeline, output, duplicates=None, *, catalog=None):
    """Render a standalone player. An empty timeline makes a reusable import site."""
    sources = ROOT / "visualization"
    template = (sources / "player.html").read_text(encoding="utf-8")
    template = template.replace("__PLAYBACK__", (sources / "playback.js").read_text(encoding="utf-8"))
    template = template.replace("__MP4__", (sources / "mp4.js").read_text(encoding="utf-8"))
    template = template.replace("__VIDEO_EXPORT__", (sources / "video-export.js").read_text(encoding="utf-8"))
    template = template.replace("__ARTIST_COLORS__", (sources / "artist-colors.js").read_text(encoding="utf-8"))
    template = template.replace("__ARTIST_RULES__", (sources / "artist-rules.js").read_text(encoding="utf-8"))
    template = template.replace("__CSV_IMPORT__", (sources / "csv-import.js").read_text(encoding="utf-8"))
    template = template.replace("__ARTIST_PHOTOS__", (sources / "artist-photos.js").read_text(encoding="utf-8"))
    template = template.replace("__SONG_COVERS__", (sources / "song-covers.js").read_text(encoding="utf-8"))
    template = template.replace("__COLOR_STORE__", (sources / "color-store.js").read_text(encoding="utf-8"))
    template = template.replace("__CHART_TITLE__", timeline["title"])
    template = template.replace("__BRAND__", "Charlie’s Apple Music" if timeline["weeks"] else "Chart Player")
    template = template.replace("__ENDING__", "Week ending" if timeline["windowWeeks"] == 1 else "Period ending")
    # Use the same lead-artist rules for the menu and the default colors.
    credits = dict.fromkeys(song["artist"] for week in timeline["weeks"] for song in week["songs"])
    leads = {name: dict(key=first_artist_key(name), name=first_artist_name(name)) for name in credits}
    # Keep replacement links for known tracks without embedding the full library.
    ids = {song["id"] for week in timeline["weeks"] for song in week["songs"]}
    originals = read_removed_duplicates(duplicates) if duplicates else {}
    rules = dict(header=SONG_HEADER, groups=GROUP_NAMES, aliases=ARTIST_ALIASES, ignore=ARTISTS_TO_IGNORE,
                 originals={new: old for new, old in originals.items() if old in ids})
    data = dict(timeline, leadArtists=leads, csvRules=rules)
    if catalog:
        data["songCovers"] = catalog
    # Even inside a JSON script block, a song title could close the element.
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--interactive", action="store_true", help="write a standalone HTML player")
    mode.add_argument("--site", action="store_true", help="write an empty, reusable CSV player as index.html")
    parser.add_argument("--with-covers", action="store_true",
                        help="include personal song thumbnails in the reusable site and export song-covers.json")
    parser.add_argument("--no-artwork", action="store_true", help="skip the local Music artwork lookup")
    parser.add_argument("--weeks", type=int, choices=sorted(FOLDERS), default=1,
                        help="weeks of listening per chart (default: 1)")
    parser.add_argument("--start", type=chart_date, metavar="YYYY.MM.DD", help="first week ending on or after this date")
    parser.add_argument("--end", type=chart_date, metavar="YYYY.MM.DD", help="last week ending on or before this date")
    args = parser.parse_args(argv)
    if args.with_covers and (not args.site or args.no_artwork):
        parser.error("--with-covers requires --site and cannot be used with --no-artwork")
    try:
        destination = WORKING / "Visualization"
        if args.site:
            output = destination / "index.html"
            catalog = cover_catalog(WORKING) if args.with_covers else None
            write_player(dict(title="Chart Player", weeks=[], first=0, windowWeeks=1), output, catalog=catalog)
            if catalog:
                covers = destination / "song-covers.json"
                covers.write_text(json.dumps(catalog, separators=(",", ":")), encoding="utf-8")
                print(f"Wrote {covers}")
            print(f"Wrote {output}")
            return
        directory = WORKING / FOLDERS[args.weeks]
        if args.weeks == 1:
            directory /= "SongCharts"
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
            write_player(timeline, output, duplicates)
        else:
            render(timeline, output)
        print(f"Wrote {output}")
    except (OSError, ValueError, csv.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
