import csv
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import CsvHelper
import RollingCharts
from weekly_chart.charts import SONG_HEADER, TrackInfo, write_csv
from weekly_chart.music import get_track_metadata
from weekly_chart.rolling import chart_windows


class RollingTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.working = Path(temp.name)
        self.exports = self.working / "AllExports"
        self.charts = self.working / "4️⃣四周榜"
        folder = patch("CsvHelper.WORKING_FOLDER_DIR", self.working)
        folder.start()
        self.addCleanup(folder.stop)
        lookup = patch("weekly_chart.rolling.get_track_metadata", return_value={})
        self.lookup = lookup.start()
        self.addCleanup(lookup.stop)
        self.args = ["--weeks", "4", "--start", "2025.09.19", "--end", "2025.10.17"]

    def snapshot(self, day, *rows):
        write_csv(self.exports / f"AllExport_{day}/export_1.csv", rows, ["ID", "Played Count"])

    def test_inclusive_rolling_windows(self):
        start, end = date(2025, 9, 19), date(2025, 12, 26)
        pairs = chart_windows(4, start, end)
        self.assertEqual(len(pairs), 11)
        self.assertEqual(pairs[0], (start, date(2025, 10, 17)))
        self.assertEqual(pairs[-1], (date(2025, 11, 28), end))
        for i, (earlier, later) in enumerate(pairs):
            self.assertEqual(earlier, start + timedelta(weeks=i))
            self.assertEqual(later - earlier, timedelta(days=28))
        for bad in [(0, start, end), (4, end, start), (15, start, end)]:
            with self.assertRaises(ValueError):
                chart_windows(*bad)

    def test_positional_range_matches_named_options_without_prompting(self):
        self.snapshot("2025.09.19", ("a", 1))
        self.snapshot("2025.10.17", ("a", 5))
        self.lookup.return_value = {"a": TrackInfo("A", "Song", 60)}
        custom = self.working / "custom"
        with patch("builtins.input", side_effect=AssertionError), redirect_stdout(io.StringIO()):
            RollingCharts.main(["4", "2025.09.19", "2025.10.17", "--output", str(custom)])
            RollingCharts.main(self.args)
        for prefix in ("SongChart", "ArtistChart"):
            name = f"{prefix}_2025.10.17_2025.09.19.csv"
            self.assertEqual((custom / name).read_bytes(), (self.charts / name).read_bytes())

    def test_incomplete_or_conflicting_positional_range_is_rejected(self):
        for args in (["4", "2025.09.19"], ["4", "2025.09.19", "2025.10.17", "--weeks", "2"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                RollingCharts.main(args)
            self.assertEqual(error.exception.code, 2)
        self.lookup.assert_not_called()

    def test_prompted_export_compares_endpoints_and_preserves_existing_pairs(self):
        self.snapshot("2025.09.19", ("a", 9))
        self.snapshot("2025.09.26", ("a", 10))
        self.snapshot("2025.10.17", ("a", 12), ("b", 1))
        self.snapshot("2025.10.24", ("a", 12), ("b", 3))
        self.lookup.return_value = {
            "a": TrackInfo("A & B", "Together", 120),
            "b": TrackInfo("B", "Solo", 90),
        }
        with patch("builtins.input", side_effect=["4", "2025.09.19", "2025.10.24"]):
            with redirect_stdout(io.StringIO()):
                RollingCharts.main([])
        self.lookup.assert_called_once_with({"a", "b"})
        self.assertEqual(len(list(self.charts.glob("*.csv"))), 4)
        song = self.charts / "SongChart_2025.10.17_2025.09.19.csv"
        with song.open(newline="") as file:
            self.assertEqual(list(csv.reader(file)), [
                list(SONG_HEADER), ["a", "3", "6.0", "A & B - Together"]
            ])
        artist = self.charts / "ArtistChart_2025.10.24_2025.09.26.csv"
        self.assertEqual(artist.read_text(), "8.50,B\n4.00,A & B\n4.00,A\n")
        song.write_text("existing")
        with redirect_stdout(io.StringIO()):
            RollingCharts.main(self.args)
        self.assertEqual(song.read_text(), "existing")
        self.assertEqual(self.lookup.call_count, 1)

    def test_missing_track_uses_live_replacement_before_archive(self):
        self.snapshot("2025.09.19", ("a", 1))
        self.snapshot("2025.10.17", ("a", 5))
        (self.exports / "removed-duplicates.csv").write_text("Old ID,New ID\na,b\nb,c\n")
        self.lookup.return_value = {"c": TrackInfo("Artist", "Current", 90)}
        all_time = self.working / "ALL TIME/SongChart_Playlist_ALLTIME.csv"
        write_csv(all_time, [["a", 3, 9, "Artist - Earlier"]], SONG_HEADER)
        with redirect_stdout(io.StringIO()):
            RollingCharts.main(self.args)
        self.lookup.assert_called_once_with({"a", "b", "c"})
        song = self.charts / "SongChart_2025.10.17_2025.09.19.csv"
        self.assertIn("a,4,6.0,Artist - Current", song.read_text())

    def test_archived_seconds_and_artist_only_credits(self):
        self.snapshot("2025.09.19", ("a", 2))
        self.snapshot("2025.10.17", ("a", 6), ("b", 1), ("c", 2))
        self.lookup.return_value = {"a": TrackInfo("A & B", "Live", 101)}
        all_time = self.working / "ALL TIME/SongChart_Playlist_ALLTIME.csv"
        write_csv(all_time, [["a", 3, 9, "A - Earlier"], ["b", 10, 20, "B - Deleted"]], SONG_HEADER)
        data = [{"artist": "C", "minutes": 2.67, "plays": {"c": 2}}]
        (self.exports / "archived-artist-minutes.json").write_text(json.dumps(data))
        with redirect_stdout(io.StringIO()) as output:
            RollingCharts.main(self.args)
        self.assertNotIn("Warning", output.getvalue())
        artist = self.charts / "ArtistChart_2025.10.17_2025.09.19.csv"
        self.assertEqual(artist.read_text(), "8.73,B\n6.73,A & B\n6.73,A\n2.67,C\n")
        song = self.charts / "SongChart_2025.10.17_2025.09.19.csv"
        self.assertIn("a,4,6.73,A & B - Live", song.read_text())

    @patch("CsvHelper.create_playlist_from_pids")
    def test_other_intervals_match_csvhelper_without_playlists(self, playlist):
        self.snapshot("2025.09.19", ("a", 9))
        self.snapshot("2025.10.03", ("a", 13), ("b", 3))
        metadata = {
            "a": TrackInfo("A, B & C", "Together", 151),
            "b": TrackInfo("B", "Solo", 73),
        }
        self.lookup.return_value = metadata
        with redirect_stdout(io.StringIO()), patch.object(
            CsvHelper, "get_track_info", side_effect=metadata.__getitem__
        ):
            CsvHelper.compare_play_count_records_by_dates("2025.10.03", "2025.09.19")
            RollingCharts.main(["--weeks", "2", "--start", "2025.09.19", "--end", "2025.10.03"])
        for prefix in ("SongChart", "ArtistChart"):
            filename = f"{prefix}_2025.10.03_2025.09.19.csv"
            self.assertEqual(
                (self.working / "2️⃣双周榜" / filename).read_bytes(),
                (self.working / filename).read_bytes(),
            )
        playlist.assert_not_called()

    def test_later_missing_snapshot_prevents_partial_batch(self):
        self.snapshot("2025.09.19", ("a", 1))
        self.snapshot("2025.09.26", ("a", 2))
        self.snapshot("2025.10.17", ("a", 5))
        self.lookup.return_value = {"a": TrackInfo("A", "Song", 100)}
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as errors:
            with self.assertRaises(SystemExit):
                RollingCharts.main(self.args[:-1] + ["2025.10.24"])
        self.assertIn("Missing export", errors.getvalue())
        self.assertFalse(list(self.charts.iterdir()))

    def test_missing_metadata_warns_and_continues_across_windows(self):
        self.snapshot("2025.09.19", ("a", 1), ("deleted", 1))
        self.snapshot("2025.09.26", ("a", 2), ("deleted", 4))
        self.snapshot("2025.10.17", ("a", 5), ("deleted", 5))
        self.snapshot("2025.10.24", ("a", 7), ("deleted", 5))
        self.lookup.return_value = {"a": TrackInfo("A", "Song", 60)}
        with redirect_stdout(io.StringIO()) as output:
            RollingCharts.main(self.args[:-1] + ["2025.10.24"])
        self.lookup.assert_called_once_with({"a", "deleted"})
        self.assertIn("Warning: Missing track metadata for deleted. Skipping 4 plays.", output.getvalue())
        self.assertIn("Warning: Missing track metadata for deleted. Skipping 1 play.", output.getvalue())
        for suffix, plays in [("2025.10.17_2025.09.19", 4), ("2025.10.24_2025.09.26", 5)]:
            song = self.charts / f"SongChart_{suffix}.csv"
            with song.open(newline="") as file:
                self.assertEqual(list(csv.reader(file)), [
                    list(SONG_HEADER), ["a", str(plays), f"{plays}.0", "A - Song"]
                ])
            artist = self.charts / f"ArtistChart_{suffix}.csv"
            self.assertEqual(artist.read_text(), f"{plays}.00,A\n")

    @patch("weekly_chart.music.run_script")
    def test_bulk_music_lookup_keeps_whole_seconds_and_missing_ids_separate(self, run):
        run.return_value = '{"a":["Artist","Title",100.9]}'
        self.assertEqual(get_track_metadata({"b", "a"}), {"a": TrackInfo("Artist", "Title", 100)})
        run.assert_called_once_with("applescript/TrackMetadata.js", "a", "b")
