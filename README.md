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

The batch reuses track details from Music across windows. If neither the exported ID nor its replacement is available in Music, it looks up the track in `WorkingFolder/ALL TIME/SongChart_Playlist_ALLTIME.csv`. For tracks below the song threshold, `WorkingFolder/AllExports/archived-artist-minutes.json` can supply artist totals from earlier charts. Each entry documents its source and only applies when all listed IDs are missing and their play counts match.

If a track still has no metadata, the script prints its ID and skipped play count for each affected window, leaves those plays out of both charts, and continues. Missing or invalid snapshots still stop the batch before it replaces any charts.

## Reading the results

- `SongChart_END_START.csv` contains the persistent track ID, play count, minutes, and artist/title. Songs need at least three plays. Minutes use whole track seconds multiplied by plays, divided by 60.
- `ArtistChart_END_START.csv` has no header. Each row contains minutes and artist name. One play is enough. A collaboration credits the full artist string and each individual artist. Artist totals can therefore overlap.
- [weekly_chart/charts.py](weekly_chart/charts.py) sets the play threshold. Edit [artist-rules.json](artist-rules.json) to change how the scripts handle artist names.

A track appearing for the first time contributes its full count. To link a removed duplicate to its replacement, add a row to `WorkingFolder/AllExports/removed-duplicates.csv` with the header `Old ID,New ID,Artist,Title`. Only the first two columns are used. Play counts carry over when the old ID disappears between exports. While both IDs still exist, each keeps its own count.

When rebuilding older charts, CsvHelper and RollingCharts use the exported ID first. If Music can't find it, they follow the replacement IDs in the same file for the artist, title and duration. Song CSVs keep the exported ID. CsvHelper adds the available track to the playlist once, even if both IDs charted.

If Music can't find the track or any listed replacement, CsvHelper reports the ID and skipped play count, leaves it out of both charts and the playlist, and continues. Other Music errors still stop the comparison.

Missing, empty, or malformed exports stop the comparison. The exporter leaves an `.incomplete` folder if interrupted. Retry the export that day before generating charts. Older exports have no completion marker, so check that their final batch is present.

## Artist rules

`CsvHelper.py`, `RollingCharts.py` and `ChartVideo.py` load [artist-rules.json](artist-rules.json) from the project root on each run. Keep all three keys in the UTF-8 JSON file. Use `[]` for an empty list and `{}` for an empty alias map.

| Key | How it works |
| --- | --- |
| `ARTISTS_TO_IGNORE` | Skip a matching artist or alias target before ranking. On song charts the full credit must match. The empty string covers missing artist names. |
| `ARTIST_ALIASES` | Map each alternate name to its preferred name, for example `"May Jailer": "Lana Del Rey"`. Artist charts combine their minutes. Song charts keep the full credit and use the preferred lead artist for colors. |
| `GROUP_NAMES` | Treat each listed name as one act even if it contains separators, such as `Tyler, The Creator`, `Black Country, New Road` or `Years & Years`. |

Use the preferred name directly for each alias. Matching ignores case and extra spaces. A malformed file stops the scripts before they write charts. Changes apply on the next run and leave existing CSVs untouched.

## Explore the interactive Top 10

Run `python3 ChartVideo.py --site` once to create a reusable player at `WorkingFolder/Visualization/index.html`. Bookmark that file or host it as a static page. It opens with an empty import screen and contains no listening history, local track IDs or album covers. You can import each new batch of CSVs without running Python again.

To start with your existing charts and embedded covers, run `python3 ChartVideo.py --interactive` for the whole archive, or choose a range of week ending dates.

```sh
python3 ChartVideo.py --interactive --start 2026.03.01 --end 2026.05.31
```

Open the resulting `WorkingFolder/Visualization/Top10_FIRST_LAST.html` in a browser. The file includes the chart data and works offline. On first use, the full archive opens on the latest week, and a clip with earlier history opens on its first week.

The **Charrrrbard Hot 10** header shows the selected chart’s start and end dates. Narrow windows use short month names. The timeline still marks charts by their ending dates.

Drag the slider to move smoothly in either direction. Release it anywhere between weeks and press Play to continue from that exact point. The week number and date range follow the nearest chart. Use the left and right arrow keys to step through individual weeks and Home and End to jump to either end. Playing from the last week restarts the chart. On wide screens, hover over a song while paused to highlight its trail.

Each rank stays level for the last 10% of the interval before a date and the first 10% after it. At **×1** that gives you 0.2 seconds to read the chart at each date. A cubic curve eases the rank into and out of motion over the middle 80% of each interval. The timeline keeps scrolling at the selected speed. The same motion applies when scrubbing and in exported videos.

At 600 px wide or less, including a resized desktop window, the player shows four dates at a time. Titles and artists sit below the artwork, and arrows beside the minutes show the direction of rank changes. Tap or click a title to highlight its trail and see the full credit in the header. Select it again, press Escape or use the × button to clear the highlight. The numbered circles still open the artist color editor.

The player and video use the same color for all songs by the first credited artist, including collaborations. Colors stay consistent across date ranges. Each track keeps its own line, and the label shows the full artist credit.

Click **×1** beside the playback controls to adjust the speed. Drag the slider from **×0.1** to **×10** in increments of 0.1, type a multiplier, or choose a preset. At **×1**, each transition takes one second. At **×0.1** it takes ten seconds, and at **×5** it takes 0.2 seconds. The button shows the current speed. Click it again or press Escape to close the panel.

Changes take effect during playback and are saved in this browser when local storage is available. Older preferences are converted to the nearest tenth of normal speed. The setting applies to both song and artist charts, including MP4s exported from the player.

Open **…** (More options) beside the timeline for **Import CSVs**, **Artist colors**, **Artist rules** and **Export MP4**. Song charts also offer **Import covers**. Use the up and down arrow keys to navigate, Enter to select, or Escape to close the menu.

### Export playback to MP4

Set the speed and resize the window or rotate your device, then choose **… → Export MP4**. The player captures the window's aspect ratio and the speed at that moment. Resizing during export won't change the video. The player fits the frame within a 1080p pixel budget, rounding to even dimensions for H.264. The video includes the chart, dates, progress, colors and available artwork. Playback buttons and menus stay out of the picture.

The export runs from the first selectable date to the last, regardless of the slider position. For example, seven dates at **×2** give six transitions in three seconds. A single chart stays visible for one interval. The browser renders a silent 60 fps MP4 locally and starts the download when it's ready. Use **Download MP4** if the browser blocks the automatic download. Canceling or closing the dialog returns to the previous position.

Use a browser with H.264 encoding through WebCodecs, such as a recent Chrome or Safari. The separate macOS command below still uses its fixed landscape layout and timing.

### Adjust artist colors

Choose **Artist colors** or click a rank badge to edit that artist directly. The menu lists this week's lead artists first, followed by the other artists in the chart. Drag around the wheel to change hue, move toward the center for less saturation, and adjust brightness below. You can also enter a six-digit hex color or click the swatch beside it to open the system color picker.

To match an album cover, click the **Eyedropper** next to the hex field and hover over the cover. The magnifier shows the artwork under the crosshair and the exact hex color. Click to apply it, or use the arrow keys to move one artwork pixel at a time and press Enter. On a touchscreen, drag over the cover to preview colors and lift your finger to select one.

You can also tap a rank badge to copy its color. On supported browsers, choose **Pick from screen** to sample an artist photo or another part of your screen. Press Escape to cancel. **Reset color** restores the selected artist's original color. **Done** closes the menu and resumes playback if it was running.

### Save and restore artist colors

The player reads existing browser color preferences and saves each edit immediately. The private hosted player also syncs artist names and their custom colors to a separate `artist-colors.json` for each signed-in user. The message below the wheel shows the save status. Offline changes retry on reconnect or the next visit. These preferences affect playback and MP4s exported from the player.

Standalone HTML files keep colors in the browser. Browsers can separate local files, profiles and websites. To move colors between them, reopen the player where you edited the colors and choose **… → Artist colors → Download colors**. In the other player, choose **Import colors** and select that file. Importing updates only the artists in the file. The backup includes previously customized artists even when they are absent from the current chart.

### Album covers for song charts

On macOS, the exporter uses Swift to read album covers from your local Music library. It checks the track ID and known replacement IDs first. If those are missing, it uses an exact title and artist match only when a single library track matches. The HTML embeds each distinct thumbnail once, so covers work offline. Missing covers get a music note. If no artwork is available, the chart uses its original layout. Add `--no-artwork` to skip the lookup entirely.

To include your own covers in the reusable player or refresh them after new tracks chart, put the dated song CSVs under `WorkingFolder` and run `python3 ChartVideo.py --site --with-covers`. This builds `WorkingFolder/Visualization/index.html` and `WorkingFolder/Visualization/song-covers.json`. Both include small JPEGs for songs in your Top 10s and a lookup table keyed by hashed track IDs. The cover file contains no artist names, song titles, dates, minutes or ranks. Keep these personalized files private.

The private player matches the bundled covers automatically, including when reopening a saved import. For new songs, choose **… → Import covers** and select the refreshed `song-covers.json`. This updates thumbnails without replacing your charts. The imported cover file stays in this browser. A plain `--site` build still omits personal artwork.

### Import artist rules in the browser

The player includes a copy of the rules from when it was built. Open **Artist rules** on the welcome screen or choose **… → Artist rules** while viewing a chart.

1. Edit [artist-rules.json](artist-rules.json) or use **Download JSON** to get the active rules.
2. Choose **Import Artist Rules** and select the edited file. The player validates all three sections before replacing the current rules. It recalculates the chart at the current slider position and remembers the rules for future imports in this browser.
3. Use **Restore defaults** to return to the rules built into the player.

The website cannot read changes to the project file automatically. Import the file again after editing it. Browser changes leave the project file, charts on disk, and other browsers unchanged.

### Import charts in the browser

Choose **Import CSVs** on the welcome screen or **… → Import CSVs** from the player. You can also drop one or more files from the same series onto the page. On a Mac, Shift-click a range or Command-click individual files. The player sorts them by ending date, opens on the latest chart and uses the first ten eligible rows of each file in their original order. Press **Replay** to watch from the beginning. Gold rings on the slider mark missing dates. Lines and rank comparisons stop at those gaps.

Keep the exported filenames, such as `SongChart_2026.01.30_2026.01.02.csv`. The first date is the end of the period and the second is its start. The player reads UTF-8 song charts with the columns `Track ID`, `Play Count`, `Total Played Minutes` and `Artist - Title`. You can select the entire set of CSVs in the four-week folder. Song charts take priority over companion artist charts. Select only `ArtistChart_*.csv` for artist rankings or only legacy `Chart_*.csv` for play counts.

**Each valid import replaces the entire previous chart.** Select every date you want to keep. For example, importing the 52 weekly files ending January 2 through December 25, 2026 makes January 2 week 1. All entries on that date start as new, and the graph, slider, artist menu and re-entry history use only those 52 files. An invalid selection leaves the last good chart intact.

The browser processes the files locally. It saves the ranked entries from only the latest selection for that page, including rows below the Top 10, so changing rules can promote previously hidden entries. Dated players and older browser saves may contain only the Top 10. Import the original CSVs once to make all rows available. Dated players can reuse covers already embedded for matching track IDs.

Reopening the player in the same browser profile restores the selection while site storage is available. Clearing site data removes the local selection, imported cover file, artist rules and local color preferences. Colors synced to the private site can load again after sign-in. Imports leave the HTML and CSV files unchanged.

### Artist charts and photos

Select only `ArtistChart_*.csv` files to see the artist Top 10. The player skips joint credits such as “ROSALÍA, Björk & Yves Tumor” before assigning ranks. Individual artists already have their own minutes in the CSV. If multiple names map to the same artist, the player adds their minutes and ranks the combined entry. Add any single act that the filter mistakes for a collaboration to `GROUP_NAMES`.

**Artist Photos** is on by default. It looks up visible artists by name on English Wikipedia and loads matching thumbnails from Wikimedia Commons. Click a photo for its credits and license. Names can be ambiguous, and missing pictures or an offline connection leave the artist’s initials visible. Turn the option off before importing to skip these lookups. The setting is remembered in the browser. The player never sends CSV files, dates, ranks or listening minutes to Wikimedia. Song charts retain full credits and use their existing cover artwork.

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

Run `python3 -m unittest` for offline tests with temporary CSVs and simulated Music responses. Run `node --test tests/*.js` to test imports, artwork matching and color storage. After editing the exporter, rebuild its Script Editor file with `osacompile -o PlayCountExporter.scpt applescript/PlayCountExporter.applescript`.

Keep the root `.scpt` helpers beside the scripts. `_archived/` contains older implementations. Git ignores `WorkingFolder/` and new files in `_backup/`. Existing committed backup charts remain in Git.
