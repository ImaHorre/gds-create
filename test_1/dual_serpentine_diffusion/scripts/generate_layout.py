#!/usr/bin/env python3
"""
Dual serpentine diffusion device – GDS mask layout generator.
Run with: python scripts/generate_layout.py
Requires: klayout>=0.28, pyyaml>=6.0, numpy>=1.24
"""
import pya
import yaml
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pcells.dual_serpentine   import compute_rows_and_turns, draw_serpentine_channels
from pcells.microchannel_array import draw_microchannel_array

SPEC_PATH  = Path(__file__).parent.parent / "design" / "spec.yaml"
OUTPUT_DIR = Path(__file__).parent.parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# ── Load spec ─────────────────────────────────────────────────────────────────
with open(SPEC_PATH) as f:
    spec = yaml.safe_load(f)

# ── Layout bootstrap ──────────────────────────────────────────────────────────
layout = pya.Layout()
layout.dbu = 0.001          # 1 nm per database unit; all coords in µm
top    = layout.create_cell(spec["metadata"]["name"].upper())

lm = {}                     # layer_id (int) → KLayout layer index
for lyr in spec["layers"]:
    lm[lyr["id"]] = layout.layer(lyr["id"], lyr.get("gds_datatype", 0))

def u(x_um):
    """µm → integer DB units."""
    return int(round(x_um / layout.dbu))

def pt(x_um, y_um):
    return pya.Point(u(x_um), u(y_um))

# ── Resolve component specs ───────────────────────────────────────────────────
comps  = {c["id"]: c for c in spec["components"]}
serp   = comps["serpentine_main"]
mc     = comps["microchannels_main"]
stubs_spec = comps["stubs"]

CH_W   = serp["channel_width"]      # 2000
GAP    = serp["channel_gap"]        # 4000  edge-to-edge
C2C    = CH_W + GAP                 # 6000  center-to-center
N_ROWS = serp["n_rows"]             # 6
ROW_L  = serp["row_length"]         # 66000
R_IN   = serp["r_inner"]            # 1000
R_OUT  = R_IN + C2C                 # 7000
X_L    = serp["x_start"]            # 10000
X_R    = X_L + ROW_L               # 76000
Y_A1   = serp["y_a_row1"]          # 87000
CW     = spec["chip"]["width"]      # 100000
CH_H   = spec["chip"]["height"]     # 100000

# ═══════════════════════════════════════════════════════════════════════════════
#  CHIP OUTLINE
# ═══════════════════════════════════════════════════════════════════════════════

def draw_rounded_rect(cell, layer_idx, x, y, w, h, r, n_corner=32):
    pts = []
    corners = [
        (x + r,     y + r,     180),
        (x + w - r, y + r,     270),
        (x + w - r, y + h - r,   0),
        (x + r,     y + h - r,  90),
    ]
    steps = max(4, n_corner // 4)
    for cx, cy, start_deg in corners:
        for i in range(steps + 1):
            a = math.radians(start_deg + i * 90.0 / steps)
            pts.append(pya.Point(u(cx + r * math.cos(a)), u(cy + r * math.sin(a))))
    cell.shapes(layer_idx).insert(pya.Polygon(pts))

chip = spec["chip"]
draw_rounded_rect(
    top, lm[99],
    chip["origin"][0], chip["origin"][1],
    chip["width"], chip["height"],
    chip.get("corner_radius", 0),
)

# ═══════════════════════════════════════════════════════════════════════════════
#  PORT CIRCLES
# ═══════════════════════════════════════════════════════════════════════════════

def draw_circle(cell, layer_idx, cx, cy, r, n=64):
    pts = [pya.Point(u(cx + r * math.cos(2 * math.pi * i / n)),
                     u(cy + r * math.sin(2 * math.pi * i / n))) for i in range(n)]
    cell.shapes(layer_idx).insert(pya.Polygon(pts))

port_positions = {}
for port in spec["ports"]:
    li = lm[port["layer"]]
    r  = port["diameter"] / 2
    draw_circle(top, li, port["x"], port["y"], r)
    port_positions[port["id"]] = (port["x"], port["y"])

# ═══════════════════════════════════════════════════════════════════════════════
#  SERPENTINE CHANNELS  (calls pcell module)
# ═══════════════════════════════════════════════════════════════════════════════

rows, turns = compute_rows_and_turns(
    y_a1=Y_A1, n_rows=N_ROWS, r_in=R_IN, r_out=R_OUT,
    c2c=C2C, x_left=X_L, x_right=X_R
)

draw_serpentine_channels(
    cell=top, layer_idx=lm[serp["layer"]],
    rows=rows, turns=turns,
    ch_w=CH_W, r_in=R_IN, r_out=R_OUT, c2c=C2C,
    x_left=X_L, x_right=X_R,
    n_arc=64,
)

# ── Port stub channels (L-shaped paths at x=0) ───────────────────────────────

def draw_path(cell, layer_idx, waypoints_um, width_um):
    pts  = [pya.Point(u(x), u(y)) for x, y in waypoints_um]
    half = u(width_um / 2)
    cell.shapes(layer_idx).insert(pya.Path(pts, u(width_um), half, half))

# Serpentine endpoint Y positions
y_a_start = rows[0]["y_a"]
y_b_start = rows[0]["y_b"]
y_a_end   = rows[-1]["y_a"]
y_b_end   = rows[-1]["y_b"]

stub_lyr = lm[stubs_spec["layer"]]
stub_w   = stubs_spec["channel_width"]

stub_total_a = 0.0
stub_total_b = 0.0

for conn in stubs_spec["connections"]:
    pid   = conn["port_id"]
    py    = conn["port_y"]
    px    = 0.0

    if pid == "inlet_a":
        ch_y = y_a_start
        ch_x = X_L
        is_a = True
    elif pid == "inlet_b":
        ch_y = y_b_start
        ch_x = X_L
        is_a = False
    elif pid == "outlet_a":
        ch_y = y_a_end
        ch_x = X_L
        is_a = True
    else:  # outlet_b
        ch_y = y_b_end
        ch_x = X_L
        is_a = False

    # L-shape: horizontal at port_y from x=0 to x=ch_x, then vertical to ch_y
    waypoints = [(px, py), (ch_x, py), (ch_x, ch_y)]
    draw_path(top, stub_lyr, waypoints, stub_w)

    seg_len = abs(ch_x - px) + abs(ch_y - py)
    if is_a:
        stub_total_a += seg_len
    else:
        stub_total_b += seg_len

# ═══════════════════════════════════════════════════════════════════════════════
#  MICROCHANNEL ARRAY  (calls pcell module)
# ═══════════════════════════════════════════════════════════════════════════════

draw_microchannel_array(
    cell=top, layer_idx=lm[mc["layer"]],
    rows=rows, turns=turns,
    ch_w=CH_W, c2c=C2C, r_in=R_IN, r_out=R_OUT,
    x_left=X_L, x_right=X_R,
    mc_inlet_w=mc["inlet_width"],
    mc_outlet_w=mc["outlet_width"],
    mc_length=mc["length"],
    pitch=mc["pitch"],
    taper_start=mc["taper_start_frac"],
    taper_end=mc["taper_end_frac"],
    ext_a=mc["extend_into_a"],
    ext_b=mc["extend_into_b"],
    n_seg=mc["n_taper_segments"],
)

# ═══════════════════════════════════════════════════════════════════════════════
#  VALIDATION
# ═══════════════════════════════════════════════════════════════════════════════

def _matplotlib_preview(layout, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.patches as patches

        fig, ax = plt.subplots(figsize=(10, 10))
        ax.set_aspect("equal")
        dbu = layout.dbu
        colors = {1: ("#4488ff", 0.6), 2: ("#ff8844", 0.8), 99: ("#aaaaaa", 0.3)}
        for lid in [99, 1, 2]:
            if lid not in lm:
                continue
            col, alp = colors.get(lid, ("#888888", 0.5))
            it = layout.top_cell().shapes(lm[lid]).begin(
                pya.Shapes.SBoxes | pya.Shapes.SPolygons | pya.Shapes.SPaths)
            while not it.at_end():
                sh = it.shape()
                if sh.is_polygon() or sh.is_path():
                    poly = sh.polygon if sh.is_polygon() else sh.path.polygon()
                    xs = [v.x * dbu for v in poly.each_point_hull()]
                    ys = [v.y * dbu for v in poly.each_point_hull()]
                    ax.fill(xs, ys, color=col, alpha=alp)
                elif sh.is_box():
                    b = sh.box
                    ax.add_patch(patches.Rectangle(
                        (b.left * dbu, b.bottom * dbu),
                        b.width() * dbu, b.height() * dbu,
                        facecolor=col, edgecolor="none", alpha=alp))
                it.next()
        ax.set_xlim(0, layout.top_cell().dbbox().right * dbu)
        ax.set_ylim(0, layout.top_cell().dbbox().top * dbu)
        plt.tight_layout()
        plt.savefig(str(path), dpi=150)
        plt.close()
        print(f"[PNG]    {path} (matplotlib fallback)")
    except ImportError:
        print("[WARN]   No preview — install matplotlib or run inside KLayout.")


def channel_length_straight(n_rows, row_l):
    return n_rows * row_l

def channel_length_turns(turns, r_in, r_out):
    len_a = len_b = 0.0
    for t in turns:
        if t["a_is_outer"]:
            len_a += math.pi * r_out
            len_b += math.pi * r_in
        else:
            len_a += math.pi * r_in
            len_b += math.pi * r_out
    return len_a, len_b

straight_len = channel_length_straight(N_ROWS, ROW_L)
turn_a, turn_b = channel_length_turns(turns, R_IN, R_OUT)
total_a = straight_len + turn_a + stub_total_a
total_b = straight_len + turn_b + stub_total_b

errors   = []
warnings = []

# Min channel width
if CH_W < 20:
    errors.append(f"Main channel width {CH_W} µm < 20 µm minimum")
if mc["inlet_width"] < 5:
    errors.append(f"Microchannel inlet width {mc['inlet_width']} µm < 5 µm absolute minimum")

# Chip bounds
serp_y_max = Y_A1 + CH_W / 2
serp_y_min = min(y_a_end, y_b_end) - CH_W / 2
turn_x_min = X_L - (R_OUT + CH_W / 2)
turn_x_max = X_R + (R_OUT + CH_W / 2)

if serp_y_max > CW - 500:
    warnings.append(f"Serpentine top edge {serp_y_max} µm close to chip edge")
if serp_y_min < 500:
    warnings.append(f"Serpentine bottom edge {serp_y_min} µm close to chip edge")
if turn_x_min < 500:
    errors.append(f"Turn extends to x={turn_x_min} µm — within 500 µm margin of left edge")
if turn_x_max > CW - 500:
    errors.append(f"Turn extends to x={turn_x_max} µm — within 500 µm margin of right edge")

# Channel length symmetry
len_diff = abs(total_a - total_b)
if len_diff > 50000:
    warnings.append(
        f"Channel length difference A-B = {len_diff/1000:.1f} mm "
        f"(A={total_a/1000:.1f} mm, B={total_b/1000:.1f} mm)"
    )

# Port clearance (3× diameter from chip edge)
for port in spec["ports"]:
    min_edge = 3 * port["diameter"] / 2
    if port["x"] < min_edge or port["x"] > CW - min_edge:
        warnings.append(f"Port {port['id']}: x={port['x']} µm closer than 3×radius from chip edge")

# Microchannel pitch vs width
if mc["pitch"] <= mc["outlet_width"]:
    errors.append(
        f"Microchannel pitch {mc['pitch']} µm ≤ outlet width {mc['outlet_width']} µm (channels would overlap)")

# ── Write validation report ───────────────────────────────────────────────────

report_lines = [
    "# Validation Report — dual_serpentine_diffusion",
    "",
    "## Channel Lengths",
    f"| Channel | Serpentine only | + Stubs | Target |",
    f"|---------|----------------|---------|--------|",
    f"| A       | {(straight_len+turn_a)/1000:.1f} mm | {total_a/1000:.1f} mm | ~500 mm |",
    f"| B       | {(straight_len+turn_b)/1000:.1f} mm | {total_b/1000:.1f} mm | ~500 mm |",
    "",
    "## DRC Results",
    "",
    "| Check | Result | Detail |",
    "|-------|--------|--------|",
]

checks = [
    ("Min main channel width ≥ 20 µm",    not any("Main channel" in e for e in errors), f"{CH_W} µm"),
    ("Microchannel inlet width ≥ 5 µm",   not any("Microchannel inlet" in e for e in errors), f"{mc['inlet_width']} µm"),
    ("Chip bounds (500 µm margin)",        not any("margin" in e for e in errors), f"L:{turn_x_min:.0f} R:{turn_x_max:.0f} T:{serp_y_max:.0f} B:{serp_y_min:.0f} µm"),
    ("Port clearance",                     not any("Port" in w for w in warnings), "all ports at x=0"),
    ("Microchannel pitch > outlet width",  not any("overlap" in e for e in errors), f"pitch={mc['pitch']} µm, outlet={mc['outlet_width']} µm"),
    ("Channel length symmetry (< 50 mm Δ)", len_diff <= 50000, f"Δ={len_diff/1000:.1f} mm"),
]

for name, passed, detail in checks:
    status = "PASS" if passed else ("WARN" if name == "Port clearance" or "symmetry" in name else "FAIL")
    if not passed and status == "FAIL":
        status = "FAIL"
    if not passed and ("clearance" in name.lower() or "symmetry" in name.lower()):
        status = "WARN"
    report_lines.append(f"| {name} | {status} | {detail} |")

if warnings:
    report_lines += ["", "## Warnings", ""]
    for w in warnings:
        report_lines.append(f"- {w}")

if errors:
    report_lines += ["", "## Errors", ""]
    for e in errors:
        report_lines.append(f"- {e}")

report_path = OUTPUT_DIR / "validation_report.md"
report_path.write_text("\n".join(report_lines), encoding="utf-8")
print(f"[REPORT] {report_path}")

if errors:
    print("[FAIL] Validation errors — GDS not written.")
    sys.exit(1)

# ═══════════════════════════════════════════════════════════════════════════════
#  EXPORT
# ═══════════════════════════════════════════════════════════════════════════════

gds_path = OUTPUT_DIR / "design.gds"
opts = pya.SaveLayoutOptions()
opts.format = "GDS2"
layout.write(str(gds_path), opts)
print(f"[GDS]    {gds_path}")

# PNG via KLayout viewer or Matplotlib fallback
png_path = OUTPUT_DIR / "preview.png"
try:
    view = pya.LayoutView()
    view.load_layout(layout, True)
    view.max_hier()
    view.zoom_fit()
    bb = layout.top_cell().dbbox()
    aspect = bb.height() / bb.width() if bb.width() else 1.0
    view.save_image(str(png_path), 2000, int(2000 * aspect))
    print(f"[PNG]    {png_path}")
except Exception:
    _matplotlib_preview(layout, png_path)

print("[DONE]")
