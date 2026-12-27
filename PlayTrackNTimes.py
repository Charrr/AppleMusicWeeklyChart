import argparse
import subprocess
import sys


APPLESCRIPT = """
on run argv
    set trackName to item 1 of argv
    set artistName to item 2 of argv
    set albumName to item 3 of argv
    set requestedPlays to (item 4 of argv) as integer

    tell application "Music"
        set matchingTracks to {}
        repeat with candidate in (every track of library playlist 1 whose name is trackName)
            set candidateMatches to true
            if artistName is not "" and artist of candidate is not artistName then
                set candidateMatches to false
            end if
            if albumName is not "" and album of candidate is not albumName then
                set candidateMatches to false
            end if
            if candidateMatches then set end of matchingTracks to contents of candidate
        end repeat

        if (count of matchingTracks) is 0 then
            error "No library track matches that title and optional artist/album."
        end if
        if (count of matchingTracks) is greater than 1 then
            set candidates to {}
            repeat with candidate in matchingTracks
                set end of candidates to (artist of candidate as text) & " - " & (album of candidate as text)
            end repeat
            set AppleScript's text item delimiters to linefeed
            set candidateList to candidates as text
            set AppleScript's text item delimiters to {""}
            error "Multiple tracks match; narrow the search with --artist and/or --album:" & linefeed & candidateList
        end if

        set targetTrack to item 1 of matchingTracks
        set targetID to persistent ID of targetTrack
        set trackDuration to duration of targetTrack
        if trackDuration is less than or equal to 0 then
            error "The matching track has no playable duration."
        end if
        set initialCount to played count of targetTrack

        repeat with playIndex from 1 to requestedPlays
            play targetTrack
            set player position to 0

            if trackDuration is greater than 31 then
                repeat
                    delay 0.2
                    if player state is not playing then error "Playback stopped or was paused before reaching 30 seconds."
                    if persistent ID of current track is not targetID then error "Playback moved to a different track."
                    if player position is greater than or equal to 30.5 then exit repeat
                end repeat
                set player position to (trackDuration - 0.5)
            end if

            set lastPosition to player position
            set sawProgress to false
            repeat
                delay 0.1
                if player state is stopped then exit repeat
                if player state is paused then error "Playback was paused before the track ended."
                if persistent ID of current track is not targetID then exit repeat
                set currentPosition to player position
                if currentPosition is greater than 0.1 then set sawProgress to true
                if sawProgress and currentPosition is less than (lastPosition - 0.1) then exit repeat
                set lastPosition to currentPosition
            end repeat
        end repeat

        set countDeadline to (current date) + 10
        repeat while (played count of targetTrack) is less than (initialCount + requestedPlays) and (current date) is less than countDeadline
            delay 0.5
        end repeat
        set finalCount to played count of targetTrack
    end tell

    return (initialCount as text) & tab & (finalCount as text)
end run
"""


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
        result = subprocess.run(
            [
                "osascript",
                "-",
                args.title,
                args.artist or "",
                args.album or "",
                str(args.n),
            ],
            input=APPLESCRIPT,
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError:
        print("Error: osascript is unavailable; this script requires macOS.", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as exc:
        message = exc.stderr.strip() or exc.stdout.strip() or str(exc)
        print(f"Music automation failed: {message}", file=sys.stderr)
        return 1

    try:
        initial_count, final_count = map(int, result.stdout.strip().split("\t"))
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
