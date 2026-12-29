# Apple Music Weekly Chart 🍎

My own Billboard-style chart, built from the songs I actually played this week. The scripts compare two snapshots of Music’s lifetime play counts, rank songs and artists by estimated listening minutes, and create a playlist in chart order.

## Make a weekly chart

Use macOS, Music, and Python 3.9 or newer. Python only needs the standard library. In Music, keep a playlist named `_ALL_` containing the tracks you want to track. macOS may ask for permission to control Music.

1. From the project folder, run `osascript PlayCountExporter.scpt`. This saves today’s counts in batches of 500 under `WorkingFolder/AllExports/AllExport_YYYY.MM.DD/`.
2. Run the exporter again seven days later. Wait for it to finish. Running it twice on the same day reuses that day’s folder.
3. Run `python3 CsvHelper.py` to compare today with seven days ago. The script writes both CSVs to `WorkingFolder/` and creates a new `📅 周榜 YYYY.MM.DD` playlist if any songs qualify.

To use existing exports, supply the **end date**. Both dates must have snapshots. These commands skip playlist creation and still read track details from Music.

```sh
python3 CsvHelper.py 2026.12.25 --no-playlist
python3 CsvHelper.py 2026.12.01 --period month --no-playlist
python3 CsvHelper.py 2026.07.10 --period year --no-playlist
```

Monthly and yearly charts look back one calendar month or year, using the last day of the month when needed. Rerunning a comparison replaces the same two chart files. Without `--no-playlist`, each run creates a new playlist.

## Export rolling charts

Pass the number of weeks per chart, the first snapshot date, and the end date in that order.

```sh
python3 RollingCharts.py 4 2025.09.19 2025.12.26
```

Run `python3 RollingCharts.py` for interactive prompts. The named options `--weeks 4 --start 2025.09.19 --end 2025.12.26` also work.

This runs the `CsvHelper` comparison 11 times and writes 22 CSVs to `WorkingFolder/4️⃣四周榜/` without creating playlists. The first pair compares September 19 with October 17. Both dates move forward seven days at a time through the last full window, November 28 to December 26. The end date is inclusive.

One-week and two-week exports use `1️⃣周榜/` and `2️⃣双周榜/`. Other lengths such as six weeks use `6WeekCharts/`. Use `--output PATH` to put both files in another folder. Existing pairs are skipped unless you pass `--overwrite`.

The batch reuses track details from Music across windows. For deleted IDs, it looks up the track in `WorkingFolder/ALL TIME/SongChart_Playlist_ALLTIME.csv`. For tracks below the song threshold, `WorkingFolder/AllExports/archived-artist-minutes.json` can supply artist totals from earlier charts. Each entry documents its source and only applies when all listed IDs are missing and their play counts match.

If a track still has no metadata, the script prints its ID and skipped play count for each affected window, leaves those plays out of both charts, and continues. Missing or invalid snapshots still stop the batch before it replaces any charts.

## Reading the results

- `SongChart_END_START.csv` contains the persistent track ID, play count, minutes, and artist/title. Songs need at least three plays. Minutes use whole track seconds multiplied by plays, divided by 60.
- `ArtistChart_END_START.csv` has no header. Each row contains minutes and artist name. One play is enough. A collaboration credits the full artist string and each individual artist. Artist totals can therefore overlap.
- [weekly_chart/charts.py](weekly_chart/charts.py) holds the threshold, ignored artists, aliases, and artist names that contain commas or ampersands.

A track appearing for the first time contributes its full count. To link a removed duplicate to its replacement, add a row to `WorkingFolder/AllExports/removed-duplicates.csv` with the header `Old ID,New ID,Artist,Title`. Only the first two columns are used. The mapping applies when the old ID disappears between exports. While both IDs still exist, each keeps its own count.

Missing, empty, or malformed exports stop the comparison. The exporter leaves an `.incomplete` folder if interrupted. Retry the export that day before generating charts. Older exports have no completion marker, so check that their final batch is present.

## Explore the interactive Top 10

Run `python3 ChartVideo.py --site` once to create a reusable player at `WorkingFolder/Visualization/index.html`. Bookmark that file or host it as a static page. It opens with an empty import screen and contains no listening history, local track IDs or album covers. You can import each new batch of CSVs without running Python again.

To start with your existing charts and embedded covers, run `python3 ChartVideo.py --interactive` for the whole archive, or choose a range of week ending dates.

```sh
python3 ChartVideo.py --interactive --start 2026.03.01 --end 2026.05.31
```

Open the resulting `WorkingFolder/Visualization/Top10_FIRST_LAST.html` in a browser. The file includes the chart data and works offline. On first use, the full archive opens on the latest week, and a clip with earlier history opens on its first week.

Drag the slider to move smoothly in either direction. Release it anywhere between weeks and press Play to continue from that exact point. The week number and date show the nearest chart. Use the left and right arrow keys to step through individual weeks and Home and End to jump to either end. Playing from the last week restarts the chart. While paused, hover over a song to highlight its trail.

The player and video use the same color for all songs by the first credited artist, including collaborations. Colors stay consistent across date ranges. Each track keeps its own line, and the label shows the full artist credit.

Choose **Artist colors** beside the timeline or click a rank badge to edit that artist directly. The menu lists this week's lead artists first, followed by the other artists in the chart. Drag around the wheel to change hue, move toward the center for less saturation, and adjust brightness below. You can also enter a six-digit hex color. **Reset color** restores the selected artist's original color. **Done** closes the menu and resumes playback if it was running.

The player saves changes in browser storage when available. Browsers can store preferences separately for each local HTML file. These edits affect playback only and leave CSVs and video exports unchanged.

On macOS, the exporter uses Swift to read album covers from your local Music library. It checks the track ID and known replacement IDs first. If those are missing, it uses an exact title and artist match only when a single library track matches. The HTML embeds each distinct thumbnail once, so covers work offline. Missing covers get a music note. If no artwork is available, the chart uses its original layout. Add `--no-artwork` to skip the lookup entirely.

### Import charts in the browser

Choose **Import CSVs** or drop one or more files from the same series onto the page. On a Mac, Shift-click a range or Command-click individual files. The player sorts them by ending date, opens on the latest chart and uses the first ten rows of each file in their original order. Press **Replay** to watch from the beginning. Gold rings on the slider mark missing dates. Lines and rank comparisons stop at those gaps.

Keep the exported filenames, such as `SongChart_2026.01.30_2026.01.02.csv`. The first date is the end of the period and the second is its start. The player reads UTF-8 song charts with the columns `Track ID`, `Play Count`, `Total Played Minutes` and `Artist - Title`. You can select the entire set of CSVs in the four-week folder. Song charts take priority over companion artist charts. Select only `ArtistChart_*.csv` for artist rankings or only legacy `Chart_*.csv` for play counts.

**Each valid import replaces the entire previous chart.** Select every date you want to keep. For example, importing the 52 weekly files ending January 2 through December 25, 2026 makes January 2 week 1. All entries on that date start as new, and the graph, slider, artist menu and re-entry history use only those 52 files. An invalid selection leaves the last good chart intact.

The browser processes the files locally and saves just the latest Top 10 series for that page. Reopening it in the same browser profile restores the selection while site storage is available. Clearing site data removes it. Artist color preferences are saved separately. Dated players can reuse covers already embedded for matching track IDs. Imports leave the HTML and CSV files unchanged.

### Four-week Top 10

```sh
python3 ChartVideo.py --interactive --weeks 4
```

Each point ranks the previous 28 days by listening minutes. Chart dates are seven days apart, so adjacent charts share three weeks of listening. The player reads the song CSVs in `WorkingFolder/4️⃣四周榜/` and writes `WorkingFolder/Visualization/Top10_4Week_FIRST_LAST.html`. Use `--start` and `--end` to select chart ending dates. Omit `--interactive` for a silent movie.

To fill gaps without editing the archive, put rebuilt song CSVs in `WorkingFolder/Visualization/Recovered/4WeekCharts/`. The player uses them only for missing dates between the first and last archived charts. Original files take precedence. To rebuild the four charts ending January 2–23, 2026 from the saved snapshots, run `python3 RollingCharts.py 4 2025.12.05 2026.01.23 --output WorkingFolder/Visualization/Recovered/4WeekCharts --overwrite` and regenerate the player.

## Make a silent Top 10 video

On macOS 13 or later with Swift installed (Xcode or Command Line Tools), run this from the project folder to render the March–May 2026 prototype.

```sh
python3 ChartVideo.py --start 2026.03.01 --end 2026.05.31
```

The script reads `WorkingFolder/1️⃣周榜/SongCharts/` in order by week ending date. Both date bounds are inclusive. Omit both to render the entire archive. The renderer uses Core Graphics and AVFoundation without opening Music. It writes a silent 1080p, 60 fps H.264 movie to `WorkingFolder/Visualization/Top10_FIRST_LAST.mp4`, with three seconds per week. Rerunning the same range replaces the movie after a successful export.

Each line follows a song across consecutive Top 10 appearances. The opening frame includes up to four previous weeks. `NEW` marks a song’s first Top 10 appearance in the archive and `RE` marks a return. Arrows show how far a song moved since last week. A week with fewer than ten qualifying songs leaves the remaining positions empty.

## Other commands

| Command | What it does |
| --- | --- |
| `python3 DuplicateTracksQuery.py "Title"` | Lists exact matches. With two matches it prints a candidate CSV row. Check the old and new ID order before copying it. |
| `python3 PlaylistTracksQuery.py "Playlist name"` | Prints track details. The default playlist is `_weekly_played_`. |
| `python3 PlaylistAnalyzer.py` | Opens the playlist picker and prints lifetime play counts. |
| `python3 PlayTrackNTimes.py "Title" 3 --artist "Artist" --album "Album"` | Controls playback. Artist and album filters are optional. Multiple matches stop the command. |

For tracks longer than 31 seconds, the playback tool plays just over 30 seconds and seeks to the final half-second. Shorter tracks play to the end. Music may update its local play count later.

## Development

The top-level Python scripts are command-line entry points. [weekly_chart/exports.py](weekly_chart/exports.py) reads snapshots and computes play-count changes. [weekly_chart/music.py](weekly_chart/music.py) runs AppleScripts. The query and playback tools run their sources from [applescript/](applescript/) directly.

Run `python3 -m unittest` for offline tests with temporary CSVs and simulated Music responses. Run `node --test tests/test_csv_import.js` to test the browser importer. After editing the exporter, rebuild its Script Editor file with `osacompile -o PlayCountExporter.scpt applescript/PlayCountExporter.applescript`.

Keep the root `.scpt` helpers beside the scripts. `_archived/` contains older implementations. Git ignores `WorkingFolder/` and new files in `_backup/`. Existing committed backup charts remain in Git.
