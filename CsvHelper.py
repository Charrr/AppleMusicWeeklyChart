
import csv
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from pathlib import Path
from typing import Dict, List, Tuple


### Macro Constants ###
WORKING_FOLDER_DIR = "/Users/charliec/myDev/AppleScripts/AppleMusicWeeklyChart/WorkingFolder"
ALL_EXPORT_DIR_PREFIX = WORKING_FOLDER_DIR + "/AllExports/AllExport_"
REMOVED_DUPLICATES_PATH = WORKING_FOLDER_DIR + "/AllExports/removed-duplicates.csv"
TRACK_INFO_GRABBER_SCPT_PATH = "/Users/charliec/myDev/AppleScripts/AppleMusicWeeklyChart/TrackInfoGrabber.scpt"
PLAYLIST_CREATOR_SCPT_PATH = "/Users/charliec/myDev/AppleScripts/AppleMusicWeeklyChart/PlaylistCreator.scpt"
MIN_PLAYCOUNT = 3

ARTIST_NAME_WITH_COMMA = ["Tyler, The Creator", "Black Country, New Road"]
ARTIST_NAME_WITH_AMPERSAND = ["The Mamas & The Papas", "Selena Gomez & The Scene", "Years & Years"]
ARTISTS_WITH_ALIASES = [("MARINA", "Marina and The Diamonds"), ("Lana Del Rey", "Lana Del Ray", "May Jailer"), ("Racing Mount Pleasant", "Kingfisher")]
ARTISTS_TO_IGNORE = ["Official Library Study Collection", "<unknown_artist>"]

### Csv Operations ###
def read_ids_and_played_counts_from_csv_batches(batch_dir):
    file_paths = []
    for root, dirs, files in os.walk(batch_dir):
        for file in files:
            file_paths.append(os.path.join(root, file))

    play_count_dict = {}
    for path in file_paths:
        if (path.endswith('.csv')):
            play_count_dict.update(read_ids_and_played_counts_from_csv(path))
            print('Data read from ' + path + '. Dictonary now has ' + str(len(play_count_dict)) + ' entries.')

    return play_count_dict


def read_ids_and_played_counts_from_csv(file_path, id_col='ID', play_col='Played Count'):
    play_count_dict = {}
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            csv_reader = csv.DictReader(file)
            for row in csv_reader:
                play_count_dict[row[id_col]] = int(row[play_col])
    except Exception as e:
        print(f"Error when reading file: {e}")
        return {}
    return play_count_dict


def read_removed_duplicates():
    """Read the removed duplicates CSV and return list of tuples with first two columns."""
    duplicates = []
    try:
        with open(REMOVED_DUPLICATES_PATH, 'r', encoding='utf-8') as file:
            csv_reader = csv.reader(file)
            next(csv_reader)  # Skip header row
            for row in csv_reader:
                if len(row) >= 2:
                    duplicates.append((row[0], row[1]))
    except Exception as e:
        print(f"Error reading removed duplicates file: {e}")
        return []
    return duplicates


def get_delta_played_counts(new_export_dir, old_export_dir, pids = None):
    delta_dict = {}

    try:
        play_count_dict_old = dict(read_ids_and_played_counts_from_csv_batches(old_export_dir))
        play_count_dict_new = dict(read_ids_and_played_counts_from_csv_batches(new_export_dir))
    except Exception as e:
        print(f"Error reading CSV files: {e}")
        return {}
    
    removed_duplicates = read_removed_duplicates()
    
    if pids is None:
        pids = play_count_dict_new.keys()
    
    for id in pids:
        try:
            # Check if id is a duplicate and replace with new ID
            for old_id, new_id in removed_duplicates:
                if id == new_id:
                    if old_id in play_count_dict_old:
                        delta_dict[id] = play_count_dict_new[id] - play_count_dict_old[old_id]
                    elif new_id in play_count_dict_old:
                        delta_dict[id] = play_count_dict_new[id] - play_count_dict_old[new_id]
                    else:
                        delta_dict[id] = play_count_dict_new[id]
                    
                    print(f"{id} (play count {play_count_dict_new[id]}) is a duplicate of {old_id} (play count {play_count_dict_new[id]}). Delta: {delta_dict[id]}")
                    break
                
            if id in delta_dict:
                continue  # already processed as duplicate
            
            if id not in play_count_dict_old:
                delta_dict[id] = play_count_dict_new[id]
                print(str(id) + " is new! delta: " + str(delta_dict[id]))
            else:
                delta = play_count_dict_new[id] - play_count_dict_old[id]
                if delta != 0:
                    delta_dict[id] = play_count_dict_new[id] - play_count_dict_old[id]
        except Exception as e:
            print(f"Error processing ID {id}: {e}")
            continue
            
    return delta_dict


def sort_tracks_by_delta_play_counts(
    delta_dict: Dict[str, int], 
    reverse: bool = True
) -> List[Tuple[str, int]]:
    return sorted(delta_dict.items(), key=lambda x: x[1], reverse=reverse)


def save_song_chart_to_csv(sorted_data: List[Tuple[str, int]], output_path: str) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    track_id_by_played_minutes = {}
    track_info_by_id = {}
    playcount_by_id = {}
    
    for pid, playcount in sorted_data:
        if playcount < MIN_PLAYCOUNT:
            continue
        
        track_info = get_track_info(pid)
        track_info_parts = track_info.split(" ::: ")
        artist = track_info_parts[0] if len(track_info_parts) > 0 else "<unknown_artist>"
        if artist in ARTISTS_TO_IGNORE:
            continue
        title = track_info_parts[1] if len(track_info_parts) > 1 else "<untitled>"
        duration = track_info_parts[2] if len(track_info_parts) > 2 else "0"
        duration_int = duration.split(",")[0] if duration else ""
        total_duration = int(duration_int) * playcount if duration_int.isdigit() else 0
        total_duration = round(total_duration / 60, 2)  # convert to minutes
        
        track_id_by_played_minutes[pid] = total_duration
        track_info_by_id[pid] = f"{artist} - {title}"
        playcount_by_id[pid] = playcount
        print(f"{playcount}\t{total_duration} min\t{artist} - {title}")
        
    # Sort track_id_by_played_minutes by total played minutes in descending order
    sorted_track_id_by_played_minutes = sorted(track_id_by_played_minutes.items(), key=lambda x: x[1], reverse=True)
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['Track ID', 'Play Count', 'Total Played Minutes', 'Artist - Title'])
        for pid, total_duration in sorted_track_id_by_played_minutes:
            artist_title = track_info_by_id.get(pid, "")
            playcount = playcount_by_id.get(pid, 0)
            writer.writerow([pid, playcount, total_duration, artist_title])
            
    print('New song chart created at ' + output_path + '.')
    print()


def save_artist_chart_to_csv(sorted_data: List[Tuple[str, int]], output_path: str) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    
    artist_duration_dict: Dict[str, int] = {}
    for pid, playcount in sorted_data:
        if playcount < 1:
            continue
        track_info = get_track_info(pid)
        track_info_parts = track_info.split(" ::: ")
        artist = track_info_parts[0] if len(track_info_parts) > 0 else "<unknown_artist>"
        if not artist or artist == "<unknown_artist>":
            continue
        if artist in ARTISTS_TO_IGNORE:
            continue

        # Normalize artist aliases to canonical name
        for alias_group in ARTISTS_WITH_ALIASES:
            if artist in alias_group[1:]:
                artist = alias_group[0]
                break
        
        duration = track_info_parts[2] if len(track_info_parts) > 2 else "0"
        duration_int = duration.split(",")[0] if duration else ""
        total_duration = int(duration_int) * playcount if duration_int.isdigit() else 0
        total_duration = round(total_duration / 60, 2)  # convert to minutes
        
        # If multiple artists separated by " & " and ", ", add duration for each
        all_artists = [artist]
        if " & " in artist and artist not in ARTIST_NAME_WITH_AMPERSAND:
            all_artists += artist.split(" & ")
            print(f"  Split artists by '&': {all_artists}")
            if ", " in all_artists[1] and artist not in ARTIST_NAME_WITH_COMMA:
                split_artists = all_artists[1].split(", ")
                all_artists.pop(1)
                all_artists[1:1] = split_artists # insert split artists
                print(f"  Further split artists by ', ': {all_artists}")
                
        for a in all_artists:
            normalized_artist = a
            for alias_group in ARTISTS_WITH_ALIASES:
                if normalized_artist in alias_group[1:]:
                    normalized_artist = alias_group[0]
                    break
            previous_duration = artist_duration_dict.get(normalized_artist, 0)
            artist_duration_dict[normalized_artist] = previous_duration + total_duration
            print(f"{'+' if previous_duration else ''}{total_duration} min\t{normalized_artist}")
    
    sorted_artist_duration = sorted(artist_duration_dict.items(), key=lambda x: x[1], reverse=True)
    print("### Sorted artist durations ###")
    for artist, total_duration in sorted_artist_duration:
        print(f"{total_duration} min\t{artist}")
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        for artist, total_duration in sorted_artist_duration:
            writer.writerow([f"{total_duration:.2f}", artist])
            
    print('New artist chart created at ' + output_path + '.')
    print()

    
def read_pids_from_csv(csv_path: str) -> list[str]:
    with open(csv_path, newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        pids = [row[0] for row in reader if row]  # avoid empty rows
    return pids


def compare_play_count_records_by_dates(new_date: str, old_date: str, output_path_song: str = None):
    print(f"Comparing playcount data from {old_date} to {new_date}...")
    result = get_delta_played_counts(new_export_dir=ALL_EXPORT_DIR_PREFIX + new_date, old_export_dir=ALL_EXPORT_DIR_PREFIX + old_date)
    sorted = sort_tracks_by_delta_play_counts(result)
    if not output_path_song:
        output_path_song = WORKING_FOLDER_DIR + "/SongChart_" + new_date + "_" + old_date + ".csv"
        output_path_artist = WORKING_FOLDER_DIR + "/ArtistChart_" + new_date + "_" + old_date + ".csv"
    save_song_chart_to_csv(sorted, output_path_song)
    save_artist_chart_to_csv(sorted, output_path_artist)
    return output_path_song


def compare_play_count_records_by_increment(new_date: str, delta_days: int = 7, delta_months: int = 0, output_path: str = None):
    old_date = (datetime.strptime(new_date, "%Y.%m.%d") - relativedelta(months=delta_months, days=delta_days)).date()
    return compare_play_count_records_by_dates(new_date, old_date.strftime("%Y.%m.%d"), output_path)
    
   
### Apple Script Operations ###
def get_track_info(pid: str):
    result = subprocess.run(
        ["osascript", TRACK_INFO_GRABBER_SCPT_PATH, pid],
        capture_output=True,
        text=True
    )
    if result.returncode == 0:
        return result.stdout.strip()
    else:
        print('Error: ' + result.stderr.strip())
        return result.stderr.strip()
    
    
def create_playlist_from_pids(pids: list[str], playlist_name: str):
    pid_string = ",".join(pids)
    result = subprocess.run(
        ["osascript", PLAYLIST_CREATOR_SCPT_PATH, pid_string, playlist_name],
        capture_output=True,
        text=True
    )
    
    if result.returncode == 0:
        print("Success:", result.stdout.strip())
    else:
        print("Error:", result.stderr.strip())


def get_tracks_play_counts_from_playlist() -> Dict[str, int]:
    apple_script = r'''
    tell application "Music"
        set playlistNames to name of playlists
        set chosenName to (choose from list playlistNames with prompt "Choose playlist:")
        if chosenName is false then return ""
        set chosenPlaylist to playlist (item 1 of chosenName)
        
        set textRows to ""
        
        repeat with t in tracks of chosenPlaylist
            set trackPID to persistent ID of t
            set playCount to played count of t
            if playCount is missing value then set playCount to 0
            
            set textRows to textRows & trackPID & ";" & playCount & linefeed
        end repeat
    end tell

    return textRows
    '''

    proc = subprocess.run(
        ["osascript", "-"],
        input=apple_script,
        text=True,
        capture_output=True,
        check=True,
    )

    stdout = proc.stdout.strip()

    tracks: List[Tuple[str, int]] = []

    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        pid, count_str = line.split(";", 1)
        tracks.append((pid, int(count_str)))

    # tracks is now List[Tuple[str, int]]
    for t in tracks:
        print(t)
    
    return tracks


########################
##### MAIN ACTIONS #####
########################
delta_day = 7
delta_month = 0
new_date = date.today()

if len(sys.argv) > 1:
    try:
        new_date = datetime.strptime(sys.argv[1], "%Y.%m.%d").date()
    except ValueError:
        print(f"Invalid argument: '{sys.argv[1]}' cannot be parsed. Using today by default.")

# new_date = datetime.strptime("2026.11.01", "%Y.%m.%d")
# compare_play_count_records_by_dates("2025.11.01", "2025.10.10")

# start_date = datetime.strptime("2025.10.01", "%Y.%m.%d").date()
# end_date = datetime.strptime("2025.08.01", "%Y.%m.%d").date()
# current_date = start_date
# while current_date >= end_date:
#     compare_play_count_records_by_increment(current_date.strftime("%Y.%m.%d"), delta_days=delta_day, delta_months=delta_month)
#     current_date -= relativedelta(months=1)

chart_type = (
    "📅 周榜" if delta_day == 7 else
    "🌙 月榜" if delta_month == 1 else
    "🎊 年榜" if delta_month == 12 else
    ""
)

csv_path = compare_play_count_records_by_increment(new_date.strftime("%Y.%m.%d"), delta_days=delta_day, delta_months=delta_month)
pids = read_pids_from_csv(csv_path)
create_playlist_from_pids(pids, f"{chart_type} {new_date.strftime('%Y.%m.%d')}")

# data = get_tracks_play_counts_from_playlist()
# save_song_chart_to_csv(data, WORKING_FOLDER_DIR + "/SongChart_Playlist.csv")
# save_artist_chart_to_csv(data, WORKING_FOLDER_DIR + "/ArtistChart_Playlist.csv")