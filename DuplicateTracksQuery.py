"""Look up library tracks by title and suggest a row for removed-duplicates.csv."""

import argparse
import csv
import sys

from weekly_chart.music import query_tracks


def get_tracks_by_title(title):
    return query_tracks("title", title)


def print_tracks(tracks):
    if not tracks:
        print("No matching tracks found.")
        return

    for track in tracks:
        print(f"Persistent ID: {track['persistent_id']}")
        print(f"Title:         {track['title']}")
        print(f"Artist:        {track['artist']}")
        print(f"Album:         {track['album']}")
        print()

    if len(tracks) == 2:
        first, second = tracks
        csv.writer(sys.stdout, lineterminator="\n").writerow(
            [first["persistent_id"], second["persistent_id"], first["artist"], first["title"]]
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("title", help="exact title in your Music library")
    args = parser.parse_args(argv)
    try:
        print_tracks(get_tracks_by_title(args.title))
    except (RuntimeError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
