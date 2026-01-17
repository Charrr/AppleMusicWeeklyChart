import subprocess

def read_tracks_from_playlist() -> list[str]:
    apple_script = r'''
    tell application "Music"
        set playlistNames to name of playlists
        set chosenName to (choose from list playlistNames with prompt "Choose playlist:")
        set chosenPlaylist to playlist (item 1 of chosenName)
        
        set textRows to ""
        
        repeat with t in tracks of chosenPlaylist
            set trackPID to persistent ID of t
            set trackDuration to duration of t
            set trackPlayedCount to played count of t
            
            if artist of t is missing value then
                set trackArtist to ""
            else
                set trackArtist to artist of t as text
            end if
            
            if name of t is missing value then
                set trackName to ""
            else
                set trackName to name of t as text
            end if
            
            set textRows to textRows & trackPID & tab & trackDuration & tab & trackPlayedCount & tab & trackArtist & tab & trackName & linefeed
        end repeat
    end tell

    return textRows
    '''

    proc = subprocess.run(
        ["osascript", "-"],
        input=apple_script,
        text=True,
        capture_output=True,
        check=True
    )

    stdout = proc.stdout.strip()

    tracks = []
    for line in stdout.splitlines():
        pid, duration, playcount, artist, title = line.split("\t", 4)
        tracks.append([pid, duration, int(playcount), artist, title])
        print(f"Loaded track: {pid}\t{artist}\t{title}\t{playcount}")
    
    return tracks
        
data = read_tracks_from_playlist()