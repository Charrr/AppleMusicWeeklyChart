"""Choose a Music playlist and print each track and its lifetime play count."""

import argparse

from weekly_chart.music import query_tracks


def read_tracks_from_playlist():
    return [
        [t["persistent_id"], t["album"], t["played_count"], t["artist"], t["title"]]
        for t in query_tracks("choose")
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        for pid, album, plays, artist, title in read_tracks_from_playlist():
            print(f"Loaded track: {pid}\t{artist}\t{title}\t{plays}\t{album}")
    except (RuntimeError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
