"""Unit tests for steam_sdk.tools (pure stdlib, offline)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from steam_sdk.tools import (
    analyze_library,
    analyze_price_history,
    build_prompt,
    collect_appids,
    collect_html_files,
    first_discount_days,
    format_price,
    parse_date,
    parse_steamdb_html,
    read_appids_from_csv,
    write_csv,
)


class PriceToolsTests(unittest.TestCase):
    def test_format_price(self) -> None:
        self.assertEqual(format_price({"amount": 7, "currency": "cny"}), "¥7.00")
        self.assertEqual(format_price({"amount": 9.99, "currency": "USD"}), "$9.99")
        self.assertEqual(format_price({"amount": 3, "currency": "IDR"}), "3.00 IDR")
        self.assertEqual(format_price(None), "N/A")
        self.assertEqual(format_price({}), "N/A")

    def test_parse_date_and_first_discount_days(self) -> None:
        self.assertEqual(str(parse_date("2009-11-16T00:00:00Z")), "2009-11-16")
        self.assertIsNone(parse_date("not-a-date"))
        self.assertIsNone(parse_date(None))

        history = [
            {"timestamp": "2009-12-20T12:00:00Z", "deal": {"cut": 25}},
            {"timestamp": "2010-01-10T12:00:00Z", "deal": {"cut": 50}},
            {"timestamp": "2010-06-01T12:00:00Z", "deal": {"cut": 25}},
        ]
        cuts = first_discount_days(history, "2009-11-16")
        self.assertEqual(cuts[25], (parse_date("2009-12-20") - parse_date("2009-11-16")).days)
        self.assertEqual(cuts[50], (parse_date("2010-01-10") - parse_date("2009-11-16")).days)
        self.assertEqual(first_discount_days(history, None), {})

    def test_analyze_price_history(self) -> None:
        history = [
            {"timestamp": "2026-01-01", "deal": {"cut": 0, "price": {"amount": 100}}},
            {"timestamp": "2026-06-01", "deal": {"cut": 50, "price": {"amount": 50}}},
        ]
        summary = analyze_price_history(history)
        self.assertEqual(summary["min_price"], 50.0)
        self.assertEqual(summary["max_cut"], 50)
        self.assertEqual(summary["best_timestamp"], "2026-06-01")

    def test_collect_appids_and_csv(self) -> None:
        ids = collect_appids(["550, app/730，413150", "550"])
        self.assertEqual(ids, ["550", "730", "413150"])
        with self.assertRaises(ValueError):
            collect_appids(["abc"])
        with self.assertRaises(ValueError):
            collect_appids(["0"])

        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "ids.csv"
            csv_path.write_text("steam_id,title\n550,L4D2\n730,CS2\n", encoding="utf-8")
            self.assertEqual(read_appids_from_csv(csv_path), ["550", "730"])
            self.assertEqual(collect_appids([], [str(csv_path)]), ["550", "730"])


class SteamDbHtmlTests(unittest.TestCase):
    SAMPLE = """
    <html><body><table>
      <tr data-appid="10"><td><a class="b" href="/app/10/">Counter-Strike</a></td><td data-sort="963158400">Nov 2000</td></tr>
      <tr data-appid="550"><td><a class="b" href="/app/550/">Left 4 Dead 2</a></td><td data-sort="1258416000">Nov 16, 2009</td></tr>
      <tr data-appid="550"><td><a class="b" href="/app/550/">Left 4 Dead 2 Duplicate</a></td></tr>
      <tr data-appid="730"><td><a class="b" href="/app/730/">Counter-Strike 2</a></td><td data-sort="1371523200">Aug 21, 2013</td></tr>
    </table></body></html>
    """

    def test_parse_steamdb_html_dedup_and_order(self) -> None:
        rows = parse_steamdb_html(self.SAMPLE)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["steam_id"], "730")
        self.assertEqual(rows[0]["release_date"], "2013-08")
        self.assertEqual(rows[1]["name"], "Left 4 Dead 2")
        self.assertEqual(rows[2]["steam_id"], "10")

    def test_files_and_csv_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "page.html"
            p.write_text(self.SAMPLE, encoding="utf-8")
            files = collect_html_files([tmp])
            self.assertEqual(len(files), 1)
            rows = parse_steamdb_html(p.read_text(encoding="utf-8"))
            out = Path(tmp) / "out" / "games.csv"
            write_csv(rows, out)
            self.assertTrue(out.exists())


class LibraryAnalyzerTests(unittest.TestCase):
    def test_analyze_library_and_prompt(self) -> None:
        games = [
            {"appid": 1, "name": "Deep Game", "playtime_forever": 6000, "playtime_2weeks": 120},
            {"appid": 2, "name": "Unplayed", "playtime_forever": 0, "playtime_2weeks": 0},
            {"appid": 3, "name": "Dust", "playtime_forever": 60, "playtime_2weeks": 0},
            {"appid": 4, "name": "Camel", "playtimeForever": 720, "playtime2Weeks": 60},
        ]
        report = analyze_library(games, dust_threshold_hours=10, over_hours_threshold=100)
        self.assertEqual(report.total_games, 4)
        self.assertEqual(report.never_played_count, 1)
        self.assertEqual(report.over_threshold_count, 1)
        self.assertEqual(report.dust_collectors_count, 1)
        self.assertEqual(report.top_games[0]["name"], "Deep Game")
        self.assertEqual(report.top_games[0]["hours"], 100.0)
        self.assertEqual(report.playtime_distribution["0小时"], 1)
        self.assertEqual(report.recent_games[0]["name"], "Deep Game")

        prompt = build_prompt(report)
        self.assertIn("【库存概况】", prompt)
        self.assertIn("Deep Game", prompt)
        self.assertEqual(report.to_dict()["total_games"], 4)


if __name__ == "__main__":
    unittest.main()
