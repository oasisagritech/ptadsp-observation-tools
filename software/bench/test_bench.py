import csv
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import ptadsp as p


class BenchTests(unittest.TestCase):
    def setUp(self):
        self.db = p.connect(":memory:")
        self.addCleanup(self.db.close)

    def simulate(self, rows):
        return p.packet(self.db, p.replay(self.db, "test", rows))

    def alerts(self, rows):
        return [e for e in self.simulate(rows)["events"] if e["event_type"] == "anomaly.advisory"]

    def test_scenarios(self):
        for name, expected in zip(p.SCENARIOS, [[], ["HIGH"], ["HIGH"], [], [], [], ["HIGH"]]):
            with self.subTest(name=name):
                self.assertEqual([e["severity"] for e in self.alerts(p.fixture(name))], expected)

    def test_boundary_and_hash(self):
        rows = list(p.fixture("Persistent dual signal"))
        self.assertEqual(self.alerts(rows[:45]), [])
        a, = self.alerts(rows[:46])
        self.assertEqual(a["timestamp"], "2026-01-01T00:45:00Z")
        self.assertEqual(a["persistence_minutes"],45)
        self.assertEqual(len(a["artifact_hash"]),64)

    def test_barn_heat_follows_the_temperature_humidity_index_and_never_lowers_an_advisory(self):
        # THI 72 (mild), 75 and 78 (warm) are not danger; THI 83 dry heat and 87 humid heat are
        for t,h,danger in ((25,55,False),(30,30,False),(32,32,False),(38,25,True),(33,75,True)):
            rows = [dict(r,temperature_c=t,relative_humidity_pct=h) for r in p.fixture("Persistent dual signal")]
            events = self.simulate(rows)["events"]
            a, = [e for e in events if e["event_type"] == "anomaly.advisory"]
            self.assertEqual((a["severity"], a["barn_heat_danger"]), ("HIGH", danger))
            heat = [e for e in events if e["event_type"] == "environment.heat_risk"]
            self.assertEqual([e["severity"] for e in heat], ["HIGH"] if danger else [])

    def test_heat_alert_fires_once_per_hot_spell_even_with_a_healthy_group(self):
        rows = list(p.fixture("Normal"))
        for r in rows[10:20] + rows[40:50]:
            r.update(temperature_c=38, relative_humidity_pct=25)
        events = self.simulate(rows)["events"]
        heat = [e["timestamp"] for e in events if e["event_type"] == "environment.heat_risk"]
        self.assertEqual(heat, ["2026-01-01T00:10:00Z", "2026-01-01T00:40:00Z"])
        self.assertEqual(self.alerts(rows), [])

    def test_one_missing_minute_is_bridged_but_not_counted(self):
        rows = [r for i, r in enumerate(p.fixture("Persistent dual signal")) if i != 44]
        a, = self.alerts(rows)
        self.assertEqual((a["timestamp"], a["persistence_minutes"], a["bridged_minutes"]), ("2026-01-01T00:46:00Z", 45, 1))
        notices = [e["reason"] for e in self.simulate(rows)["events"] if e["event_type"] == "maintenance.notice"]
        self.assertEqual(notices, ["observation gap (one minute bridged)"])

    def test_two_missing_minutes_or_a_second_gap_restart_the_clock(self):
        rows = list(p.fixture("Persistent dual signal"))
        self.assertEqual(self.alerts([r for i, r in enumerate(rows) if i not in (20, 21)]), [])
        self.assertEqual(self.alerts([r for i, r in enumerate(rows) if i not in (10, 30)]), [])

    def test_group_isolation(self):
        rows = list(p.fixture("Persistent dual signal"))
        for r in rows[::2]:
            r["group_id"] = "EG-GROUP-G002"
        self.assertEqual(self.alerts(rows),[])

    def test_invalid_input_is_atomic(self):
        rows = list(p.fixture("Normal"))
        for bad in (dict(rows[-1],temperature_c="nan"),dict(rows[-1],animal_id="x"),rows[0],
                    dict(rows[-1],timestamp="2026-01-01"),dict(rows[-1],relative_humidity_pct=110)):
            with self.assertRaises(ValueError):
                self.simulate(rows+[bad])
        self.assertEqual(self.db.execute("SELECT count(*) FROM runs").fetchone()[0],0)

    def test_persistence_and_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.db"
            db = p.connect(path)
            try:
                run = p.replay(db,"first",p.fixture("Persistent dual signal"))
                seq = next(i for i,e in enumerate(p.packet(db,run)["events"]) if e["event_type"]=="anomaly.advisory")
                p.review(db,run,seq,"Prioritized for follow-up")
                with self.assertRaises(sqlite3.IntegrityError):
                    p.review(db,run,seq,"Reviewed")
                with self.assertRaises(ValueError):
                    p.review(db,run,0,"Reviewed")
            finally:
                db.close()
            db = p.connect(path)
            try:
                self.assertEqual(run,p.replay(db,"again",p.fixture("Persistent dual signal")))
                packet = p.packet(db,run)
                self.assertEqual(len(packet["reviews"]),1)
                self.assertEqual(packet["reviews"][0]["event_id"],packet["events"][seq]["event_id"])
            finally:
                db.close()

    def test_gui_replay_import_review_export(self):
        import tkinter as tk
        from tkinter import ttk
        source = Path(__file__).with_name("sample.csv")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"export.json"
            def exercise(root):
                try:
                    def walk(w):
                        yield w
                        for child in w.winfo_children():
                            yield from walk(child)
                    widgets = list(walk(root))
                    buttons = {w.cget("text"):w for w in widgets if isinstance(w,ttk.Button)}
                    buttons["Run scenario"].invoke()
                    buttons["Import CSV"].invoke()
                    tree = next(w for w in widgets if isinstance(w,ttk.Treeview))
                    row, = tree.get_children()
                    tree.selection_set(row)
                    buttons["Mark reviewed"].invoke()
                    buttons["Export evidence JSON"].invoke()
                    packet = json.loads(out.read_text())
                    self.assertEqual(packet["reviews"][0]["disposition"],"Reviewed")
                    self.assertEqual(self.db.execute("SELECT count(*) FROM runs").fetchone()[0],1)
                finally:
                    root.destroy()
            with patch.object(tk.Tk,"mainloop",exercise), patch("tkinter.filedialog.askopenfilename",return_value=str(source)), patch("tkinter.filedialog.asksaveasfilename",return_value=str(out)):
                p.gui(self.db)


if __name__ == "__main__":
    unittest.main(verbosity=2)
