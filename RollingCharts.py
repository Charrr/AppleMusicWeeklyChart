"""Export rolling song and artist CSVs, advancing one week at a time."""

import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import CsvHelper
from weekly_chart.history import chart_date
from weekly_chart.rolling import TrackCache, chart_windows


FOLDERS = {1: "1️⃣周榜", 2: "2️⃣双周榜", 4: "4️⃣四周榜"}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example: python3 RollingCharts.py 4 2025.09.19 2025.12.26",
    )
    parser.add_argument("week_count", nargs="?", metavar="WEEKS", help="weeks per chart")
    parser.add_argument("start_date", nargs="?", metavar="START", help="baseline date (YYYY.MM.DD)")
    parser.add_argument("end_date", nargs="?", metavar="END", help="last chart date (YYYY.MM.DD)")
    parser.add_argument("--weeks", help="number of weeks per chart")
    parser.add_argument("--start", metavar="YYYY.MM.DD", help="first baseline snapshot")
    parser.add_argument("--end", metavar="YYYY.MM.DD", help="last allowed chart date")
    parser.add_argument("--output", type=Path, help="custom output folder for both CSVs")
    parser.add_argument("--overwrite", action="store_true", help="replace matching CSVs")
    args = parser.parse_args(argv)
    if args.week_count is not None:
        if args.end_date is None or any(v is not None for v in (args.weeks, args.start, args.end)):
            parser.error("Use WEEKS START END together or use --weeks, --start and --end.")
        args.weeks, args.start, args.end = args.week_count, args.start_date, args.end_date

    try:
        weeks = int(args.weeks or input("Weeks per chart: "))
        start = chart_date(args.start or input("Start date (YYYY.MM.DD): ").strip())
        end = chart_date(args.end or input("End date (YYYY.MM.DD): ").strip())
        windows = chart_windows(weeks, start, end)
    except EOFError:
        parser.error("Provide WEEKS START END or answer all three prompts.")
    except ValueError as exc:
        parser.error(str(exc))

    working = CsvHelper.WORKING_FOLDER_DIR
    folder = args.output or working / FOLDERS.get(weeks, f"{weeks}WeekCharts")
    songs_dir = artists_dir = folder
    if weeks == 1 and not args.output:
        songs_dir = folder / "SongCharts"
        artists_dir = folder / "ArtistCharts"

    pending = {}
    for earlier, later in windows:
        suffix = f"{later:%Y.%m.%d}_{earlier:%Y.%m.%d}.csv"
        song = songs_dir / f"SongChart_{suffix}"
        artist = artists_dir / f"ArtistChart_{suffix}"
        if not args.overwrite and (song.exists() or artist.exists()):
            if not (song.is_file() and artist.is_file()):
                parser.error(f"Incomplete pair for {suffix}. Use --overwrite or --output.")
            CsvHelper.report(f"Skipping existing pair {suffix}")
            continue
        pending[earlier, later] = song, artist
    if not pending:
        return

    try:
        cache = TrackCache(working, progress=CsvHelper.report)
        folder.mkdir(parents=True, exist_ok=True)
        # Publish only after every comparison has succeeded.
        with TemporaryDirectory(dir=folder) as temp:
            for (earlier, later), (song, _) in pending.items():
                CsvHelper.compare_play_count_records_by_dates(
                    later.strftime(CsvHelper.DATE_FORMAT), earlier.strftime(CsvHelper.DATE_FORMAT),
                    Path(temp) / song.name, track_cache=cache,
                )
            for pair in pending.values():
                for path in pair:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    (Path(temp) / path.name).replace(path)
        CsvHelper.report(f"Wrote {2 * len(pending)} CSVs to {folder}")
    except (OSError, ValueError, OverflowError, csv.Error, RuntimeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
