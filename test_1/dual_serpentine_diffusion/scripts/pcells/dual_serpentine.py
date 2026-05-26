"""
Dual serpentine geometry: row/turn computation and KLayout drawing.

Layout convention
-----------------
- Rows are horizontal (±X direction).
- Row 0 goes RIGHT (from x_left to x_right).
- Even-indexed rows go RIGHT; odd-indexed go LEFT.
- With n_rows=6 (even), the last row (row 5) goes LEFT and exits at x_left,
  so both the inlets (row 0, x_left) and outlets (row 5, x_left) are on
  the same side of the chip.
- A and B maintain a constant c2c center-to-center distance throughout.
- At each U-turn the channels swap upper/lower order (unavoidable with
  concentric arcs).  The edge-to-edge gap equals c2c - ch_w = channel_gap.

Turn geometry
-------------
At a right turn (channels coming from the left, turning back leftward):
  - The lower channel (y_lower) is the INNER arc  (radius r_in).
  - The upper channel (y_upper) is the OUTER arc  (radius r_out = r_in + c2c).
  - Turn centre is at (x_right, y_lower - r_in).
  - After 180°: y_lower_new = y_tc - r_in, y_upper_new = y_tc - r_out.
  - A and B have swapped vertical order.

At a left turn (channels coming from the right, turning back rightward):
  - Same logic; turn centre is at (x_left, y_lower - r_in).
"""
import pya
import math


def compute_rows_and_turns(y_a1, n_rows, r_in, r_out, c2c, x_left, x_right):
    """
    Compute Y centerlines for each row and turn metadata.

    Returns
    -------
    rows  : list of dicts
        keys: idx, y_a, y_b, direction, x_start, x_end
    turns : list of dicts
        keys: after_row, side, x_tc, y_tc, r_a, r_b, a_is_outer
    """
    rows  = []
    turns = []
    y_a = float(y_a1)
    y_b = float(y_a1) - c2c        # B starts below A

    for i in range(n_rows):
        going_right = (i % 2 == 0)
        rows.append({
            "idx":       i,
            "y_a":       y_a,
            "y_b":       y_b,
            "direction": "right" if going_right else "left",
            "x_start":   x_left  if going_right else x_right,
            "x_end":     x_right if going_right else x_left,
        })

        if i < n_rows - 1:
            a_is_upper = (y_a > y_b)
            y_lower = min(y_a, y_b)
            y_upper = max(y_a, y_b)
            x_tc    = x_right if going_right else x_left
            y_tc    = y_lower - r_in

            # Which channel is on which arc
            if a_is_upper:
                r_a, r_b = r_out, r_in
            else:
                r_a, r_b = r_in, r_out

            turns.append({
                "after_row":  i,
                "side":       "right" if going_right else "left",
                "x_tc":       x_tc,
                "y_tc":       y_tc,
                "y_upper":    y_upper,
                "y_lower":    y_lower,
                "r_a":        r_a,
                "r_b":        r_b,
                "a_is_outer": a_is_upper,
            })

            y_a = y_tc - r_a
            y_b = y_tc - r_b

    return rows, turns


# ---------------------------------------------------------------------------
#  Drawing helpers
# ---------------------------------------------------------------------------

def _u(x_um, dbu=0.001):
    return int(round(x_um / dbu))


def _pt(x_um, y_um, dbu=0.001):
    return pya.Point(_u(x_um, dbu), _u(y_um, dbu))


def _arc_points(cx, cy, r, angle_start_deg, angle_end_deg, n, dbu=0.001):
    """
    Return a list of pya.Point along a clockwise arc from angle_start to
    angle_end (standard math convention: 0°=+X, 90°=+Y).
    n = number of segments (n+1 points).
    """
    a0 = math.radians(angle_start_deg)
    a1 = math.radians(angle_end_deg)
    pts = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append(pya.Point(_u(cx + r * math.cos(a), dbu),
                              _u(cy + r * math.sin(a), dbu)))
    return pts


def _path_from_pts(pts, width_um, dbu=0.001):
    w    = _u(width_um, dbu)
    half = w // 2
    return pya.Path(pts, w, half, half)


# ---------------------------------------------------------------------------
#  Draw a single straight channel segment
# ---------------------------------------------------------------------------

def _draw_straight(cell, layer_idx, x1, y1, x2, y2, ch_w, dbu=0.001):
    pts = [_pt(x1, y1, dbu), _pt(x2, y2, dbu)]
    cell.shapes(layer_idx).insert(_path_from_pts(pts, ch_w, dbu))


# ---------------------------------------------------------------------------
#  Draw a U-turn for one channel (180° arc)
# ---------------------------------------------------------------------------

def _draw_arc_channel(cell, layer_idx, cx, cy, r, angle_start, angle_end,
                      ch_w, n_arc, dbu=0.001):
    pts = _arc_points(cx, cy, r, angle_start, angle_end, n_arc, dbu)
    cell.shapes(layer_idx).insert(_path_from_pts(pts, ch_w, dbu))


# ---------------------------------------------------------------------------
#  Public: draw complete dual serpentine on a KLayout cell
# ---------------------------------------------------------------------------

def draw_serpentine_channels(cell, layer_idx, rows, turns, ch_w,
                              r_in, r_out, c2c, x_left, x_right, n_arc=64):
    """
    Draw channels A and B (straight rows + U-turn arcs) onto `cell`.

    Arc sweep convention for U-turns:
      - Right turn: sweeps from 90° (top) clockwise to -90° (bottom),
        i.e. the arc goes through 0° (rightmost point).
      - Left turn: sweeps from 90° (top) counter-clockwise to -90° (bottom),
        i.e. the arc goes through 180° (leftmost point).
    """
    dbu = cell.layout().dbu

    # Straight rows
    for row in rows:
        for y_ch in (row["y_a"], row["y_b"]):
            _draw_straight(cell, layer_idx,
                           row["x_start"], y_ch,
                           row["x_end"],   y_ch,
                           ch_w, dbu)

    # U-turn arcs
    for t in turns:
        cx, cy = t["x_tc"], t["y_tc"]
        r_a, r_b = t["r_a"], t["r_b"]

        if t["side"] == "right":
            # Incoming rows going right → arc sweeps CW from 90° to -90° (via 0°)
            a_start, a_end = 90.0, -90.0
        else:
            # Incoming rows going left → arc sweeps CCW from 90° to -90° (via 180°)
            a_start, a_end = 90.0, 270.0     # = -90° via 180°

        _draw_arc_channel(cell, layer_idx, cx, cy, r_a, a_start, a_end, ch_w, n_arc, dbu)
        _draw_arc_channel(cell, layer_idx, cx, cy, r_b, a_start, a_end, ch_w, n_arc, dbu)
