import argparse
import sys

from weekly_chart.music import run_script


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Play a matching track in Music n times. Tracks longer than 31 seconds "
            "play for just over 30 seconds before seeking to the final half-second; "
            "shorter tracks play to the end."
        )
    )
    parser.add_argument("title", help="exact track title in your Music library")
    parser.add_argument("n", type=int, help="number of plays to add (must be positive)")
    parser.add_argument("--artist", help="exact artist name, useful when titles are duplicated")
    parser.add_argument("--album", help="exact album name, useful when tracks are duplicated")
    args = parser.parse_args()
    if args.n < 1:
        parser.error("n must be a positive integer")
    return args


def main():
    args = parse_args()
    print(
        f"Playing {args.title!r} {args.n} time(s). "
        "Music will be controlled until playback finishes.",
        flush=True,
    )

    try:
        output = run_script(
            "applescript/PlayTrackNTimes.applescript",
            args.title,
            args.artist or "",
            args.album or "",
            str(args.n),
        )
    except RuntimeError as exc:
        print(f"Music automation failed: {exc}", file=sys.stderr)
        return 1

    try:
        initial_count, final_count = map(int, output.split("\t"))
    except ValueError:
        print("Music finished, but returned an unexpected play-count response.", file=sys.stderr)
        return 1

    print(f"Playback finished. Play count: {initial_count} -> {final_count}.")
    if final_count < initial_count + args.n:
        print(
            "Warning: Music has not yet reflected all requested plays in the local count. "
            "The count may update later or the playback may not have qualified.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
