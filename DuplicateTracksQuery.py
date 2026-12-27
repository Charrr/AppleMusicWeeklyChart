import subprocess
import sys


def quote_applescript_string(value):
    """Escape a Python string for a quoted AppleScript string literal."""
    return value.replace("\\", "\\\\").replace('"', '\\"')


def get_tracks_by_title(title):
    applescript = f"""
set searchTitle to \"{quote_applescript_string(title)}\"
set fieldSeparator to ASCII character 31
set lineSeparator to ASCII character 10

set resultLines to {{}}

tell application "Music"
    set matches to every track of library playlist 1 whose name is searchTitle
    repeat with t in matches
        set trackLine to (persistent ID of t as text) & fieldSeparator & (name of t as text) & fieldSeparator & (artist of t as text) & fieldSeparator & (album of t as text)
        set end of resultLines to trackLine
    end repeat
end tell

set AppleScript's text item delimiters to lineSeparator
set outputText to resultLines as text
return outputText
"""

    try:
        result = subprocess.run(
            ["osascript", "-"],
            input=applescript,
            capture_output=True,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"AppleScript failed: {exc.stderr.strip()}") from exc

    if not result.stdout:
        return []

    lines = [line for line in result.stdout.splitlines() if line.strip()]
    tracks = []
    for line in lines:
        fields = line.split(chr(31))
        if len(fields) != 4:
            continue
        tracks.append({
            "persistent_id": fields[0],
            "title": fields[1],
            "artist": fields[2],
            "album": fields[3],
        })
    return tracks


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
        
    print(f"{tracks[0]['persistent_id']},{tracks[1]['persistent_id']},{tracks[0]['artist']},{tracks[0]['title']}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python TrackIDQuery.py \"Track Title\"")
        sys.exit(1)

    search_title = sys.argv[1]
    try:
        tracks = get_tracks_by_title(search_title)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    print_tracks(tracks)
