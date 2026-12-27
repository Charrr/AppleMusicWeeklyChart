import csv
import io
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import DuplicateTracksQuery
import PlaylistAnalyzer
import PlaylistTracksQuery
from weekly_chart import music
from weekly_chart.charts import TrackInfo


class MusicTests(unittest.TestCase):
    @patch.object(music, "run_script")
    def test_duration_uses_whole_seconds_in_either_locale(self, run):
        for duration in ["182,9", "182.9", "182"]:
            run.return_value = f"Artist ::: Side A ::: Part 1 ::: {duration}"
            expected = TrackInfo("Artist", "Side A ::: Part 1", 182)
            self.assertEqual(music.get_track_info("pid"), expected)
        run.return_value = "no metadata"
        with self.assertRaises(ValueError):
            music.get_track_info("pid")

    @patch("weekly_chart.music.subprocess.run")
    def test_query_arguments_and_multiline_results(self, run):
        name = 'Mix "A", B'
        first = "\x1f".join(["a", "One, Two", "Artist", "Album\nName", "3"])
        second = "\x1f".join(["b", "Three", "", "", "0"])
        run.return_value.stdout = first + "\x1e" + second + "\n"
        rows = PlaylistTracksQuery.get_playlist_tracks(name)
        self.assertEqual(run.call_args.args[0][-2:], ["playlist", name])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["album"], "Album\nName")
        self.assertEqual(rows[0]["title"], "One, Two")
        self.assertEqual(rows[1]["artist"], "")
        self.assertEqual(rows[1]["played_count"], 0)

    @patch.object(music, "run_script", return_value="")
    def test_cancelled_picker_and_empty_playlist(self, run):
        self.assertEqual(PlaylistAnalyzer.read_tracks_from_playlist(), [])
        with redirect_stdout(io.StringIO()):
            music.create_playlist_from_pids([], "Empty")
        run.assert_called_once_with("applescript/QueryTracks.applescript", "choose", "")

    @patch("weekly_chart.music.subprocess.run")
    def test_music_errors_are_not_used_as_metadata(self, run):
        run.side_effect = subprocess.CalledProcessError(1, ["osascript"], stderr="Music unavailable")
        with self.assertRaisesRegex(RuntimeError, "Music unavailable"):
            music.get_track_info("pid")

    def test_duplicate_row_only_for_an_unambiguous_pair(self):
        track = {"artist": "A, B", "title": 'Say "Hi"', "album": ""}
        for count in range(4):
            rows = [dict(track, persistent_id=str(i)) for i in range(count)]
            with redirect_stdout(io.StringIO()) as output:
                DuplicateTracksQuery.print_tracks(rows)
            result = output.getvalue().strip().splitlines()
            if count == 2:
                self.assertEqual(next(csv.reader([result[-1]])), ["0", "1", "A, B", 'Say "Hi"'])
            else:
                self.assertFalse(any(line.startswith("0,") for line in result))
