import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import ChartVideo
from weekly_chart.artist_rules import load_artist_rules
from weekly_chart.charts import SONG_HEADER, first_artist_key, write_csv
from weekly_chart.history import artist_color, build_timeline


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)

    def chart(self, number, ids, window_weeks=1):
        end = date(2026, 3, 6) + timedelta(weeks=number)
        start = end - timedelta(weeks=window_weeks)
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

    def test_rank_samples_survive_climbs_turns_and_reentry(self):
        for i, ids in enumerate(["bcda", "bca", "a", "ba", "b", "a"]):
            self.chart(i, ids)
        weeks = build_timeline(self.directory)["weeks"]
        samples = [(s["rank"], s["move"]) for w in weeks for s in w["songs"] if s["id"] == "a"]
        self.assertEqual(samples, [(4, "NEW"), (3, "1"), (1, "2"), (2, "-1"), (1, "RE")])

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
        write_csv(duplicates, [("a", "b"), ("x", "y")], ["Old ID", "New ID"])
        self.chart(0, "a")
        self.chart(1, "b")
        self.chart(2, "ab")
        timeline = build_timeline(self.directory, duplicates=duplicates)
        weeks = timeline["weeks"]
        self.assertEqual(weeks[1]["songs"][0]["move"], "0")
        self.assertEqual([s["id"] for s in weeks[2]["songs"]], ["a", "b"])
        player = self.directory / "chart.html"
        ChartVideo.write_player(timeline, player, duplicates)
        page = player.read_text(encoding="utf-8")
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(data)["csvRules"]["originals"], {"b": "a"})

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

    def test_four_week_charts_advance_weekly_and_require_complete_windows(self):
        self.chart(0, "ab", 4)
        self.chart(2, "ba", 4)
        with self.assertRaisesRegex(ValueError, "expected the week"):
            build_timeline(self.directory, window_weeks=4)
        self.chart(1, "ab")
        with self.assertRaisesRegex(ValueError, "28-day interval"):
            build_timeline(self.directory, window_weeks=4)

    def test_player_groups_full_credits_by_lead_artist_for_the_color_menu(self):
        credits = [
            "ROSALÍA", "rosali\u0301a feat. Guest", "Tyler, The Creator, A & B",
            "May Jailer", "Lana Del Rey", "B & ROSALÍA", "Artist </script>",
        ]
        rows = [(str(i), 3, 10, f"{artist} - Track") for i, artist in enumerate(credits)]
        write_csv(self.chart(0, "a"), rows, SONG_HEADER)
        player = self.directory / "chart.html"
        ChartVideo.write_player(build_timeline(self.directory), player)
        page = player.read_text(encoding="utf-8")
        self.assertNotIn("__ARTIST_COLORS__", page)
        self.assertNotIn("Artist </script>", page)
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        leads = json.loads(data)["leadArtists"]
        self.assertEqual(leads[credits[0]]["key"], leads[credits[1]]["key"])
        self.assertEqual(leads[credits[2]]["name"], "Tyler, The Creator")
        self.assertEqual(leads[credits[3]], leads[credits[4]])
        self.assertEqual(leads[credits[5]], {"name": "B", "key": "b"})
        self.assertEqual(leads[credits[6]]["name"], credits[6])

    def test_site_contains_no_archive_and_needs_no_music_library(self):
        with patch.object(ChartVideo, "WORKING", self.directory), patch.object(
            ChartVideo, "load_artwork"
        ) as lookup, redirect_stdout(io.StringIO()):
            ChartVideo.main(["--site"])
        lookup.assert_not_called()
        page = (self.directory / "Visualization" / "index.html").read_text(encoding="utf-8")
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        timeline = json.loads(data)
        self.assertEqual(timeline["weeks"], [])
        self.assertEqual(timeline["leadArtists"], {})
        self.assertEqual(timeline["csvRules"]["originals"], {})
        rules = load_artist_rules()
        self.assertEqual(timeline["csvRules"]["ignore"], rules["ARTISTS_TO_IGNORE"])
        self.assertEqual(timeline["csvRules"]["aliases"], rules["ARTIST_ALIASES"])
        self.assertEqual(timeline["csvRules"]["groups"], rules["GROUP_NAMES"])
        self.assertNotIn("__ARTIST_RULES__", page)
        self.assertIn("Import Artist Rules", page)
        self.assertNotIn("artwork", timeline)
        self.assertNotIn("Original chart", page)
        self.assertNotIn("__ARTIST_PHOTOS__", page)
        self.assertIn("function createArtistPhotos()", page)
        self.assertIn("Import CSVs", page)
        self.assertIn('id="export-video" role="menuitem"', page)
        self.assertIn("async function exportVideo()", page)
        self.assertIn("function createMP4(", page)

    @patch("ChartVideo.load_artwork", return_value={"a": "shared", "c": "shared"})
    def test_site_cover_catalog_matches_replacements_without_exporting_history(self, lookup):
        self.chart(0, "ac")
        self.chart(1, "bc")
        write_csv(self.directory / "AllExports" / "removed-duplicates.csv", [("a", "b")], ["Old ID", "New ID"])
        with patch.object(ChartVideo, "WORKING", self.directory), redirect_stdout(io.StringIO()):
            ChartVideo.main(["--site", "--with-covers"])
        lookup.assert_called_once()
        directory = self.directory / "Visualization"
        catalog = json.loads((directory / "song-covers.json").read_text())
        self.assertEqual(catalog["images"], ["shared"])
        self.assertEqual(catalog["byId"], {hashlib.sha256(pid.encode()).hexdigest(): 0 for pid in "ABC"})
        page = (directory / "index.html").read_text()
        player = json.loads(page.split('application/json">')[1].split("</script>")[0])
        self.assertEqual(player["weeks"], [])
        self.assertEqual(player["csvRules"]["originals"], {})
        self.assertEqual(player["songCovers"], catalog)
        self.assertNotIn("A, B & C", page)
        self.assertNotIn("__COLOR_STORE__", page)
        self.assertNotIn("__PLAYBACK__", page)
        self.assertIn("function createPlaybackClock(", page)
        for control in ("speed-slider", "multiplier"):
            self.assertRegex(page, rf'id="{control}"[^>]+min="0\.1" max="10" step="0\.1"')
        self.assertLess(page.index('id="next"'), page.index('id="speed"'))
        self.assertLess(page.index('id="speed"'), page.index('id="week"'))
        self.assertNotIn("__SONG_COVERS__", page)
        self.assertIn("Download colors", page)
        self.assertIn("Import covers", page)

    @patch("ChartVideo.load_artwork", return_value={"a": "shared", "b": "shared"})
    def test_four_week_player_fills_only_missing_dates_and_keeps_weekly_output(self, lookup):
        archive = self.directory / "4️⃣四周榜"
        output = self.directory / "Visualization"
        recovered = output / "Recovered" / "4WeekCharts"
        archive.mkdir()
        recovered.mkdir(parents=True)
        for i, ids in enumerate(["ab", "ba", "ab", "ca"]):
            chart = self.chart(i, ids, 4)
            chart.rename((recovered if i == 1 else archive) / chart.name)
        # A stale rebuild and extra dates must not alter the original archive.
        for i in [-1, 2, 4]:
            chart = self.chart(i, "z", 4)
            chart.rename(recovered / chart.name)
        (archive / "ArtistChart_2026.03.06_2026.02.06.csv").write_text("12,Artist")
        weekly = output / "Top10_2026.03.06_2026.03.27.html"
        weekly.write_text("weekly player")
        with patch.object(ChartVideo, "WORKING", self.directory), redirect_stdout(io.StringIO()):
            ChartVideo.main(["--interactive", "--weeks", "4"])
        self.assertEqual(weekly.read_text(), "weekly player")
        page = (output / "Top10_4Week_2026.03.06_2026.03.27.html").read_text(encoding="utf-8")
        self.assertIn("Charrrrbard Hot 10</h1>", page)
        self.assertNotIn('id="brand"', page)
        self.assertNotIn("Period ending", page)
        self.assertIn('<time id="period-start">', page)
        self.assertIn('<time id="period-end">', page)
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        timeline = json.loads(data)
        weeks = timeline["weeks"]
        self.assertEqual(timeline["artwork"], ["shared"])
        self.assertEqual([s.get("cover") for w in weeks for s in w["songs"]], [0] * 6 + [None, 0])
        lookup.assert_called_once()
        self.assertEqual([t["id"] for t in lookup.call_args.args[0]], ["a", "b", "c"])
        self.assertEqual([w["songs"][0]["id"] for w in weeks], ["a", "b", "a", "c"])
        self.assertEqual([w["songs"][0]["move"] for w in weeks], ["NEW", "1", "1", "NEW"])
        self.assertEqual(weeks[0]["songs"][0]["color"], artist_color("A"))
        self.assertEqual(len(list(archive.glob("SongChart_*.csv"))), 3)

    def test_artwork_uses_replacement_ids_and_skips_trail_only_tracks(self):
        self.chart(0, "a")
        self.chart(1, "b")
        self.chart(2, "cb")
        duplicates = self.directory / "ids.csv"
        write_csv(duplicates, [("x", "b")], ["Old ID", "New ID"])
        timeline = build_timeline(self.directory, date(2026, 3, 13), duplicates=duplicates)
        with patch("ChartVideo.load_artwork", return_value={"x": "first", "c": "second"}) as lookup:
            with redirect_stdout(io.StringIO()):
                ChartVideo.add_artwork(timeline, duplicates)
        tracks = lookup.call_args.args[0]
        self.assertEqual([(t["id"], t["replacements"]) for t in tracks], [("x", ["b"]), ("c", [])])
        self.assertEqual(timeline["artwork"], ["first", "second"])
        self.assertEqual([s["cover"] for s in timeline["weeks"][-1]["songs"]], [1, 0])

    def test_unavailable_music_library_allows_export_without_images(self):
        with patch("ChartVideo.sys.platform", "darwin"), patch("ChartVideo.subprocess.run", side_effect=OSError):
            with redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(ChartVideo.load_artwork([{"id": "a"}]), {})
        self.assertIn("without album covers", errors.getvalue())

    @patch("ChartVideo.load_artwork")
    def test_interactive_export_preserves_dates_and_untrusted_titles(self, lookup):
        songs = self.directory / "1️⃣周榜" / "SongCharts"
        songs.mkdir(parents=True)
        title = '歌 </script><script>alert("hi")</script>'
        for i in range(2):
            chart = self.chart(i, ["abc"])
            write_csv(chart, [("abc", 5, 15, f"Artist - {title}")], SONG_HEADER)
            chart.rename(songs / chart.name)
        with patch.object(ChartVideo, "WORKING", self.directory), redirect_stdout(io.StringIO()):
            ChartVideo.main(["--interactive", "--no-artwork", "--start", "2026.03.13", "--end", "2026.03.13"])
        lookup.assert_not_called()
        folder = self.directory / "Visualization"
        page = (folder / "Top10_2026.03.13_2026.03.13.html").read_text(encoding="utf-8")
        self.assertNotIn(title, page)
        self.assertNotIn("__TIMELINE__", page)
        self.assertNotIn("__CSV_IMPORT__", page)
        self.assertNotIn("__MP4__", page)
        self.assertNotIn("__VIDEO_EXPORT__", page)
        self.assertIn("Export MP4", page)
        self.assertIn("async function encodeMP4(", page)
        self.assertRegex(page, r'<input [^>]*type="file"[^>]*multiple')
        self.assertIn("async function importCharts(", page)
        self.assertIn("Charrrrbard Hot 10</h1>", page)
        self.assertIn('type="range"', page)
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        timeline = json.loads(data)
        self.assertEqual(timeline["csvRules"]["header"], list(SONG_HEADER))
        self.assertIn("Tyler, The Creator", timeline["csvRules"]["groups"])
        self.assertEqual(timeline["first"], 1)
        self.assertEqual(timeline["weeks"][1]["songs"][0]["title"], title)
        self.assertFalse(list(folder.glob("*.mp4")))
