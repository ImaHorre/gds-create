# Validation Report — dual_serpentine_diffusion

## Channel Lengths
| Channel | Serpentine only | + Stubs | Target |
|---------|----------------|---------|--------|
| A       | 468.3 mm | 517.3 mm | ~500 mm |
| B       | 449.4 mm | 478.4 mm | ~500 mm |

## DRC Results

| Check | Result | Detail |
|-------|--------|--------|
| Min main channel width ≥ 20 µm | PASS | 2000 µm |
| Microchannel inlet width ≥ 5 µm | PASS | 8 µm |
| Chip bounds (500 µm margin) | PASS | L:2000 R:84000 T:88000 B:40000 µm |
| Port clearance | WARN | all ports at x=0 |
| Microchannel pitch > outlet width | PASS | pitch=60 µm, outlet=30 µm |
| Channel length symmetry (< 50 mm Δ) | PASS | Δ=38.8 mm |

## Warnings

- Port inlet_a: x=0 µm closer than 3×radius from chip edge
- Port inlet_b: x=0 µm closer than 3×radius from chip edge
- Port outlet_b: x=0 µm closer than 3×radius from chip edge
- Port outlet_a: x=0 µm closer than 3×radius from chip edge