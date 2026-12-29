# HerdWatch (PTADSP Observation Tools)

**Parts specified (TRL 2)** · software bench works, hardware not yet built. This is the stage shown on [oasisagritech.org](https://oasisagritech.org/products/ptadsp/).

Observation QA is the checker inside this repository.

A small, offline tool for checking timestamped measurements from instruments or simulators. Give it a CSV or JSONL batch and its expected sampling cadence. It validates the records and reports completeness and quality flags for each stream and metric.

## What PTADSP is and who this is for

PTADSP is the project name behind HerdWatch: heat and behaviour monitoring for a livestock group, with a veterinarian reviewing every advisory. It does not detect or diagnose disease. Work of that kind depends on readings from sensors, field instruments and simulations arriving on schedule and being trustworthy before anyone draws conclusions from them.

This repository holds a small, self-contained piece of that work: a checker for those readings. It is for people who collect timestamped measurements and want a quick, repeatable answer to three questions before they use a batch: is the file well formed, which time slots are missing, and how many readings did the source itself flag as suspect. It runs on a laptop with plain Python, needs no network or accounts, and prints a JSON report that a script or a person can read. It checks data quality only; it does not detect or diagnose disease.

## Barn example

[`examples/barn.csv`](examples/barn.csv) (and the same rows in [`barn.jsonl`](examples/barn.jsonl)) holds 15 fictional minutes from two PTADSP pen nodes on a summer morning. Like the real node, each pen reports `temperature_c` and `relative_humidity_pct` once a minute, so the cadence is 60 seconds:

```sh
python observation_qa.py check examples/barn.csv --cadence-seconds 60
python observation_qa.py check examples/barn.csv --cadence-seconds 60 --policy min-coverage=95,max-suspect=0
```

The report shows two problems a farm would want to know about before trusting the data:

- **pen-2 went quiet for three minutes** (09:05 to 09:07): 12 of 15 minutes, 80% coverage, for both readings. On the node one missing minute is bridged, but two or more in a row (as here) reset the 45-minute advisory clock, so a gap like this can delay an alert.
- **pen-1 has one suspect temperature** at 09:09: 47.5 °C in the middle of readings near 32 °C, as when sun falls on the sensor. The node marked it suspect; it still counts toward coverage.

The second command applies a strict policy and exits with 3, listing all three breaches. The pen labels and readings are made up; no farm data is included.

## Install

Install from a clone to get the `observation-qa` command:

```sh
python -m pip install .
observation-qa check examples/barn.csv --cadence-seconds 60
```

You can also run the script directly without installing, as shown below.

## First run

Use Python 3.10 or later. The tool uses the standard library.

```sh
python observation_qa.py check examples/light.csv --cadence-seconds 10
python observation_qa.py demo my-example.jsonl
python observation_qa.py check my-example.jsonl --cadence-seconds 10
python -m unittest discover -s tests -v
```

The smallest sample, `light.csv`, has nine fictional illuminance measurements. The east instrument supplies all five slots and marks one value suspect. The west instrument supplies four of five slots, for 80% coverage. The generator creates a new output file and refuses to overwrite an existing file.

## Observation contract

Use exactly these six fields. Each nonempty JSONL file contains one object per line; blank or whitespace-only lines are skipped, and error messages keep the original line numbers. A CSV file has a single header, in any column order. Both formats accept UTF-8 and an optional byte-order mark.

| Field | Meaning |
| --- | --- |
| `time_utc` | UTC calendar time at whole-second precision, e.g. `2030-04-01T12:00:00Z`. |
| `stream` | Pseudonymous instrument or simulator label, e.g. `demo-west`. |
| `metric` | Measurement name such as `illuminance`. |
| `value` | Finite numeric measurement. JSONL uses a JSON number. |
| `unit` | Stable label for the unit within a series, e.g. `lux`. |
| `quality` | Source assessment, either `ok` or `suspect`. |

Stream, metric and unit labels start with an ASCII letter and may contain letters, digits, underscores, hyphens or periods, up to 64 characters. Keep one unit for each stream/metric pair. Observations within a pair must advance in time; records from different pairs may interleave.

## Reading the report

The first observed timestamp anchors the sampling grid for each pair. Subsequent timestamps must land on this grid. The tool counts whole missing slots between successive records. Coverage is the percentage of expected slots containing a record from the first through the last timestamp, inclusive. A suspect record contributes to coverage and to the suspect count. A completely silent stream and missing time outside a series' observed span require an independent schedule to detect.

The `check` command prints a JSON report on success. The CLI returns 0 for valid input, 1 for validation or file errors, 2 for invalid command syntax, and 3 when a `--policy` is breached. Without `--policy`, missing slots or suspect rows are reportable conditions in a valid batch and the exit code stays 0. The checker performs no network access and retains one accumulator per stream/metric pair.

## Quality policy for CI

Add `--policy` to make `check` fail when any stream/metric series falls short of your thresholds:

```sh
python observation_qa.py check examples/light.csv --cadence-seconds 10 --policy min-coverage=95,max-suspect=0
```

| Rule | Fails a series when |
| --- | --- |
| `min-coverage=PERCENT` | `coverage_percent` is below PERCENT (0 to 100). |
| `max-missing=COUNT` | `missing` slots exceed COUNT. |
| `max-suspect=COUNT` | `suspect` rows exceed COUNT. |
| `max-early-times=COUNT` | more than COUNT rows are dated before 1 January 2026 (`early_times`). |

`early_times` catches a node whose clock was lost: a Raspberry Pi that restarts without its real-time clock battery and without network time dates its rows in 1970 or at its last shutdown. Every HerdWatch node in the [parts list](https://oasisagritech.org/products/ptadsp/) has a clock battery (Raspberry Pi RTC battery SC1163 on the Pi 5's BAT connector), and the node collector refuses to log while the clock reads before 2026. Use `--policy max-early-times=0` on node exports.

Separate rules with commas or repeat `--policy`; each rule may appear once. The report gains a `policy` object with the `rules`, a `passed` flag and one `breaches` entry (stream, metric, rule, limit, actual) per failing series and rule. Each breach is also printed to stderr, and the command exits with 3. The sample above exits with 3 because `demo-east` has one suspect row and `demo-west` has 80% coverage. An unknown rule or out-of-range value is a syntax error (exit 2), and an invalid batch still exits with 1, so a CI step can tell a bad file from a quality shortfall. Reports without `--policy` are unchanged.

## Cite

Haddad H. (2026). HerdWatch v0.2.0 [Software]. Oasis Agritech. https://doi.org/10.5281/zenodo.24847295

This DOI always resolves to the latest archived version.

## Use of AI

Much of this repository (code, designs and documentation) was produced with generative AI tools, including Anthropic's Claude, OpenAI Codex and Google Gemini, under the direction of the author. Check anything here before you rely on it. See [AI-USE.md](.github/AI-USE.md) and [how generative AI was used](https://oasisagritech.org/pricing/#ai).

## Contributing and license

Use the [contribution guide](CONTRIBUTING.md) for changes to the contract or tests. The newly authored tools and examples in this repository are licensed under the [MIT License](LICENSE). The documentation (this README and the other written guides) is licensed under Creative Commons Attribution 4.0 (CC BY 4.0); see [LICENSE-DOCS.txt](LICENSE-DOCS.txt). The printable parts in [hardware/openscad/](hardware/openscad/) are licensed under the CERN Open Hardware Licence Version 2, Permissive (CERN-OHL-P-2.0); see [LICENSE-HARDWARE.txt](LICENSE-HARDWARE.txt).

The [`LICENSES/`](LICENSES/) folder and [`REUSE.toml`](REUSE.toml) record which licence covers each file, in the machine-readable [REUSE](https://reuse.software/) format. Security problems: see [SECURITY.md](.github/SECURITY.md). Contributions: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Bench, field node and simulator

The same code as the [HerdWatch build kit](https://oasisagritech.org/products/ptadsp/), kept here so it can be read, tested and cited:

- [`software/bench/`](software/bench/): desktop replay bench and its rules.
- [`software/node/`](software/node/): collector service for a Raspberry Pi field node, installer and tests.
- [`software/sim/`](software/sim/): a virtual pen that runs the node and bench code on stand-in sensors.

The hardware has not been built. Every result so far comes from recorded or simulated data.

## 3D-printable parts

OpenSCAD source and STL files are in [`hardware/openscad/`](hardware/openscad/). [Turn them in 3D](https://oasisagritech.org/designs/ptadsp/). CAD only: not yet sliced, printed or fit-checked.

[`okh.toml`](okh.toml) lists where the parts list, build instructions and design files are, in the machine-readable Open Know-How format, so that open hardware search engines and reviewers (for example under DIN SPEC 3105) can find them.
