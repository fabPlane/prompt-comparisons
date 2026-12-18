# USB-C to M.2 NVMe (fabPlane)

- **Prompt author:** Michael W. ([@Michaelskywal](https://x.com/Michaelskywal))
- **Original repo:** [mgwalkerjr95/ai-pcb-layout-boards (`nvme/prompt-start`)](https://github.com/mgwalkerjr95/ai-pcb-layout-boards/tree/main/nvme/prompt-start)
- **Date:** 2026-12-17
- **Model:** GPT-6.3 Astra (High reasoning)
- **Runtime:** 22m 50s (22.84 min)
- **Estimated token cost:** $8.07 (12,357,237 input · 12,173,558 cached · 43,237 output)
- **Board:** 110 × 28 mm, 4 layers (JMS583 bridge, TPS563201 3.3 V buck, M.2 2280 socket)
- **Status:** Untested prototype

## Independent Gerber check

Scored with [Michael W.'s Gerber checker](https://github.com/mgwalkerjr95/ai-pcb-layout-boards/tree/main/nvme/prompt-start):

| Metric | tscircuit (manual) | KiCad | fabPlane |
|---|---:|---:|---:|
| Runtime | 31.7 min | 24.6 min | 22.8 min |
| Est. token cost | $11.51 | $8.53 | $8.07 |
| Parts | 55 | 58 | 56 |
| Vias | 136 | 199 | 201 |
| Opens / Shorts | 0 / 0 | 0 / 0 | 0 / 0 |
| Failed JLCPCB limits | 5 | 1 | 0 |
| Vias centered in SMD pads | 0 | 89 | 0 |
| Worst USB 10 Gb/s pair diff | 0.099 mm | 0.249 mm | 0.064 mm |
| Worst PCIe pair diff | 0.099 mm | 0.041 mm | 0.140 mm |

## Files

- [Prompt](prompt.txt)
- [Timelapse video](media/fabplane-nvme.mp4) · [Preview](media/preview.png)
- [KiCad project](design/board.kicad_pro) · [Schematic PDF](design/exports/schematic.pdf) · [BOM](design/exports/BOM.csv)
- [Independent Gerber check JSON](verification/result.json)
