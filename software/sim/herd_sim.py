"""Virtual pen for HerdWatch: runs the unchanged node collector (../node/collector.py, its real
sensor path, not --fake) against stand-in sensor libraries on a virtual clock, then replays the
rows it wrote through the unchanged bench (../bench/ptadsp.py) and counts advisories.

The stand-ins answer the way the collector's real readers ask: an MLX90640 thermal frame of 768
pixels, a Pi camera low-resolution frame and an SHT45 reading. What they see comes from a crude
model of a pen of animals in a barn: skin temperature follows the air, the group moves less at
night and in the midday heat, and a sick group runs warmer and moves less.

    python herd_sim.py            # a few minutes; writes results/herd_sim.json

It is a model, not a barn. See README.md for what it found and what it assumes.
"""
import contextlib
import csv
import io
import json
import math
import sqlite3
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "node"))
sys.path.insert(0, str(HERE.parent / "bench"))
import collector  # noqa: E402
import ptadsp  # noqa: E402

START = datetime(2027, 6, 1, 0, 0, tzinfo=timezone.utc)   # timestamps are read as local farm time
CONFIG = json.loads((HERE.parent / "node" / "config.example.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ the pen
class Pen:
    """What the sensors see at virtual time `clock.t` (seconds since START)."""

    def __init__(self, clock, weather="mild", onset_h=None, fever_c=1.5, activity_drop=0.65, seed=1):
        self.clock, self.weather, self.onset_h = clock, weather, onset_h
        self.fever_c, self.activity_drop = fever_c, activity_drop
        self.rng = np.random.default_rng(seed)
        self.frame = self.rng.integers(40, 200, (48, 64)).astype(np.uint8)
        self.animal = self.rng.random(768) < 0.15            # pixels covered by animals
        self.minute_noise = (None, 1.0)

    def hours(self):
        return self.clock.t / 3600

    def air(self):
        h = self.hours() % 24
        if self.weather == "summer":                          # Egyptian summer barn: 26 °C at 03:00, 38 °C at 15:00
            return 32 + 6 * math.cos(2 * math.pi * (h - 15) / 24)
        return 24 + 1.5 * math.sin(2 * math.pi * (h - 9) / 24)

    def humidity(self):
        h = self.hours() % 24
        if self.weather == "summer":                          # dry afternoons: 25 % at 15:00, 65 % at 03:00
            return 45 - 20 * math.cos(2 * math.pi * (h - 15) / 24)
        return 55.0

    def sick(self):
        return self.onset_h is not None and self.hours() >= self.onset_h

    def skin(self):
        return 35.5 + 0.35 * (self.air() - 25) + (self.fever_c if self.sick() else 0.0)

    def activity(self):
        h = self.hours() % 24
        if h < 5 or h >= 21:
            a = 0.03
        elif 7 <= h < 7.75 or 16 <= h < 16.75:                # feeding
            a = 0.16
        else:
            a = 0.09
        air = self.air()
        if air > 33:                                          # resting in the shade in the heat
            a *= max(0.4, 1 - 0.12 * (air - 33))
        if self.sick():
            a *= 1 - self.activity_drop
        minute = int(self.clock.t // 60)
        if self.minute_noise[0] != minute:
            self.minute_noise = (minute, float(self.rng.lognormal(0, 0.2)))
        return min(0.9, a * self.minute_noise[1])

    def thermal_frame(self):
        px = self.air() + self.rng.normal(0, 0.25, 768)
        px[self.animal] = self.skin() + self.rng.normal(0, 0.6, int(self.animal.sum()))
        return px

    def camera_frame(self):
        change = self.rng.random(self.frame.shape) < self.activity()
        shift = self.rng.integers(30, 100, self.frame.shape).astype(np.int16)
        frame = np.where(change, (self.frame.astype(np.int16) + shift) % 256, self.frame).astype(np.uint8)
        self.frame = frame
        return frame.copy()


class Clock:
    def __init__(self, t=0.0):
        self.t = t


# ------------------------------------------------------------------ stand-in sensor libraries
def fake_modules(pen, clock, read_s, i2c_error_rate):
    """board, busio, adafruit_mlx90640, adafruit_sht4x and picamera2 as the collector imports them.
    Each read advances the virtual clock by its assumed duration."""
    rng = np.random.default_rng(99)

    class MLX90640:
        def __init__(self, i2c):
            self.refresh_rate = None

        def getFrame(self, frame):
            clock.t += read_s["thermal"]
            if i2c_error_rate and rng.random() < i2c_error_rate:
                raise RuntimeError("Too many retries")      # what the Adafruit driver raises on a bad frame
            frame[:] = pen.thermal_frame().tolist()

    class SHT4x:
        def __init__(self, i2c):
            self.mode = None

        @property
        def measurements(self):
            clock.t += read_s["climate"]
            return pen.air() + float(rng.normal(0, 0.1)), pen.humidity() + float(rng.normal(0, 0.5))

    class Picamera2:
        def create_video_configuration(self, **kw):
            return kw

        def configure(self, config):
            pass

        def start(self):
            pass

        def capture_array(self, stream):
            clock.t += read_s["camera"]
            return pen.camera_frame()

    return {
        "board": types.SimpleNamespace(SCL=1, SDA=2, I2C=lambda: "i2c"),
        "busio": types.SimpleNamespace(I2C=lambda scl, sda, frequency=None: "i2c"),
        "adafruit_mlx90640": types.SimpleNamespace(MLX90640=MLX90640,
                                                   RefreshRate=types.SimpleNamespace(REFRESH_2_HZ=2)),
        "adafruit_sht4x": types.SimpleNamespace(SHT4x=SHT4x, Mode=types.SimpleNamespace(NOHEAT_HIGHPRECISION=1)),
        "picamera2": types.SimpleNamespace(Picamera2=Picamera2),
        "gpiozero": None,                                     # no LED: StatusLed falls back to None
    }


NO_READ_TIME = {"thermal": 0.0, "camera": 0.0, "climate": 0.0}
# A full MLX90640 frame is two sub-pages; at the configured 2 Hz refresh that is about a second.
PI_READ_TIME = {"thermal": 1.0, "camera": 0.03, "climate": 0.01}


def run_node(hours=24.0, weather="mild", onset_h=None, fever_c=1.5, activity_drop=0.65,
             i2c_error_rate=0.0, read_s=NO_READ_TIME, seed=1, start_h=0.0):
    """Switch the node on at hour `start_h` of day 1 and run collector.run for `hours` (counted in
    logged minutes, as run() counts). Returns the rows it wrote, each with the true hour (since
    midnight of day 1) at which it was written, and the true hour at which the run ended."""
    clock = Clock(start_h * 3600)
    pen = Pen(clock, weather, onset_h, fever_c, activity_drop, seed)

    class VirtualDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return START + timedelta(seconds=clock.t)

    written = []
    original_append = collector.append_row

    def append_and_note(out_dir, row):                       # a recording hook; the row is written unchanged
        written.append((row["timestamp"], clock.t))
        return original_append(out_dir, row)

    saved = {name: sys.modules.get(name, "absent") for name in fake_modules(pen, clock, read_s, 0)}
    sys.modules.update(fake_modules(pen, clock, read_s, i2c_error_rate))
    patches = dict(time=types.SimpleNamespace(sleep=lambda s: setattr(clock, "t", clock.t + s)),
                   datetime=VirtualDatetime, append_row=append_and_note)
    originals = {k: getattr(collector, k) for k in patches}
    try:
        for k, v in patches.items():
            setattr(collector, k, v)
        with tempfile.TemporaryDirectory() as folder:
            cfg = dict(CONFIG, out_dir=folder)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                collector.run(cfg, minutes=int(hours * 60))
            rows = []
            for path in sorted(Path(folder).glob("observations-*.csv")):
                with path.open(encoding="utf-8", newline="") as f:
                    rows.extend(csv.DictReader(f))
    finally:
        for k, v in originals.items():
            setattr(collector, k, v)
        for name, module in saved.items():
            if module == "absent":
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
    true_time = dict(written)
    for row in rows:
        row["_true_h"] = true_time[row["timestamp"]] / 3600
    return rows, clock.t / 3600 - start_h


def replay(rows):
    """The unchanged bench replay; returns its advisories with the true hour of each."""
    db = ptadsp.connect(":memory:")
    try:
        clean = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
        run = ptadsp.replay(db, "sim", clean)
        events = ptadsp.packet(db, run)["events"]
    finally:
        db.close()
    hour = {r["timestamp"]: r["_true_h"] for r in rows}
    return [dict(time=e["timestamp"], true_h=round(hour[e["timestamp"]], 2), severity=e["severity"],
                 air_c=e["environment"]["temperature_c"], rh=e["environment"]["relative_humidity_pct"])
            for e in events if e["event_type"] == "anomaly.advisory"]


def flag_share(rows, after_h=0.0):
    sel = [r for r in rows if r["_true_h"] >= after_h]
    n = max(1, len(sel))
    return {"thermal": sum(r["thermal_flag"] == "1" for r in sel) / n,
            "behavior": sum(r["behavior_flag"] == "1" for r in sel) / n,
            "sensor_ok": sum(r["sensor_ok"] == "1" for r in sel) / n}


def first_advisory_after(advisories, hour):
    later = [a for a in advisories if a["true_h"] >= hour]
    return later[0] if later else None


# ------------------------------------------------------------------ studies
def minutes_to_advisory(rows, onset_h):
    first = first_advisory_after(replay(rows), onset_h)
    return None if first is None else round(60 * (first["true_h"] - onset_h))


def weather_study(seeds=3):
    """Healthy pen, node switched on at midnight or at noon of day 1; advisories on day 3
    (the node learns each hour of the day before it flags it)."""
    out = {}
    for weather in ("mild", "summer"):
        for start in (0, 12):
            days = []
            for seed in range(seeds):
                rows, _ = run_node(72 - start, weather, seed=seed, start_h=start)
                adv = [a for a in replay(rows) if a["true_h"] >= 48]
                days.append({"advisories_day3": len(adv), "high": sum(a["severity"] == "HIGH" for a in adv),
                             "times": [a["time"][11:16] for a in adv], "flags_day3": flag_share(rows, 48)})
            out[f"{weather}, switched on at {start:02d}:00"] = days
    return out


def switch_on_study(seeds=3, onset_h=54.0):
    """The same illness (06:00 on day 3, mild weather) with the node switched on at midnight
    or at noon on day 1."""
    out = {}
    for start in (0, 12):
        out[f"switched on at {start:02d}:00"] = [
            minutes_to_advisory(run_node(onset_h + 6 - start, "mild", onset_h=onset_h, seed=seed, start_h=start)[0], onset_h)
            for seed in range(seeds)]
    return out


def illness_study(seeds=3, onset_h=54.0):
    """Node switched on at noon on day 1, mild weather, the group falls ill at 06:00 on day 3."""
    out = {}
    for fever, drop in ((1.5, 0.65), (1.0, 0.5), (0.5, 0.3)):
        out[f"+{fever} °C, activity -{int(drop * 100)}%"] = [
            minutes_to_advisory(run_node(onset_h + 6 - 12, "mild", onset_h=onset_h, fever_c=fever,
                                         activity_drop=drop, seed=seed, start_h=12)[0], onset_h)
            for seed in range(seeds)]
    return out


def i2c_study(seeds=3, onset_h=54.0):
    """The +1.5 °C illness, with a share of thermal frames failing on the I2C bus."""
    out = {}
    for p in (0.0, 0.001, 0.005, 0.02):
        found, ok = [], []
        for seed in range(seeds):
            rows, _ = run_node(onset_h + 6 - 12, "mild", onset_h=onset_h, i2c_error_rate=p, seed=seed, start_h=12)
            found.append(minutes_to_advisory(rows, onset_h))
            ok.append(flag_share(rows)["sensor_ok"])
        out[f"{p:.1%} of frames"] = {"minutes_to_advisory": found, "sensor_ok_share": round(sum(ok) / len(ok), 3)}
    return out


def timing_study(hours=6.0):
    """How many logged minutes a Pi writes per real hour when each read takes time."""
    out = {}
    for name, read in (("instant reads", NO_READ_TIME), ("MLX90640 frame 0.1 s", dict(PI_READ_TIME, thermal=0.1)),
                       ("MLX90640 frame 0.5 s", dict(PI_READ_TIME, thermal=0.5)), ("MLX90640 frame 1.0 s", PI_READ_TIME)):
        rows, real_h = run_node(hours, "mild", read_s=read)
        out[name] = {"logged_minutes": len(rows), "real_minutes": round(60 * real_h, 1),
                     "logged_minutes_per_real_hour": round(len(rows) / real_h, 1),
                     "lag_after_one_day_h": round(24 * (1 - len(rows) / (60 * real_h)), 1),
                     "real_minutes_for_45_logged": round(45 * 60 * real_h / len(rows), 1)}
    return out


def main():
    report = {"note": "Synthetic pen; not a barn. Unchanged collector.py and ptadsp.py (hourly baselines, THI heat label)."}
    print("Healthy pen: advisories on day 3 (count, HIGH, times):")
    report["weather"] = weather_study()
    for weather, days in report["weather"].items():
        print(f"  {weather:28s}", [(d["advisories_day3"], d["high"], d["times"]) for d in days])
    print("Illness at 06:00 on day 3, +1.5 °C, by switch-on time; minutes to first advisory:")
    report["switch_on"] = switch_on_study()
    for k, v in report["switch_on"].items():
        print(f"  {k:22s} {v}")
    print("Illness at 06:00 on day 3 (mild weather, on since noon of day 1), minutes to first advisory:")
    report["illness"] = illness_study()
    for k, v in report["illness"].items():
        print(f"  {k:28s} {v}")
    print("I2C errors on the thermal camera, +1.5 °C illness:")
    report["i2c"] = i2c_study()
    for k, v in report["i2c"].items():
        print(f"  {k:12s} {v}")
    print("Read time on a Pi:")
    report["timing"] = timing_study()
    for k, v in report["timing"].items():
        print(f"  {k:22s} {v}")
    out = HERE / "results" / "herd_sim.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("wrote", out)
    return report


if __name__ == "__main__":
    main()
