# USB-C PD Hub (fabPlane)

- **Prompt author:** Michael W. ([@Michaelskywal](https://x.com/Michaelskywal))
- **Original repo:** [mgwalkerjr95/ai-pcb-layout-boards (`pd-hub`)](https://github.com/mgwalkerjr95/ai-pcb-layout-boards/tree/main/pd-hub)
- **Date:** 2026-12-18
- **Model:** GPT-6.3 Astra (High reasoning)
- **Runtime:** 26m 18s (26.3 min)
- **Estimated token cost:** $8.60 (14,080,254 input · 13,923,756 cached · 44,536 output)
- **Board:** 100 × 80 mm, 4 layers, JLC04161H-7628 stackup (2× USB5744, GL3224, STM32G0B1, 2× TPS55289, 2× HD3SS3212, HD3SS3220, LMR51450)
- **Status:** Untested prototype (agent review flagged *Hold fabrication* pending SuperSpeed rework, thermal/power validation, and custom footprint audit)

## Independent Gerber & layout measurements

Scored with [Michael W.'s `pd-hub` Gerber checker](https://github.com/mgwalkerjr95/ai-pcb-layout-boards/tree/main/pd-hub):

| Metric | tscircuit (Freerouting) | KiCad | fabPlane |
|---|---:|---:|---:|
| Runtime | 44.9 min | 35.4 min | 26.3 min |
| Est. token cost | $19.31 | $13.19 | $8.60 |
| Parts (total) | 310 | 305 | 290 |
| Nets | 249 | 235 | 284 |
| Total vias | 635 | 841 | 822 |
| Ground vias | 7 | 297 | 255 |
| Via drill size | 0.20 mm | 0.15 mm | 0.20 mm |
| Opens / Shorts | 0 / 0 | 0 / 0 | 0 / 0 |
| JLCPCB limits not met | 0 | 2 | 3 |
| 45 W 100 nF in/out caps | Fitted | Left out | Left out |
| Cap GND → nearest GND via (median) | 14.7 mm | 0.05 mm | 0.05 mm |
| Hub cap → supply pin (median) | 2.94 mm | 1.45 mm | 2.11 mm |
| 5 Gb/s pair diff, end-to-end (worst) | 5.24 mm | 0.56 mm | 6.02 mm |

The 3 independent JLCPCB geometry misses on fabPlane:
1. `smd_pad_to_pad`: `0.145 mm` vs `0.15 mm` limit (6 pairs on custom `RYQ21` TPS55289 footprints `U11`/`U12`)
2. `hole_wall_to_other_copper.component_outer`: `0.26 mm` vs `0.28 mm` limit (2 USB-C shield holes)
3. `hole_to_hole.pad_hole_involved`: `0.4482 mm` vs `0.45 mm` limit (3 USB-C NPTH alignment pegs next to shield PTH)

## Files

- [Prompt](prompt.txt)
- [Timelapse video](media/fabplane-pd-hub.mp4) · [Numbers video](media/pd-hub-numbers.mp4) · [3D preview](media/preview-3d.png)
- [KiCad project](design/board.kicad_pro) · [Schematic PDF](design/exports/schematic.pdf) · [BOM](design/exports/BOM.csv) · [Agent review](design/reports/review.md)
- [Independent Gerber check JSON](verification/gerber_check_fabplane.json)
