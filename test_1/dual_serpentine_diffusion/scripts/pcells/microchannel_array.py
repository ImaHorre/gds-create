"""
Microchannel array: tapered perpendicular channels bridging A and B.

Profile (origin at A-channel inner edge, pointing toward B):
  0 % → taper_start (90 %): width = inlet_width   (8 µm, narrow restriction)
  taper_start → taper_end  (5 %): linear taper 8 → 30 µm
  taper_end → 100 %        (5 %): width = outlet_width (30 µm)

Straight rows
-------------
Microchannels are placed at `pitch` intervals along the row X-axis.
Each channel is a polygon (not a path) to capture the varying width.
Orientation: vertical (+Y from B edge toward A edge when A is upper).

Curved U-turns
--------------
Microchannels are placed RADIALLY (spoke-like) at arc-length intervals
of `pitch` measured along the midpoint arc (radius = (r_a + r_b) / 2
from the turn centre, minus half a channel width on each side gives the
gap midline).  Each spoke polygon is a rotated version of the straight
profile, aligned with the local radial direction.

extend_into_a / extend_into_b
------------------------------
Adds extra length at the inlet (A side) and outlet (B side) of every
microchannel, keeping inlet_width / outlet_width constant in the
extensions.  Used for lithographic over-exposure compensation.
"""
import pya
import math


def _u(x_um, dbu):
    return int(round(x_um / dbu))


def _width_at_frac(frac, iw, ow, ts, te):
    """Return channel width at fractional position `frac` ∈ [0,1]."""
    if frac <= ts:
        return iw
    elif frac >= te:
        return ow
    t = (frac - ts) / (te - ts)
    return iw + t * (ow - iw)


def _tapered_polygon_pts(x0, y0, length, angle_rad,
                          iw, ow, ts, te, n_seg, dbu):
    """
    Build a tapered microchannel polygon in world coordinates.

    Parameters
    ----------
    x0, y0     : origin of the INLET tip (A-channel side).
    length     : total channel length in µm (including extensions).
    angle_rad  : angle (radians, standard math) pointing from inlet to outlet.
    iw, ow     : inlet / outlet widths in µm.
    ts, te     : taper start / end fractions.
    n_seg      : number of steps in the taper region.
    """
    dx = math.cos(angle_rad)
    dy = math.sin(angle_rad)
    # Perpendicular (left-hand side looking along direction)
    px = -dy
    py =  dx

    # Sample positions along the channel: key points + n_seg inside taper
    fracs = [0.0, ts]
    step  = (te - ts) / n_seg
    for i in range(1, n_seg):
        fracs.append(ts + i * step)
    fracs += [te, 1.0]

    left_pts  = []
    right_pts = []
    for frac in fracs:
        w    = _width_at_frac(frac, iw, ow, ts, te)
        cx   = x0 + frac * length * dx
        cy   = y0 + frac * length * dy
        half = w / 2.0
        left_pts.append(pya.Point(_u(cx + half * px, dbu),
                                   _u(cy + half * py, dbu)))
        right_pts.append(pya.Point(_u(cx - half * px, dbu),
                                    _u(cy - half * py, dbu)))

    return left_pts + list(reversed(right_pts))


def _insert_mc(cell, layer_idx, x0, y0, length, angle_rad,
               iw, ow, ts, te, n_seg, dbu):
    pts = _tapered_polygon_pts(x0, y0, length, angle_rad,
                                iw, ow, ts, te, n_seg, dbu)
    cell.shapes(layer_idx).insert(pya.Polygon(pts))


# ---------------------------------------------------------------------------
#  Straight-row microchannel placement
# ---------------------------------------------------------------------------

def _place_straight_row(cell, layer_idx, row, ch_w, c2c,
                         mc_inlet_w, mc_outlet_w, mc_length,
                         pitch, ts, te, ext_a, ext_b, n_seg, dbu):
    """
    Place microchannels along one straight row.

    Microchannels run in the Y direction.  Inlet at the A channel inner edge,
    outlet at the B channel inner edge.  A is whichever channel has higher y.
    """
    y_a, y_b = row["y_a"], row["y_b"]
    x_s, x_e = row["x_start"], row["x_end"]

    # Determine which channel is A (upper) and which is B (lower) this row
    if y_a >= y_b:
        y_upper = y_a    # A inner edge bottom = y_a - ch_w/2
        y_lower = y_b    # B inner edge top    = y_b + ch_w/2
        going_from_upper_to_lower = True   # A→B direction = −Y
    else:
        y_upper = y_b
        y_lower = y_a
        going_from_upper_to_lower = False  # A is lower, B upper, direction = +Y

    # Inlet tip (A side): just inside the A channel inner edge + ext_a extension
    y_inlet_tip  = (y_upper - ch_w / 2 + ext_a) if going_from_upper_to_lower \
                   else (y_lower + ch_w / 2 - ext_a)
    total_length = mc_length + ext_a + ext_b

    # Direction angle: -90° (pointing down) when A is upper, +90° when A is lower
    angle = math.radians(-90.0) if going_from_upper_to_lower else math.radians(90.0)

    # X range of the row (ensure x_s < x_e)
    x_min = min(x_s, x_e)
    x_max = max(x_s, x_e)

    # Place channels at pitch intervals, centred in the row
    n_ch = int((x_max - x_min) / pitch)
    x_offset = ((x_max - x_min) - n_ch * pitch) / 2.0
    for i in range(n_ch + 1):
        x_mc = x_min + x_offset + i * pitch
        if x_mc < x_min or x_mc > x_max:
            continue
        _insert_mc(cell, layer_idx, x_mc, y_inlet_tip, total_length, angle,
                   mc_inlet_w, mc_outlet_w, ts, te, n_seg, dbu)


# ---------------------------------------------------------------------------
#  Curved U-turn microchannel placement
# ---------------------------------------------------------------------------

def _place_turn(cell, layer_idx, turn, ch_w, c2c,
                mc_inlet_w, mc_outlet_w, mc_length,
                pitch, ts, te, ext_a, ext_b, n_seg, dbu):
    """
    Place microchannels radially in a U-turn arc.

    The midpoint arc (halfway between A and B edges) is used to compute
    arc-length positions at `pitch` intervals.  Each microchannel polygon
    is rotated to be radial (pointing from A edge toward B edge).
    """
    cx, cy  = turn["x_tc"], turn["y_tc"]
    r_a     = turn["r_a"]
    r_b     = turn["r_b"]
    a_outer = turn["a_is_outer"]

    # Radial extents (edge-to-edge gap)
    if a_outer:
        r_a_inner_edge = r_a - ch_w / 2       # A inner edge (facing B)
        r_b_outer_edge = r_b + ch_w / 2       # B outer edge (facing A)
    else:
        r_a_inner_edge = r_a + ch_w / 2       # A inner edge (facing B) — A is inner
        r_b_outer_edge = r_b - ch_w / 2       # B outer edge (facing A) — B is outer

    # Gap check (should equal ch_gap = mc_length)
    # r_mid for microchannel midpoint arc
    r_mid = (r_a_inner_edge + r_b_outer_edge) / 2.0

    # Arc sweep angles
    if turn["side"] == "right":
        ang_start = math.radians(90.0)
        ang_end   = math.radians(-90.0)
        clockwise = True
    else:
        ang_start = math.radians(90.0)
        ang_end   = math.radians(270.0)
        clockwise = False

    arc_length = abs(ang_end - ang_start) * r_mid
    n_mc = int(arc_length / pitch)
    if n_mc == 0:
        return

    for i in range(n_mc + 1):
        frac   = i / n_mc
        # Angle along arc
        if clockwise:
            angle_arc = ang_start + frac * (ang_end - ang_start)
        else:
            angle_arc = ang_start + frac * (ang_end - ang_start)

        # Radial direction: FROM turn-centre OUTWARD
        radial_out_x = math.cos(angle_arc)
        radial_out_y = math.sin(angle_arc)

        if a_outer:
            # A is outer → inlet is at larger r (outer edge)
            # Microchannel goes from A inner edge INWARD toward B outer edge
            # Direction from inlet tip to outlet tip = −radial (inward)
            r_inlet_tip = r_a_inner_edge + ext_a
            direction_angle = angle_arc + math.pi   # inward
        else:
            # A is inner → inlet is at smaller r
            # Microchannel goes from A inner edge OUTWARD toward B outer edge
            r_inlet_tip = r_a_inner_edge - ext_a
            direction_angle = angle_arc              # outward

        x0 = cx + r_inlet_tip * math.cos(angle_arc)
        y0 = cy + r_inlet_tip * math.sin(angle_arc)

        total_length = mc_length + ext_a + ext_b
        _insert_mc(cell, layer_idx, x0, y0, total_length, direction_angle,
                   mc_inlet_w, mc_outlet_w, ts, te, n_seg, dbu)


# ---------------------------------------------------------------------------
#  Public entry point
# ---------------------------------------------------------------------------

def draw_microchannel_array(cell, layer_idx,
                             rows, turns,
                             ch_w, c2c, r_in, r_out,
                             x_left, x_right,
                             mc_inlet_w, mc_outlet_w, mc_length,
                             pitch, taper_start, taper_end,
                             ext_a, ext_b, n_seg):
    dbu = cell.layout().dbu

    for row in rows:
        _place_straight_row(cell, layer_idx, row, ch_w, c2c,
                             mc_inlet_w, mc_outlet_w, mc_length,
                             pitch, taper_start, taper_end,
                             ext_a, ext_b, n_seg, dbu)

    for turn in turns:
        _place_turn(cell, layer_idx, turn, ch_w, c2c,
                    mc_inlet_w, mc_outlet_w, mc_length,
                    pitch, taper_start, taper_end,
                    ext_a, ext_b, n_seg, dbu)
