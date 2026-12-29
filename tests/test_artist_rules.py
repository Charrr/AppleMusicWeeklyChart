import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from weekly_chart.artist_rules import load_artist_rules
from weekly_chart.charts import SONG_HEADER, credited_artists, first_artist_key, write_csv
from weekly_chart.history import read_top_ten


class ArtistRulesTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "artist-rules.json"
        self.data = {"ARTISTS_TO_IGNORE": [""], "ARTIST_ALIASES": {}, "GROUP_NAMES": []}

    def test_normalizes_unicode_and_allows_empty_lists(self):
        self.data["ARTIST_ALIASES"] = {"  Old   Name ": " Bjo\u0308rk "}
        self.path.write_text(json.dumps(self.data), encoding="utf-8-sig")
        rules = load_artist_rules(self.path)
        self.assertEqual(rules["ARTIST_ALIASES"], {"Old Name": "Björk"})
        self.assertEqual(rules["GROUP_NAMES"], [])
        self.assertEqual(rules["ARTISTS_TO_IGNORE"], [""])

    def test_validation_reports_the_file_and_invalid_field(self):
        with self.assertRaisesRegex(ValueError, "artist-rules.json"):
            load_artist_rules(self.path)
        for invalid, message in [
            ("{", "artist-rules.json"), ("{}", "exactly"),
            ({"unknown": []}, "exactly"), ({"ARTISTS_TO_IGNORE": [2]}, "ARTISTS_TO_IGNORE"),
            ({"GROUP_NAMES": ["  "]}, "GROUP_NAMES"), ({"GROUP_NAMES": ["A", " a "]}, "duplicate"),
            ({"ARTIST_ALIASES": []}, "ARTIST_ALIASES"), ({"ARTIST_ALIASES": {"A": " "}}, "nonempty"),
            ({"ARTIST_ALIASES": {"X": "A", " x": "B"}}, "duplicate"),
        ]:
            with self.subTest(invalid=invalid):
                text = invalid if isinstance(invalid, str) else json.dumps({**self.data, **invalid})
                self.path.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    load_artist_rules(self.path)

    def test_generation_and_archived_charts_apply_shared_rules(self):
        self.assertEqual(first_artist_key("May Jailer & Guest"), "lana del rey")
        self.assertEqual(credited_artists("may jailer & Years & Years"),
                         ["may jailer & Years & Years", "Lana Del Rey", "Years & Years"])
        self.assertEqual(credited_artists("<UNKNOWN_ARTIST>"), [])
        path = self.path.with_suffix(".csv")
        rows = [("0", 3, 80, "<unknown_artist> - Skip")]
        rows.extend((str(i), 3, 20, "Artist & Guest - Keep") for i in range(1, 11))
        write_csv(path, rows, SONG_HEADER)
        songs = read_top_ten(path, {})
        self.assertEqual([s["id"] for s in songs], [str(i) for i in range(1, 11)])
        self.assertEqual(songs[0]["artist"], "Artist & Guest")
