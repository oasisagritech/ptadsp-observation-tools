"""Checks on the virtual pen (herd_sim.py): the unchanged collector.py run on a virtual clock with
stand-in sensors, replayed through the unchanged bench. Run: python test_herd_sim.py (needs numpy).
About five minutes."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import herd_sim  # noqa: E402


class VirtualPen(unittest.TestCase):
    def test_collector_writes_one_bench_row_per_minute(self):
        rows, real_h = herd_sim.run_node(2, "mild")
        self.assertEqual(len(rows), 120)
        self.assertEqual(real_h, 2.0)
        self.assertTrue(all(r["sensor_ok"] == "1" and r["calibration_ok"] == "1" for r in rows))
        self.assertEqual(herd_sim.replay(rows), [])          # the bench accepts every row

    def test_mild_weather_healthy_pen_raises_no_advisory(self):
        rows, _ = herd_sim.run_node(28, "mild", start_h=12)
        self.assertEqual(herd_sim.replay(rows), [])

    def test_hot_dry_summer_days_raise_no_high_advisory_once_the_node_knows_the_pen(self):
        rows, _ = herd_sim.run_node(60, "summer", start_h=0)
        day3 = [a for a in herd_sim.replay(rows) if a["true_h"] >= 48]
        self.assertFalse([a for a in day3 if a["severity"] == "HIGH"])

    def test_a_sick_group_is_found_when_the_node_was_switched_on_by_day(self):
        rows, _ = herd_sim.run_node(48, "mild", onset_h=54, start_h=12)
        self.assertLess(herd_sim.minutes_to_advisory(rows, 54), 90)

    def test_the_same_sick_group_is_found_when_the_node_was_switched_on_at_night(self):
        rows, _ = herd_sim.run_node(60, "mild", onset_h=54, start_h=0)
        self.assertLess(herd_sim.minutes_to_advisory(rows, 54), 90)

    def test_two_percent_bad_thermal_frames_no_longer_hide_the_sick_group(self):
        rows, _ = herd_sim.run_node(48, "mild", onset_h=54, i2c_error_rate=0.02, start_h=12)
        self.assertLess(herd_sim.minutes_to_advisory(rows, 54), 90)

    def test_slow_reads_no_longer_stretch_the_logged_minute(self):
        rows, real_h = herd_sim.run_node(1, "mild", read_s=herd_sim.PI_READ_TIME)
        self.assertEqual(len(rows), 60)
        self.assertAlmostEqual(real_h, 1.0, places=2)          # 60 logged minutes in 60 real minutes


if __name__ == "__main__":
    unittest.main(verbosity=2)
