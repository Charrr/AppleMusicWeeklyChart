import subprocess
import json

def get_playlist_tracks(playlist_name):
    """
    Read info (title, artist, album, persistent ID) of all tracks in a playlist.
    
    Args:
        playlist_name: Name of the playlist to query
        
    Returns:
        List of dictionaries containing track information
    """
    applescript = f"""
    set trackList to {{}}
    tell application "Music"
        set targetPlaylist to playlist "{playlist_name}"
        repeat with track in tracks of targetPlaylist
            set trackInfo to {{name of track, artist of track, album of track, persistent ID of track}}
            set end of trackList to trackInfo
        end repeat
    end tell
    return trackList
    """
    
    try:
        result = subprocess.run(
            ["osascript", "-"],
            input=applescript,
            capture_output=True,
            text=True,
            check=True
        )
        
        # Parse the output and convert to list of dicts
        tracks = []
        lines = result.stdout.strip().split("\n")
        for line in lines:
            if line:
                parts = line.split(", ")
                if len(parts) == 4:
                    tracks.append({
                        "title": parts[0],
                        "artist": parts[1],
                        "album": parts[2],
                        "persistent_id": parts[3]
                    })
        return tracks
    except subprocess.CalledProcessError as e:
        print(f"Error: {e.stderr}")
        return []

# if __name__ == "__main__":
playlist_name = "_weekly_played_"
tracks = get_playlist_tracks(playlist_name)
for track in tracks:
    print(track)