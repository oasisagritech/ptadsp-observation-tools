"""Hardware-free tests for the PTADSP node collector.
Run: python3 test_collector.py   (needs numpy)"""
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "bench"))

import collector  # noqa: E402
import ptadsp  # noqa: E402

T0 = datetime(2026, 3, 1, 6, 0, tzinfo=timezone.utc)


class Rules(unittest.TestCase):
    def test_hot_metric_uses_hottest_pixels(self):
        frame = [20.0] * 95 + [40.0] * 5
        self.assertAlmostEqual(collector.hot_metric(frame, 0.05), 40.0)

    def test_hot_metric_rejects_empty(self):
        with self.assertRaises(ValueError):
            collector.hot_metric([])

    def test_motion_fraction(self):
        a = [[0, 0], [0, 0]]
        b = [[100, 0], [0, 10]]
        self.assertAlmostEqual(collector.motion_fraction(a, b), 0.25)

    def test_thermal_rule_waits_for_baseline(self):
        rule = collector.ThermalRule(1.0, collector.RollingBaseline(minimum=3))
        self.assertEqual(rule.flag(99), 0)
        for v in (30, 30.2, 29.8):
            rule.baseline.add(v)
        self.assertEqual(rule.flag(30.5), 0)
        self.assertEqual(rule.flag(31.1), 1)

    def test_behavior_rule_detects_drop(self):
        rule = collector.BehaviorRule(3.0, 0.002, collector.RollingBaseline(minimum=3))
        for v in (0.10, 0.11, 0.105):
            rule.baseline.add(v)
        self.assertEqual(rule.flag(0.104), 0)
        self.assertEqual(rule.flag(0.02), 1)


class Aggregation(unittest.TestCase):
    def make(self, expires=date(2030, 1, 1)):
        return collector.MinuteAggregator("EG-FARM-T001", "EG-GROUP-G001", expires)

    def test_row_matches_bench_contract(self):
        agg = self.make()
        agg.add_thermal([25.0] * 768)
        agg.add_motion(0.1)
        agg.add_env(26.0, 50.0)
        row = agg.finalize(T0)
        self.assertEqual(list(row), collector.FIELDS)
        ptadsp.parse({k: str(v) for k, v in row.items()})  # raises if the bench would reject it

    def test_missing_channel_marks_sensor_fault(self):
        agg = self.make()
        agg.add_thermal([25.0] * 768)
        agg.add_env(26.0, 50.0)
        self.assertEqual(agg.finalize(T0)["sensor_ok"], 0)

    def test_a_few_failed_samples_are_tolerated(self):
        agg = self.make()
        agg.add_thermal([25.0] * 768); agg.add_motion(0.1); agg.add_env(26, 50)
        for _ in range(agg.max_errors):
            agg.add_error()
        self.assertEqual(agg.finalize(T0)["sensor_ok"], 1)

    def test_too_many_failed_samples_mark_sensor_fault(self):
        agg = self.make()
        agg.add_thermal([25.0] * 768); agg.add_motion(0.1); agg.add_env(26, 50)
        for _ in range(agg.max_errors + 1):
            agg.add_error()
        self.assertEqual(agg.finalize(T0)["sensor_ok"], 0)

    def test_expired_calibration(self):
        agg = self.make(expires=date(2026, 2, 1))
        agg.add_thermal([25.0] * 768); agg.add_motion(0.1); agg.add_env(26, 50)
        self.assertEqual(agg.finalize(T0)["calibration_ok"], 0)

    def test_flagged_minutes_stay_out_of_a_ready_baseline(self):
        agg = self.make()
        agg.thermal = collector.ThermalRule(1.0, collector.RollingBaseline(minimum=2))
        for v in (30, 30):
            agg.thermal.baseline.add(v)
        agg.add_thermal([35.0] * 768); agg.add_motion(0.1); agg.add_env(26, 50)
        row = agg.finalize(T0)
        self.assertEqual(row["thermal_flag"], 1)
        self.assertEqual(len(agg.thermal.baseline.values), 2)

    def test_an_hour_learns_every_minute_until_it_is_ready(self):
        agg = self.make()
        agg.thermal = collector.ThermalRule(1.0, collector.RollingBaseline(minimum=3))
        for heat in (30.0, 35.0, 30.0):
            agg.add_thermal([heat] * 768); agg.add_motion(0.1); agg.add_env(26, 50)
            agg.finalize(T0)
        self.assertEqual(len(agg.thermal.baseline.values), 3)

    def test_each_hour_has_its_own_baseline(self):
        agg = self.make()
        agg.thermal = collector.ThermalRule(1.0, collector.HourlyBaseline(days=7, minimum=2))
        for hour, heat in ((3, 30.0), (15, 34.0)):          # cool night, warm afternoon
            for _ in range(2):
                agg.add_thermal([heat] * 768); agg.add_motion(0.1); agg.add_env(26, 50)
                agg.finalize(T0.replace(hour=hour))
        agg.add_thermal([34.0] * 768); agg.add_motion(0.1); agg.add_env(26, 50)
        self.assertEqual(agg.finalize(T0.replace(hour=15))["thermal_flag"], 0)   # normal for 15:00
        agg.add_thermal([34.0] * 768); agg.add_motion(0.1); agg.add_env(26, 50)
        self.assertEqual(agg.finalize(T0.replace(hour=3))["thermal_flag"], 1)    # not for 03:00

    def test_an_hour_is_not_flagged_before_it_has_history(self):
        agg = self.make()
        agg.add_thermal([99.0] * 768); agg.add_motion(0.9); agg.add_env(26, 50)
        row = agg.finalize(T0)
        self.assertEqual((row["thermal_flag"], row["behavior_flag"]), (0, 0))


class EndToEnd(unittest.TestCase):
    def test_simulated_pen_produces_one_high_advisory(self):
        """Simulated group warms and slows from minute 60; bench must raise one HIGH advisory."""
        with tempfile.TemporaryDirectory() as tmp:
            cfg = dict(device_id="EG-FARM-T001", group_id="EG-GROUP-G001", calibration_expires="2099-01-01",
                       out_dir=tmp, samples_per_minute=8)
            collector.run(cfg, fake=True, minutes=120)
            files = list(Path(tmp).glob("observations-*.csv"))
            self.assertTrue(files)
            import csv
            rows = []
            for f in sorted(files):
                with f.open(encoding="utf-8") as fh:
                    rows += list(csv.DictReader(fh))
            self.assertEqual(len(rows), 120)
            db = ptadsp.connect(":memory:")
            run = ptadsp.replay(db, "fake pen", rows)
            events = ptadsp.packet(db, run)["events"]
            advisories = [e for e in events if e["event_type"] == "anomaly.advisory"]
            self.assertEqual(len(advisories), 1)
            self.assertEqual(advisories[0]["severity"], "HIGH")


class Clock(unittest.TestCase):
    def test_waits_until_the_clock_is_set(self):
        answers = iter(["clock before 2026", "clock before 2026", None])
        naps = []
        self.assertEqual(collector.wait_for_clock(lambda: next(answers), naps.append), 2)
        self.assertEqual(naps, [60, 60])


if __name__ == "__main__":
    unittest.main(verbosity=2)
