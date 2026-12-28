import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import ChartVideo
from weekly_chart.charts import SONG_HEADER, first_artist_key, write_csv
from weekly_chart.history import artist_color, build_timeline


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)

    def chart(self, number, ids):
        end = date(2026, 3, 6) + timedelta(weeks=number)
        start = end - timedelta(days=7)
        path = self.directory / f"SongChart_{end:%Y.%m.%d}_{start:%Y.%m.%d}.csv"
        rows = [(pid, 3, 10.25, f"A, B & C - 歌 - {pid}") for pid in ids]
        write_csv(path, rows, SONG_HEADER)
        return path

    def test_ties_short_chart_and_weekly_movement(self):
        self.chart(0, "abcdefghijk")
        self.chart(1, "cbak")
        self.chart(2, "d")
        first, second, third = build_timeline(self.directory)["weeks"]
        self.assertEqual(len(first["songs"]), 10)
        self.assertEqual(len(second["songs"]), 4)
        self.assertEqual([s["move"] for s in second["songs"]], ["2", "0", "-2", "NEW"])
        self.assertEqual(third["songs"][0]["move"], "RE")
        self.assertEqual(first["songs"][3]["color"], third["songs"][0]["color"])
        self.assertEqual({s["color"] for s in first["songs"]}, {artist_color("A")})
        song = second["songs"][2]
        self.assertEqual((song["rank"], song["artist"], song["title"]), (3, "A, B & C", "歌 - a"))

    def test_lead_artist_colors_are_stable_across_tracks_and_clips(self):
        songs = [
            ("a", 9, 18, "ROSALÍA - Solo"),
            ("b", 7, 14, "ROSALÍA, Björk & Yves Tumor - Trio"),
            ("c", 6, 12, "Björk & ROSALÍA - Duet"),
        ]
        write_csv(self.chart(0, "a"), songs, SONG_HEADER)
        self.chart(1, "z")
        full = build_timeline(self.directory)["weeks"][0]["songs"]
        clip = build_timeline(self.directory, end=date(2026, 3, 6))["weeks"][0]["songs"]
        self.assertEqual(full[0]["color"], full[1]["color"])
        self.assertNotEqual(full[1]["color"], full[2]["color"])
        self.assertEqual(clip[1]["color"], full[0]["color"])
        self.assertEqual(full[1]["artist"], "ROSALÍA, Björk & Yves Tumor")
        self.assertEqual(artist_color("rosali\u0301a feat. A"), full[0]["color"])
        self.assertEqual(artist_color("Marina And The Diamonds"), artist_color("MARINA"))
        self.assertEqual(first_artist_key("Tyler, The Creator, A & B"), "tyler, the creator")
        self.assertEqual(first_artist_key("Years & Years & A"), "years & years")

    def test_slope_continues_through_a_climb_but_flattens_at_turns_and_gaps(self):
        for i, ids in enumerate(["bcda", "bca", "a", "ba", "b", "a"]):
            self.chart(i, ids)
        weeks = build_timeline(self.directory)["weeks"]
        slopes = [s["slope"] for w in weeks for s in w["songs"] if s["id"] == "a"]
        self.assertEqual(slopes, [0, -4 / 3, 0, 0, 0])

    def test_range_uses_history_beyond_four_visible_weeks(self):
        self.chart(0, "a")
        for i in range(1, 6):
            self.chart(i, "b")
        self.chart(6, "ab")
        self.chart(7, "c")
        chart = build_timeline(self.directory, date(2026, 4, 17), date(2026, 4, 17))
        self.assertEqual(chart["first"], 4)
        self.assertEqual(len(chart["weeks"]), 5)
        last = chart["weeks"][-1]
        self.assertEqual(last["date"], "2026.04.17")
        self.assertEqual([s["move"] for s in last["songs"]], ["RE", "-1"])

    def test_replacements_preserve_history_and_coexisting_rows(self):
        duplicates = self.directory / "ids.csv"
        write_csv(duplicates, [("a", "b")], ["Old ID", "New ID"])
        self.chart(0, "a")
        self.chart(1, "b")
        self.chart(2, "ab")
        weeks = build_timeline(self.directory, duplicates=duplicates)["weeks"]
        self.assertEqual(weeks[1]["songs"][0]["move"], "0")
        self.assertEqual([s["id"] for s in weeks[2]["songs"]], ["a", "b"])

    def test_refuses_missing_weeks_and_malformed_charts(self):
        with self.assertRaisesRegex(ValueError, "No weekly"):
            build_timeline(self.directory)
        self.chart(0, "a")
        self.chart(2, "b")
        with self.assertRaisesRegex(ValueError, "expected the week"):
            build_timeline(self.directory)
        self.chart(1, "aa")
        with self.assertRaisesRegex(ValueError, "duplicate track"):
            build_timeline(self.directory)
        self.chart(1, "a").write_text("Album,Artist\n")
        with self.assertRaisesRegex(ValueError, "header"):
            build_timeline(self.directory)

    def test_interactive_export_preserves_dates_and_untrusted_titles(self):
        songs = self.directory / "1️⃣周榜" / "SongCharts"
        songs.mkdir(parents=True)
        title = '歌 </script><script>alert("hi")</script>'
        for i in range(2):
            chart = self.chart(i, ["abc"])
            write_csv(chart, [("abc", 5, 15, f"Artist - {title}")], SONG_HEADER)
            chart.rename(songs / chart.name)
        with patch.object(ChartVideo, "WORKING", self.directory), redirect_stdout(io.StringIO()):
            ChartVideo.main(["--interactive", "--start", "2026.03.13", "--end", "2026.03.13"])
        folder = self.directory / "Visualization"
        page = (folder / "Top10_2026.03.13_2026.03.13.html").read_text(encoding="utf-8")
        self.assertNotIn(title, page)
        self.assertNotIn("__TIMELINE__", page)
        self.assertIn('type="range"', page)
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        timeline = json.loads(data)
        self.assertEqual(timeline["first"], 1)
        self.assertEqual(timeline["weeks"][1]["songs"][0]["title"], title)
        self.assertFalse(list(folder.glob("*.mp4")))
