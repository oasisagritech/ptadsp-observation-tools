# HerdWatch: virtual pen

Runs the node software before any camera is bought. `herd_sim.py` runs the unchanged collector
(`../node/collector.py`) on its real sensor path, not `--fake`. Stand-in sensor libraries answer it
the way the real ones would: an MLX90640 thermal frame, a Pi camera frame and an SHT45 reading.
A virtual clock replaces waiting. The rows it writes are then replayed through the unchanged bench
(`../bench/ptadsp.py`), which raises the advisories.

What the sensors "see" is a crude model of a pen: skin temperature follows the barn air, the group
moves less at night and in the midday heat, and a sick group runs warmer and moves less.

    python test_herd_sim.py      # about three minutes (needs numpy)
    python herd_sim.py           # about fifteen minutes; writes results/herd_sim.json

## What it found (2026-12-08), and what changed

The first run found five problems. All five are fixed in the kit; "before" is the first run,
"now" is the same study on the fixed collector and bench (three runs each).

| Problem | Before | Now |
| --- | --- | --- |
| 1. Switch-on time decided what was "normal" (illness +1.5 °C, 65% less movement) | found in 46–55 min if switched on at noon, **never** if switched on at midnight | found in 46 min either way |
| 2. Healthy pen, hot dry Egyptian summer | 2–4 **HIGH** advisories a day if switched on at night | none |
| 3. Smaller illnesses (+1.0 °C / −50%, +0.5 °C / −30%) | never found | still never found (see below) |
| 4. Thermal frames failing on the I2C bus, 1 in 200 / 1 in 50 | **never** found; 87% / 55% of minutes valid | found in 46–96 min; 100% of minutes valid |
| 5. Thermal frame read takes 1 s | 40 logged minutes per real hour, 8 h behind after a day | 60 per hour, on time |

What changed:

1. **A baseline for each hour of the day.** The collector compared each minute with one rolling
   baseline and learned only minutes it did not flag, so whatever the pen looked like in the
   first quarter hour after switch-on became "normal" for good. Switched on at night, normal
   daytime movement was flagged all day, and a sick group that barely moved looked like night.
   Now each hour of the day has its own baseline, learns every minute until it has 45 of them,
   then only unflagged ones. A new node therefore learns for about a day before it flags. (Learning
   every minute for good was tried first: the sick group's own minutes then taught the baseline
   within half an hour, and the flag switched off before 45 minutes.) Restart the node when a new
   group comes into the pen.
2. **Barn heat by the temperature-humidity index.** The bench marked an advisory as heat-related
   only above 30 °C **and** 70% humidity; Egyptian summer afternoons are hot and dry, so these were
   missed. Now barn heat means THI 79 or more (the livestock "danger" band; 38 °C at 25% is THI 83).
   It raises its own HIGH `environment.heat_risk` alert and marks a group advisory raised in it,
   without lowering that advisory (an earlier version lowered it to INFO, which treated a welfare
   emergency as less urgent). With the hourly baseline the afternoon heat is also part of normal,
   so the healthy pen raised no group advisory at all.
3. **Not changed: only a strong illness is found.** The thermal rule needs the hottest 5% of the
   frame 1.0 °C above normal for 45 minutes; a 1 °C fever through the MLX90640's noise does not
   hold that. Lowering `thermal_delta_c` would need real pen data to check false alarms.
4. **A few failed samples are allowed.** One failed sample of 30 voided the whole minute and
   restarted the 45-minute count. Now up to 5 may fail (`max_sample_errors`). At 1 in 1,000 and
   1 in 200 the advisory was sometimes 10–50 minutes late (a lost frame can tip a borderline
   minute), but it was always raised.
5. **Samples paced by the clock.** `run()` slept 2 s after each sample without counting the read
   time, so on a Pi the logged "minute" lasted about 90 s. Now each sample waits for its 2-second
   slot, a minute ends on the clock, and each row is stamped with its real minute.

Check the I2C error rate on the bench before trusting the node anyway: run `collector.py` for an
hour and count the "sensor error" lines.

## Assumptions

| Item | Value |
| --- | --- |
| Thermal | 768 pixels, 15% animals; skin 35.5 °C + 0.35 × (air − 25 °C) + fever, pixel noise 0.6 °C (animals) and 0.25 °C (air) |
| Movement | share of changed pixels: night 0.03, day 0.09, feeding 07:00 and 16:00 0.16, heat rest above 33 °C, ±20% minute to minute |
| Mild weather | 22.5–25.5 °C, 55% |
| Summer | 26 °C at 03:00 to 38 °C at 15:00; humidity 65% to 25% |
| Node | `config.example.json` (30 samples a minute, delta 1.0 °C, 3 MAD, hourly baselines of 7 days, 45-minute minimum, up to 5 failed samples) |
| Read times | camera 0.03 s, SHT45 0.01 s, thermal as in the table |
