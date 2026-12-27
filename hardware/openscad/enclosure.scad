// PTADSP node enclosure (bench kit) — parametric OpenSCAD model
// Open in OpenSCAD 2021+ (https://openscad.org), choose a part, F6 to render, File > Export STL.
// Print in ASA or PETG, 0.2 mm layers, 4 walls, 25 % infill. All units mm.
//
// Parts:  "shell"  main box with Raspberry Pi 5 standoffs and cable gland hole
//         "lid"    rear lid with gasket groove (use 2 mm EPDM cord or printed TPU)
//         "plate"  front sensor plate: thermal aperture + Camera Module 3 mount
//         "shield" louvred radiation shield for the SHT45 (print 5, stack on M3 rod)
//         "hood"   sun/rain hood that clips over the front
//         "all"    preview of the assembly

// ---------- material profile: https://oasisagritech.org/designs/print-guide/ ----------
// Starting values, not print-tested. Export mating parts with the same profile.
material_profile = "PLA_BENCH";  // "PLA_BENCH" (geometry as drawn) | "PETG_FIELD" | "ASA_FIELD"
shrink_comp = -1;                // added size in percent; -1 = profile value (ASA 0.3, others 0)
fit_clearance = -1;              // added radial clearance in mm on sliding and snap fits; -1 = profile value
mat_shrink = shrink_comp >= 0 ? shrink_comp : material_profile == "ASA_FIELD" ? 0.3 : 0;
mat_fit = fit_clearance >= 0 ? fit_clearance : material_profile == "ASA_FIELD" ? 0.2 : material_profile == "PETG_FIELD" ? 0.1 : 0;
assert(material_profile == "PLA_BENCH" || material_profile == "PETG_FIELD" || material_profile == "ASA_FIELD", "unknown material_profile");
module mat_scale() { scale((1 + mat_shrink / 100) * [1, 1, 1]) children(); }
part = "all";

// ---------------- parameters ----------------
inner = [150, 110, 62];      // inside of the box (x width, y depth, z height)
wall = 3;
corner_r = 6;
pi_holes = [58, 49];         // Raspberry Pi 5 mounting pattern (M2.5)
pi_offset = [18, 18];        // Pi corner position from inner corner
standoff_h = 6;
thermal_aperture = 14;       // MLX90640 can is ~9.6 mm; Boson+ field build: 26 mm for the Ø25 Ge window
thermal_board = [26, 18];    // measure your breakout and adjust
thermal_hole_pitch = [20.3, 12.7];
cam_holes = [21, 12.5];      // Camera Module 3 (M2)
cam_aperture = 9;
gland_d = 16.5;              // M16 cable gland
$fn = 48;

module rbox(size, r) {
  hull() for (x = [r, size[0] - r], y = [r, size[1] - r]) translate([x, y, 0]) cylinder(r = r, h = size[2]);
}
// revision 3 helpers: rounded box with a 0.6 mm chamfer on the bed edge (outer shells only)
module rbox_ch(size, r, ch = 0.6) {
  hull() for (x = [r, size[0] - r], y = [r, size[1] - r]) translate([x, y, 0]) {
    cylinder(r1 = r - ch, r2 = r, h = ch);
    translate([0, 0, ch]) cylinder(r = r, h = size[2] - ch);
  }
}
// rounded rectangle in 2D, corner at the origin; stays solid even when r is half a side
module rr2d(w, d, r) { hull() for (x = [r, w - r], y = [r, d - r]) translate([x, y]) circle(r = r); }

lid_pts = [for (x = [wall + 6, inner[0] + wall - 6], y = [wall + 6, inner[1] + wall - 6]) [x, y]];
side_wall = 2.4;             // revision 3: side walls 2.4 mm below the top 10 mm band (rim stays 3 mm for the gasket)
band_z = inner[2] + wall - 10;

module shell() {
  outer = inner + [2 * wall, 2 * wall, wall];
  difference() {
    union() {
      difference() {
        rbox_ch(outer, corner_r);
        // cavity: 2.4 mm walls low down, a 45 degree step, then the full 3 mm rim at the top
        translate([side_wall, side_wall, wall]) rbox([inner[0] + 1.2, inner[1] + 1.2, band_z - wall - 0.6], corner_r - side_wall);
        hull() {
          translate([side_wall, side_wall, band_z - 0.61]) rbox([inner[0] + 1.2, inner[1] + 1.2, 0.01], corner_r - side_wall);
          translate([wall, wall, band_z]) rbox([inner[0], inner[1], 0.01], corner_r - wall);
        }
        translate([wall, wall, band_z]) rbox([inner[0], inner[1], inner[2] + 1], corner_r - wall);
      }
      // corner bosses for the lid inserts: 14 mm deep at the top, carried on a cone into the corner
      for (p = lid_pts) {
        cx = p[0] < outer[0] / 2 ? 2.2 : outer[0] - 2.2;
        cy = p[1] < outer[1] / 2 ? 2.2 : outer[1] - 2.2;
        hull() {
          translate([p[0], p[1], outer[2] - 14]) cylinder(d = 10, h = 14);
          translate([cx, cy, outer[2] - 14]) cylinder(d = 1, h = 14, $fn = 8);
          translate([cx, cy, outer[2] - 31]) cylinder(d = 1, h = 1, $fn = 8);
        }
      }
      // Pi 5 standoffs, with a small fillet at the floor
      for (dx = [0, pi_holes[0]], dy = [0, pi_holes[1]])
        translate([wall + pi_offset[0] + dx + 3.5, wall + inner[1] - pi_offset[1] - dy - 3.5, wall]) {
          cylinder(d = 6, h = standoff_h);
          cylinder(d1 = 9, d2 = 6, h = 1.5);
        }
      // plate rebate rails, same position and top faces; revision 3 gives them 45 degree undersides (no flat overhang)
      for (r = [[wall + 6 - 1, side_wall], [wall + inner[2] - 6 - 1, wall]])
        translate([wall + 12, 0, 0]) rotate([90, 0, 90]) linear_extrude(height = inner[0] - 24)
          polygon([[r[1] - 0.01, r[0] - (6 - r[1]) - 0.4], [6, r[0]], [6, r[0] + 2], [r[1] - 0.01, r[0] + 2]]);
    }
    // front opening for the sensor plate
    translate([wall + 15, -1, wall + 8]) cube([inner[0] - 30, wall + 2, inner[2] - 14]);
    // cable gland in the floor, rear
    translate([outer[0] - 30, outer[1] - 25, -1]) cylinder(d = gland_d, h = wall + 2);
    // vent for the shield wiring
    translate([outer[0] - 1 - wall, outer[1] / 2, wall + 20]) rotate([0, 90, 0]) cylinder(d = 8, h = wall + 2);
    // lid screw holes (M3 heat-set inserts, 4 corners)
    for (p = lid_pts) translate([p[0], p[1], outer[2] - 8]) cylinder(d = 4.2, h = 9);
    // Pi standoff pilot holes
    for (dx = [0, pi_holes[0]], dy = [0, pi_holes[1]])
      translate([wall + pi_offset[0] + dx + 3.5, wall + inner[1] - pi_offset[1] - dy - 3.5, wall]) cylinder(d = 2.4, h = standoff_h + 1);
  }
}

module lid() {
  outer = [inner[0] + 2 * wall, inner[1] + 2 * wall, wall];
  difference() {
    rbox_ch(outer, corner_r);
    for (x = [wall + 6, outer[0] - wall - 6], y = [wall + 6, outer[1] - wall - 6]) translate([x, y, -1]) cylinder(d = 3.4, h = wall + 2);
    // gasket groove
    translate([wall - 1, wall - 1, wall - 1.2]) difference() {
      rbox([inner[0] + 2, inner[1] + 2, 2], corner_r - wall + 1);
      translate([2, 2, -1]) rbox([inner[0] - 2, inner[1] - 2, 4], corner_r - wall);
    }
    // revision 3: shallow inner panel (2.4 mm skin), keeping a 2 mm land inside the groove and pads round the screws
    translate([0, 0, wall - 0.6]) linear_extrude(height = 1) offset(r = -3) offset(r = 3) difference() {
      translate([wall + 3, wall + 3]) rr2d(inner[0] - 6, inner[1] - 6, 2);
      for (x = [wall + 6, outer[0] - wall - 6], y = [wall + 6, outer[1] - wall - 6]) translate([x, y]) circle(d = 11);
    }
  }
}

module plate() {
  size = [inner[0] - 28, inner[2] - 12, 3];
  difference() {
    // revision 3: 2 mm rounded corners and a 0.4 mm chamfer on the bed edge
    hull() {
      translate([0.4, 0.4, 0]) linear_extrude(height = 0.4) rr2d(size[0] - 0.8, size[1] - 0.8, 1.6);
      translate([0, 0, 0.4]) linear_extrude(height = size[2] - 0.4) rr2d(size[0], size[1], 2);
    }
    // thermal aperture (upper left) with a 1 mm recess for a protective window
    translate([size[0] * 0.3, size[1] * 0.68, -1]) cylinder(d = thermal_aperture, h = 5);
    translate([size[0] * 0.3, size[1] * 0.68, size[2] - 1]) cylinder(d = thermal_aperture + 6, h = 2);
    for (sx = [-1, 1], sy = [-1, 1])
      translate([size[0] * 0.3 + sx * thermal_hole_pitch[0] / 2, size[1] * 0.68 + sy * thermal_hole_pitch[1] / 2, -1]) cylinder(d = 2.7, h = 5);
    // camera aperture (lower right) + M2 holes
    translate([size[0] * 0.68, size[1] * 0.32, -1]) cylinder(d = cam_aperture, h = 5);
    for (sx = [-1, 1], sy = [-1, 1])
      translate([size[0] * 0.68 + sx * cam_holes[0] / 2, size[1] * 0.32 + sy * cam_holes[1] / 2 + 2.5, -1]) cylinder(d = 2.2, h = 5);
    // status LED (5 mm)
    translate([size[0] - 10, size[1] - 10, -1]) cylinder(d = 5.1, h = 5);
  }
}

// shield plate as installed (wide end down); part="shield" prints it roof-down, see below
module shield_plate() {
  difference() {
    union() {
      cylinder(d1 = 70, d2 = 62.32, h = 9.6);
      translate([0, 0, 9.6]) cylinder(d1 = 62.32, d2 = 61.52, h = 0.4);   // revision 3: 0.4 mm chamfer on the roof edge (bed edge when printed)
    }
    translate([0, 0, -0.01]) cylinder(d1 = 62, d2 = 54, h = 8);
    for (a = [0, 120, 240]) rotate(a) translate([24, 0, -1]) cylinder(d = 3.4, h = 12); // M3 stacking rods
  }
}

// hood as installed (legs down); part="hood" prints it roof-down, see below
module hood() {
  w = inner[0] + 2 * wall + 6;
  difference() {
    translate([-3, -40, 0]) linear_extrude(height = 2.5) union() {   // revision 3: rounded front corners
      rr2d(w, 43, 8);
      translate([0, 20]) square([w, 23]);                   // square back edge where the legs join
    }
    translate([wall + 6, -38, -1]) linear_extrude(height = 4) rr2d(w - 2 * wall - 18, 10, 2); // drip slot
  }
  for (x = [-3, w - 5.5]) {
    translate([x, 0, -20]) cube([2.5, 3, 22]);
    // revision 3: small gusset in front of each leg, under the roof
    translate([x, 0.01, 0.01]) rotate([90, 0, 90]) linear_extrude(height = 2.5) polygon([[0, 0], [-3.5, 0], [0, -3.5]]);
  }
}

mat_scale() if (part == "shell") shell();
else if (part == "lid") lid();
else if (part == "plate") plate();
else if (part == "shield") translate([0, 0, 10]) mirror([0, 0, 1]) shield_plate();   // prints roof-down: no flat ceiling to bridge
else if (part == "hood") translate([0, 0, 2.5]) mirror([0, 0, 1]) hood();          // prints roof-down, legs up
else {
  color("#d9d2c3") shell();
  color("#24203d") translate([0, 0, inner[2] + wall + 0.5]) lid();
  color("#2b2559") translate([wall + 14, wall + 0.2, wall + 6]) rotate([90, 0, 0]) translate([0, 0, -3]) plate();
  color("#d9d2c3") for (i = [0:4]) translate([inner[0] + 2 * wall + 40, inner[1] / 2, i * 9]) shield_plate();
  color("#d9d2c3") translate([0, 0, inner[2] + wall + 3]) hood();
}
