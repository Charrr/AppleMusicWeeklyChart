"""Generate song and artist charts from two Apple Music play-count exports."""

import argparse
import calendar
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

from weekly_chart.charts import SONG_HEADER, build_charts, write_csv
from weekly_chart.exports import get_delta_played_counts, read_removed_duplicates, track_candidates
from weekly_chart.music import ROOT, TrackNotFound, create_playlist_from_pids, get_track_info


WORKING_FOLDER_DIR = ROOT / "WorkingFolder"
DATE_FORMAT = "%Y.%m.%d"
# Days, calendar months, and the playlist prefix used in Music.
PERIODS = {
    "week": (7, 0, "📅 周榜"),
    "month": (0, 1, "🌙 月榜"),
    "year": (0, 12, "🎊 年榜"),
}


def report(message):
    """Show progress immediately, including while Music is starting up."""
    print(message, flush=True)


def previous_date(new_date, delta_days, delta_months):
    """Subtract calendar months first, clamping the day to the end of the month."""
    current = datetime.strptime(new_date, DATE_FORMAT).date()
    year, month = divmod(current.year * 12 + current.month - 1 - delta_months, 12)
    last_day = calendar.monthrange(year, month + 1)[1]
    previous = date(year, month + 1, min(current.day, last_day)) - timedelta(days=delta_days)
    return previous.strftime(DATE_FORMAT)


def compare_play_count_records_by_dates(
    new_date, old_date, output_path_song=None, *, playlist_name=None, track_cache=None
):
    exports = WORKING_FOLDER_DIR / "AllExports"
    report(f"Comparing play counts from {old_date} to {new_date}...")
    progress = report if track_cache is None else None
    deltas = get_delta_played_counts(
        exports / f"AllExport_{new_date}", exports / f"AllExport_{old_date}", progress=progress
    )
    if track_cache is None:
        replacements = read_removed_duplicates(exports / "removed-duplicates.csv", old_to_new=True)
        library_ids = {}
        extra_credits = ()

        def lookup(pid):
            for candidate in track_candidates(pid, replacements):
                try:
                    track = get_track_info(candidate)
                except TrackNotFound as exc:
                    last_error = exc
                    continue
                if candidate != pid:
                    report(f"Using replacement track {candidate} for {pid}.")
                    library_ids[pid] = candidate
                return track
            raise last_error
    else:
        deltas, lookup, extra_credits = track_cache.resolve(deltas)
        library_ids = track_cache.library_ids
    by_plays = sorted(deltas.items(), key=lambda item: item[1], reverse=True)
    songs, artists = build_charts(by_plays, lookup, progress=progress, extra_credits=extra_credits)

    song_path = WORKING_FOLDER_DIR / f"SongChart_{new_date}_{old_date}.csv"
    if output_path_song:
        song_path = Path(output_path_song)
    artist_path = song_path.with_name("ArtistChart_" + song_path.name.removeprefix("SongChart_"))
    write_csv(song_path, songs, SONG_HEADER)
    write_csv(artist_path, artists)
    if progress:
        report(f"Wrote {len(songs)} {'song' if len(songs) == 1 else 'songs'} to {song_path}")
        report(f"Wrote {len(artists)} {'artist' if len(artists) == 1 else 'artists'} to {artist_path}")
    else:
        report(f"  {len(songs)} songs, {len(artists)} artists")

    if playlist_name:
        if songs:
            report(f"Creating playlist {playlist_name}...")
        # Two historical chart entries can now refer to the same library track.
        pids = dict.fromkeys(library_ids.get(row[0], row[0]) for row in songs)
        create_playlist_from_pids(list(pids), playlist_name)
    return str(song_path)


def compare_play_count_records_by_increment(
    new_date, delta_days=7, delta_months=0, output_path=None, *, playlist_name=None
):
    old_date = previous_date(new_date, delta_days, delta_months)
    return compare_play_count_records_by_dates(
        new_date, old_date, output_path, playlist_name=playlist_name
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("date", nargs="?", help="end date in YYYY.MM.DD format (default: today)")
    parser.add_argument("--period", choices=PERIODS, default="week", help="default: week")
    parser.add_argument(
        "--no-playlist", action="store_true", help="write CSVs without creating a playlist"
    )
    args = parser.parse_args(argv)

    try:
        end = date.today() if args.date is None else datetime.strptime(args.date, DATE_FORMAT).date()
    except ValueError:
        parser.error(f"invalid date {args.date!r}, expected YYYY.MM.DD")

    new_date = end.strftime(DATE_FORMAT)
    days, months, prefix = PERIODS[args.period]
    playlist = None if args.no_playlist else f"{prefix} {new_date}"
    try:
        compare_play_count_records_by_increment(new_date, days, months, playlist_name=playlist)
    except (OSError, ValueError, OverflowError, csv.Error, RuntimeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
