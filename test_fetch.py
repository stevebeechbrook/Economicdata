"""Offline checks for the parsers. Run with: python -m unittest discover tests"""
import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_data as f


class Parsers(unittest.TestCase):
    def test_periods(self):
        for given, want in {"2024 JAN": "2024-01-01", "2024 Q3": "2024-07-01", "2024-Q4": "2024-10-01",
                            "2024-11": "2024-11-01", "2024-02-29": "2024-02-29"}.items():
            self.assertEqual(f.period_to_date(given), want)

    def test_ons(self):
        text = json.dumps({"months": [{"date": "2024 JAN", "value": "4.0"}, {"date": "2024 FEB", "value": ""}]})
        self.assertEqual(f.parse_ons(text, "months"), [["2024-01-01", 4.0]])

    def test_boe(self):
        self.assertEqual(f.parse_boe("DATE,IUDBEDR\r\n02 Jan 2020,0.75\r\n"), [["2020-01-02", 0.75]])
        with self.assertRaises(ValueError):
            f.parse_boe("<!DOCTYPE html><html>")

    def test_ecb(self):
        text = "KEY,TIME_PERIOD,OBS_VALUE\nA,2024-01-02,0.86\nA,2024-01-03,NaN\nA,2024-01-04,\n"
        self.assertEqual(f.parse_ecb(text), [["2024-01-02", 0.86]])

    def test_eurostat(self):
        d = {"id": ["geo", "time"], "size": [1, 3], "value": {"0": 2.8, "2": 2.4},
             "dimension": {"time": {"category": {"index": {"2024-01": 0, "2024-02": 1, "2024-03": 2}}}}}
        self.assertEqual(f.parse_eurostat(json.dumps(d)), [["2024-01-01", 2.8], ["2024-03-01", 2.4]])
        d["size"] = [2, 3]
        with self.assertRaises(ValueError):
            f.parse_eurostat(json.dumps(d))

    def test_annual_change(self):
        self.assertEqual(f.annual_change([["2023-01-01", 100], ["2024-01-01", 103]]), [["2024-01-01", 3.0]])

    def test_thinning(self):
        p = [["2024-01-01", 5], ["2024-01-02", 5], ["2024-01-08", 4], ["2024-01-09", 4]]
        self.assertEqual(f.changes(p), [p[0], p[2], p[3]])
        self.assertEqual(f.weekly(p), [p[1], p[3]])

    def test_falls_through_stale_and_broken_options(self):
        today = date(2026, 1, 1)
        fresh = [[(today - timedelta(days=i)).isoformat(), 1.0] for i in range(30)]
        stale = [[(today - timedelta(days=900 + i)).isoformat(), 1.0] for i in range(30)]
        def broken(): raise OSError("down")
        ind = {"max_age": 30, "limits": (0, 5)}
        points, problem = f.load_series({"fetch": [broken, lambda: stale, lambda: fresh]}, ind, today)
        self.assertEqual((points[-1][0], problem), ("2026-01-01", None))
        self.assertIn("older", f.load_series({"fetch": [lambda: stale]}, ind, today)[1])
        self.assertIsNone(f.load_series({"fetch": [broken]}, ind, today)[0])


if __name__ == "__main__":
    unittest.main()
