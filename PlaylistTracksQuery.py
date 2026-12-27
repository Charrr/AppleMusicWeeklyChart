"""List the tracks in a named Music playlist."""

import argparse

from weekly_chart.music import query_tracks


def get_playlist_tracks(playlist_name):
    return query_tracks("playlist", playlist_name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("playlist", nargs="?", default="_weekly_played_", help="playlist name")
    args = parser.parse_args(argv)
    try:
        for track in get_playlist_tracks(args.playlist):
            print(track)
    except (RuntimeError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
