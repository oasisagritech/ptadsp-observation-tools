# HerdWatch: 3D-printable parts

Sensor node enclosure with hood, lid, plate and radiation shield.

**Status:** CAD available: drafted in OpenSCAD and rendered to STL. Not sliced, printed or fit-checked.

Source: `enclosure.scad` (OpenSCAD 2021.01 or later). Board and sensor sizes are nominal: measure yours and edit the source before printing.

| File | Size X × Y × Z (mm) | Solid volume, before (cm³) | Revision 3 (cm³) | Saved |
|---|---|---|---|---|
| `stl/shell.stl` | 156 × 116 × 65 | 154.7 | 131.0 | 15% |
| `stl/lid.stl` | 156 × 116 × 3 | 52.8 | 43.9 | 17% |
| `stl/plate.stl` | 122 × 50 × 3 | 17.3 | 17.3 | 0% |
| `stl/shield.stl` | 70 × 70 × 10 | 13.0 | 13.0 | 0% |
| `stl/hood.stl` | 162 × 43 × 22.5 | 14.3 | 14.2 | 0% |
| **All** | | 252.1 | 219.4 | 13% |

**Revision 3 (2026-12-18):** the shell has 2.4 mm side walls below a full 3 mm top band (the gasket rim is unchanged), lid-insert bosses that stop 14 mm below the rim and are carried on a cone into each corner instead of running to the floor, a 0.6 mm chamfer on the bed edge, filleted Pi standoffs and rails with 45° undersides. The lid has a shallow 0.6 mm inner panel inside the gasket groove. The plate gets rounded corners, the hood rounded front corners and small leg gussets. The shield and hood STLs are now laid out roof-down, the way they print: the shield's 54 mm flat ceiling no longer needs bridging and the hood needs no supports. The plate, shield and hood are thin parts whose shape sets the seal, airflow or rain cover, so they save little or nothing. Every hole, aperture, standoff, insert position, and the gasket groove are unchanged; the roof-edge chamfer lets the next shield plate seat 0.24 mm lower in the stack (checked by `parts_check.json` with `tools/parts_check/parts_check.py` from the website repo). Volumes are solid volumes; actual filament depends on infill.

## Printing

- Stage 1, bench and demo: PLA+, indoors only. It softens at about 55–60 °C: never outdoors or in a barn, and never left in a parked vehicle or closed trunk in a warm climate.
- Stage 2, field trial, once the geometry is settled: ASA for sun and barns, or PETG for shade. Set `material_profile` to `ASA_FIELD` or `PETG_FIELD` and export again; the STL files are `PLA_BENCH`.
- Guide: https://oasisagritech.org/designs/print-guide/

3D view: https://oasisagritech.org/designs/ptadsp/

Licence: CERN-OHL-P-2.0 (hardware).
