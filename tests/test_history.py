import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from weekly_chart.charts import SONG_HEADER, write_csv
from weekly_chart.history import build_timeline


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
        self.assertEqual(len({s["color"] for s in first["songs"]}), 10)
        song = second["songs"][2]
        self.assertEqual((song["rank"], song["artist"], song["title"]), (3, "A, B & C", "歌 - a"))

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
