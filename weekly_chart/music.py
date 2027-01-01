"""AppleScript boundary for the command-line tools."""

import json
import re
import subprocess
from pathlib import Path

from .charts import TrackInfo


ROOT = Path(__file__).resolve().parent.parent


class TrackNotFound(RuntimeError):
    """Music could not find the requested library track."""


def run_script(script, *args):
    """Pass user input as osascript arguments, never as AppleScript source."""
    try:
        result = subprocess.run(
            ["osascript", str(ROOT / script), *args],
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("osascript is unavailable. These tools require macOS.") from exc
    except subprocess.CalledProcessError as exc:
        message = (exc.stderr or exc.stdout or str(exc)).strip()
        if script == "TrackInfoGrabber.scpt" and message.endswith("(-1728)"):
            raise TrackNotFound(f"{script} failed: {message}") from exc
        raise RuntimeError(f"{script} failed: {message}") from exc
    return result.stdout.rstrip("\n")


def get_track_info(pid):
    output = run_script("TrackInfoGrabber.scpt", pid)
    artist, _, rest = output.partition(" ::: ")
    title, separator, duration = rest.rpartition(" ::: ")
    # Music uses the system decimal separator. Keep the existing whole-second convention.
    seconds = re.fullmatch(r"(\d+)(?:[.,]\d+)?", duration)
    if not separator or seconds is None:
        raise ValueError(f"Unexpected track information for {pid}: {output!r}")
    return TrackInfo(artist, title, int(seconds.group(1)))


def get_track_metadata(pids):
    """Fetch multiple tracks at once. Deleted library tracks won't be in the result."""
    if not pids:
        return {}
    rows = json.loads(run_script("applescript/TrackMetadata.js", *sorted(pids)))
    tracks = {}
    for pid, (artist, title, seconds) in rows.items():
        if not isinstance(seconds, (float, int)) or seconds < 0:
            raise ValueError(f"Invalid track duration for {pid}: {seconds!r}")
        tracks[pid] = TrackInfo(artist or "", title or "", int(seconds))
    return tracks


def create_playlist_from_pids(pids, playlist_name):
    if not pids:
        print("No qualifying songs. Skipping playlist creation.")
        return
    print(run_script("PlaylistCreator.scpt", ",".join(pids), playlist_name))


def get_tracks_play_counts_from_playlist():
    output = run_script("PlaylistReader.scpt")
    rows = (line.split(";") for line in output.splitlines())
    return [(pid, int(count)) for pid, count in rows]


def query_tracks(mode, value=""):
    """Read title matches or playlist contents, preserving punctuation in metadata."""
    output = run_script("applescript/QueryTracks.applescript", mode, value)
    if not output:
        return []

    tracks = []
    for row in output.split("\x1e"):
        pid, title, artist, album, plays = row.split("\x1f")
        tracks.append(
            {
                "persistent_id": pid,
                "title": title,
                "artist": artist,
                "album": album,
                "played_count": int(plays),
            }
        )
    return tracks
