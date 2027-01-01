import csv
import io
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

import CsvHelper
from weekly_chart.charts import (
    SONG_HEADER,
    TrackInfo,
    build_charts,
    credited_artists,
    read_pids_from_csv,
)
from weekly_chart.exports import (
    get_delta_played_counts,
    read_ids_and_played_counts_from_csv_batches as read_batches,
)
from weekly_chart.music import TrackNotFound


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        working_folder = patch.object(CsvHelper, "WORKING_FOLDER_DIR", self.root)
        working_folder.start()
        self.addCleanup(working_folder.stop)
        self.exports = self.root / "AllExports"
        self.old = self.exports / "AllExport_2026.12.18"
        self.new = self.exports / "AllExport_2026.12.25"
        self.old.mkdir(parents=True)
        self.new.mkdir()

    def batch(self, directory, rows, number=1):
        # The AppleScript exporter uses carriage returns, including after the header.
        (directory / f"export_{number}.csv").write_text(
            "ID,Played Count\r" + rows, encoding="utf-8"
        )

    def test_multiple_batches_and_replacements(self):
        self.batch(self.old, "old,10\rkept,4\runchanged,1\r")
        self.batch(self.old, "reset,9\r", 2)
        self.batch(self.new, "kept,14\runchanged,1\r")
        self.batch(self.new, "reset,2\radded,5\r", 2)
        self.batch(self.new, "", 3)
        (self.exports / "removed-duplicates.csv").write_text("Old ID,New ID,,\nold,kept,,\n")
        expected = {"kept": 4, "reset": -7, "added": 5}
        self.assertEqual(get_delta_played_counts(self.new, self.old), expected)

    def test_mapping_only_applies_when_the_original_disappears(self):
        (self.exports / "removed-duplicates.csv").write_text("Old ID,New ID\noriginal,other\n")
        self.batch(self.old, "original,87\rother,7\r")
        self.batch(self.new, "original,90\rother,11\r")
        self.assertEqual(get_delta_played_counts(self.new, self.old), {"original": 3, "other": 4})
        self.batch(self.old, "other,7\r")
        self.batch(self.new, "other,11\r")
        self.assertEqual(get_delta_played_counts(self.new, self.old), {"other": 4})

    @patch.object(CsvHelper, "create_playlist_from_pids")
    @patch("weekly_chart.music.subprocess.run")
    def test_missing_track_uses_replacement_for_metadata_and_playlist(self, run, create):
        self.batch(self.old, "old,10\rkept,4\r")
        self.batch(self.new, "old,15\rkept,7\r")
        (self.exports / "removed-duplicates.csv").write_text("Old ID,New ID,,\nold,kept,,\n")
        missing = subprocess.CalledProcessError(1, ["osascript"], stderr="Can't get track (-1728)\n")
        track = Mock(stdout="Artist ::: Song ::: 120.5\n")
        run.side_effect = [missing, track, track]
        with redirect_stdout(io.StringIO()):
            CsvHelper.main(["2026.12.25"])
        self.assertEqual([c.args[0][-1] for c in run.call_args_list], ["old", "kept", "kept"])
        create.assert_called_once_with(["kept"], "📅 周榜 2026.12.25")
        with (self.root / "SongChart_2026.12.25_2026.12.18.csv").open() as file:
            self.assertEqual(list(csv.reader(file))[1:], [
                ["old", "5", "10.0", "Artist - Song"],
                ["kept", "3", "6.0", "Artist - Song"],
            ])
        artist = self.root / "ArtistChart_2026.12.25_2026.12.18.csv"
        self.assertEqual(artist.read_text(), "16.00,Artist\n")

    @patch.object(CsvHelper, "create_playlist_from_pids")
    @patch("weekly_chart.music.subprocess.run")
    def test_unmapped_missing_track_is_skipped_and_later_tracks_still_chart(self, run, create):
        self.batch(self.old, "missing,1\rkept,4\r")
        self.batch(self.new, "missing,6\rkept,7\r")
        (self.exports / "removed-duplicates.csv").write_text("Old ID,New ID\nother,kept\n")
        run.side_effect = [
            subprocess.CalledProcessError(1, ["osascript"], stderr="Can't get track (-1728)\n"),
            Mock(stdout="Artist ::: Song ::: 120\n"),
        ]
        with redirect_stdout(io.StringIO()) as output:
            CsvHelper.main(["2026.12.25"])
        self.assertIn("Missing track missing. Skipping 5 plays.", output.getvalue())
        song = self.root / "SongChart_2026.12.25_2026.12.18.csv"
        self.assertEqual(read_pids_from_csv(song), ["kept"])
        artist = self.root / "ArtistChart_2026.12.25_2026.12.18.csv"
        self.assertEqual(artist.read_text(), "6.00,Artist\n")
        create.assert_called_once_with(["kept"], "📅 周榜 2026.12.25")

    @patch.object(CsvHelper, "get_track_info")
    def test_original_wins_and_replacement_cycles_stop(self, lookup):
        self.batch(self.old, "a,1\r")
        self.batch(self.new, "a,4\r")
        (self.exports / "removed-duplicates.csv").write_text("Old ID,New ID\na,b\nb,c\nc,a\n")
        with redirect_stdout(io.StringIO()):
            lookup.return_value = TrackInfo("A", "Original", 60)
            CsvHelper.main(["2026.12.25", "--no-playlist"])
            lookup.assert_called_once_with("a")
            lookup.reset_mock()
            lookup.side_effect = TrackNotFound("missing")
            song = CsvHelper.compare_play_count_records_by_dates("2026.12.25", "2026.12.18")
            self.assertEqual(read_pids_from_csv(song), [])
            self.assertEqual(lookup.call_args_list, [call("a"), call("b"), call("c")])

    @patch("weekly_chart.music.subprocess.run")
    def test_other_music_errors_do_not_trigger_replacement(self, run):
        self.batch(self.old, "a,1\r")
        self.batch(self.new, "a,4\r")
        (self.exports / "removed-duplicates.csv").write_text("Old ID,New ID\na,b\n")
        run.side_effect = subprocess.CalledProcessError(1, ["osascript"], stderr="Denied (-1743)")
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, "Denied"):
            CsvHelper.compare_play_count_records_by_dates("2026.12.25", "2026.12.18")
        run.assert_called_once()

    def test_bad_exports_are_rejected(self):
        with self.assertRaises(FileNotFoundError):
            read_batches(self.root / "missing")
        with self.assertRaisesRegex(ValueError, "No play-count data"):
            read_batches(self.old)
        self.batch(self.old, "A,not-a-count\r")
        with self.assertRaisesRegex(ValueError, "export_1.csv:2"):
            read_batches(self.old)
        self.batch(self.old, "A,1\r")
        self.batch(self.old, "C,2\r", 3)
        with self.assertRaisesRegex(ValueError, "missing export_2.csv"):
            read_batches(self.old)
        self.batch(self.old, "", 2)
        with self.assertRaisesRegex(ValueError, "Empty export batch"):
            read_batches(self.old)

    def test_interrupted_export_is_rejected_even_with_valid_batches(self):
        self.batch(self.old, "A,1\r")
        (self.old / ".incomplete").mkdir()
        with self.assertRaisesRegex(ValueError, "interrupted"):
            read_batches(self.old)

    def test_cli_flushes_one_tab_separated_line_per_track(self):
        self.batch(self.old, "A,1\rB,4\r")
        self.batch(self.new, "A,4\rB,2\r")
        self.batch(self.new, "C,1\r", 2)
        # A buffered stream exposes only what the CLI has flushed so far.
        buffer = io.BytesIO()
        seen = []

        def lookup(pid):
            seen.append(buffer.getvalue().decode())
            return TrackInfo("A & B", f"Song\n{pid}", 90)

        with io.TextIOWrapper(buffer, encoding="utf-8") as output, redirect_stdout(output):
            with patch.object(CsvHelper, "get_track_info", side_effect=lookup):
                CsvHelper.main(["2026.12.25", "--no-playlist"])
            result = buffer.getvalue().decode()

        first, second = seen
        self.assertIn("Reading AllExport_2026.12.18", first)
        self.assertIn("Reading AllExport_2026.12.25", first)
        self.assertIn("[2/2] Read export_2.csv (3 tracks so far)", first)
        self.assertTrue(first.endswith("Found 2 tracks with new plays.\n"))
        self.assertEqual(second, first + "[001/2] 3 plays\t4.50 min\tA & B\tSong A\n")
        self.assertTrue(result.startswith(second + "[002/2] 1 play\t1.50 min\tA & B\tSong C\nWrote "))
        self.assertNotIn("Creating playlist", result)

    @patch.object(CsvHelper, "create_playlist_from_pids")
    @patch.object(CsvHelper, "get_track_info")
    def test_cli_writes_both_charts_and_creates_playlist_in_rank_order(self, lookup, create):
        self.batch(self.old, "A,2\rB,4\r")
        self.batch(self.new, "A,6\rB,7\rC,2\r")
        lookup.side_effect = {
            "A": TrackInfo("MARINA", "Short", 60),
            "B": TrackInfo("B", "Long, Live", 120),
            "C": TrackInfo("Marina and The Diamonds", "Bonus", 90),
        }.__getitem__
        with redirect_stdout(io.StringIO()):
            CsvHelper.main(["2026.12.25"])
            self.assertEqual(lookup.call_args_list, [call("A"), call("B"), call("C")])
            create.assert_called_once_with(["B", "A"], "📅 周榜 2026.12.25")
            song_path = self.root / "SongChart_2026.12.25_2026.12.18.csv"
            self.assertEqual(read_pids_from_csv(song_path), ["B", "A"])
            with song_path.open(newline="") as file:
                expected = [
                    list(SONG_HEADER),
                    ["B", "3", "6.0", "B - Long, Live"],
                    ["A", "4", "4.0", "MARINA - Short"],
                ]
                self.assertEqual(list(csv.reader(file)), expected)
            artist_path = self.root / "ArtistChart_2026.12.25_2026.12.18.csv"
            self.assertEqual(artist_path.read_text(), "7.00,MARINA\n6.00,B\n")

            create.reset_mock()
            CsvHelper.main(["2026.12.25", "--no-playlist"])
            custom = self.root / "custom" / "SongChart_test.csv"
            CsvHelper.compare_play_count_records_by_dates("2026.12.25", "2026.12.18", custom)
            self.assertTrue(custom.with_name("ArtistChart_test.csv").exists())
            create.assert_not_called()

    @patch.object(CsvHelper, "get_track_info")
    def test_missing_baseline_does_not_replace_an_existing_chart(self, lookup):
        self.batch(self.new, "A,100\r")
        chart = self.root / "SongChart_2026.12.25_2026.12.18.csv"
        chart.write_text("existing")
        with redirect_stdout(io.StringIO()):
            with self.assertRaises(ValueError):
                CsvHelper.compare_play_count_records_by_dates("2026.12.25", "2026.12.18")
        lookup.assert_not_called()
        self.assertEqual(chart.read_text(), "existing")


class RankingTests(unittest.TestCase):
    def test_artist_rules(self):
        combined = "Tyler, The Creator, Kingfisher & Years & Years"
        self.assertEqual(
            credited_artists(combined),
            [combined, "Tyler, The Creator", "Racing Mount Pleasant", "Years & Years"],
        )
        self.assertEqual(credited_artists("The Mamas & The Papas"), ["The Mamas & The Papas"])
        self.assertEqual(
            credited_artists("Lana Del Ray & May Jailer"),
            ["Lana Del Ray & May Jailer", "Lana Del Rey"],
        )

    def test_thresholds_ignored_artists_and_collaborations(self):
        lookup = Mock(
            side_effect=[
                TrackInfo("Official Library Study Collection", "Excluded", 300),
                TrackInfo("A, B & C", "Collaboration", 100),
            ]
        )
        songs, artists = build_charts([("1", 9), ("2", 1), ("3", 0), ("4", -2)], lookup)
        self.assertEqual(lookup.call_count, 2)
        self.assertEqual(songs, [])
        self.assertEqual(artists, [("1.67", name) for name in ("A, B & C", "A", "B", "C")])

    def test_calendar_boundaries(self):
        self.assertEqual(CsvHelper.previous_date("2024.03.31", 0, 1), "2024.02.29")
        self.assertEqual(CsvHelper.previous_date("2024.02.29", 0, 12), "2023.02.28")
        self.assertEqual(CsvHelper.previous_date("2026.01.01", 7, 0), "2025.12.25")

    def test_invalid_date_does_not_fall_back_to_today(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            CsvHelper.main(["2026.02.31"])
        self.assertEqual(error.exception.code, 2)
