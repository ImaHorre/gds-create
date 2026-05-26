# Dual Serpentine Diffusion Device

Two parallel serpentine channels (A and B) bridged by a dense tapered microchannel array.

## Device description

| Parameter | Value |
|---|---|
| Chip footprint | 100 × 100 mm |
| Channel width (A, B) | 2,000 µm |
| Edge-to-edge gap A↔B | 4,000 µm (constant, including curves) |
| Serpentine rows | 6 × 66 mm horizontal rows |
| Turn radii | R_inner = 1,000 µm · R_outer = 7,000 µm (concentric) |
| Approx. channel length | A ≈ 51.7 cm · B ≈ 47.8 cm (incl. port stubs) |
| Microchannel pitch | 60 µm |
| Microchannel inlet width | 8 µm (A side) |
| Microchannel outlet width | 30 µm (B side) |
| Microchannel taper | 8 µm for 90 % → linear over 5 % → 30 µm for 5 % |

## Layer table

| GDS Layer | Name | Purpose |
|---|---|---|
| 1 | main_channels | Channel A, channel B, port circles, port stubs |
| 2 | microchannels | Tapered A→B bridge channels |
| 99 | outline | Chip boundary |

## Port table (all at x = 0)

| Port ID | Label | x (µm) | y (µm) | Diameter (µm) |
|---|---|---|---|---|
| inlet_a | IN_A | 0 | 100,000 | 4,000 |
| inlet_b | IN_B | 0 | 75,000 | 4,000 |
| outlet_b | OUT_B | 0 | 50,000 | 4,000 |
| outlet_a | OUT_A | 0 | 25,000 | 4,000 |

## How to run

```bash
pip install -r requirements.txt
python scripts/generate_layout.py
```

Output files appear in `output/`:
- `design.gds` — full mask layout
- `preview.png` — raster preview
- `validation_report.md` — DRC results and channel length summary

## How to open in KLayout

```
klayout output/design.gds
```

Layer colours are defined in the spec; assign them in KLayout's layer panel if needed:
- Layer 1 (main_channels): blue `#4488ff`
- Layer 2 (microchannels): orange `#ff8844`
- Layer 99 (outline): grey `#888888`

## Microchannel extension parameter

To extend microchannels into the main channels (for lithographic alignment),
edit `design/spec.yaml` under `microchannels_main`:

```yaml
extend_into_a: 500   # µm extension into channel A interior
extend_into_b: 500   # µm extension into channel B interior
```

Then re-run `generate_layout.py`. Extensions are drawn on Layer 2 only.

## Design notes

- Channels A and B swap upper/lower order at each U-turn (unavoidable with
  concentric arcs maintaining constant gap). The edge-to-edge gap is always 4,000 µm.
- With 6 rows there are 3 right + 2 left turns, making channel A slightly
  longer than B (A is the outer arc more often). See validation report for
  exact lengths.
- Port circles (radius 2,000 µm) at x = 0 are connected to the serpentine
  endpoints (at x = 10,000 µm) via L-shaped 2,000 µm-wide stub channels.
- Microchannels in U-turns are radially oriented (like spokes) at the same
  60 µm arc-length pitch as in the straight sections.
