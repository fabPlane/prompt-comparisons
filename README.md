# fabPlane Prompt Comparisons

Running published community PCB prompts in **fabPlane** and comparing the outputs against the authors' original runs using their own independent checkers.

All designs here are **untested prototypes**. Every measurement comes from the delivered KiCad, Gerber, and drill files—none of the boards have been fabricated or tested on hardware.

## Runs

| Prompt | Original author & repo | Date | Model | Board | Runtime | Est. Cost | Parts | Nets | Vias | Opens / Shorts | JLCPCB limits not met |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| [USB-C to M.2 NVMe](nvme/) | Michael W. ([@Michaelskywal](https://x.com/Michaelskywal)) · [mgwalkerjr95/ai-pcb-layout-boards](https://github.com/mgwalkerjr95/ai-pcb-layout-boards/tree/main/nvme/prompt-start) | 2026-12-17 | GPT-6.3 Astra (High) | 110 × 28 mm · 4L | 22.8 min | $8.07 | 56 | — | 201 | 0 / 0 | 0 |
| [USB-C PD Hub](pd-hub/) | Michael W. ([@Michaelskywal](https://x.com/Michaelskywal)) · [mgwalkerjr95/ai-pcb-layout-boards](https://github.com/mgwalkerjr95/ai-pcb-layout-boards/tree/main/pd-hub) | 2026-12-18 | GPT-6.3 Astra (High) | 100 × 80 mm · 4L | 26.3 min | $8.60 | 290 | 284 | 822 | 0 / 0 | 3 |

Token costs use the same list pricing as the original runs ($8/M uncached input, $0.40/M cached input, $40/M output), excluding the short project-setup turn.

## Repository layout

- `<prompt>/prompt.txt` — exact prompt run in fabPlane (only the tool name changed to `fabPlane`)
- `<prompt>/design/` — KiCad schematic, PCB, local libraries, Gerbers/drills, BOM, and agent reports
- `<prompt>/verification/` — independent Gerber checker manifest, netlist, and JSON results
- `<prompt>/media/` — timelapse video, numbers comparison video, and board previews
- `scripts/` — reusable PCB snapshot recorder and video renderers
