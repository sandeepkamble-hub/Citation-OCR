# Prodocs Citation OCR --- Speed, Hardware and Accuracy (project context file)

Written 2026-12-09. Same purpose as CLAUDE.md: a short context file for the next session. It records measurements,
recommendations and open decisions. It changes no approved rule. Details and tables: `Speed_Hardware_Accuracy_Analysis.docx` / `.pdf`.

## Workload target
- 3,500 images per day. 8 h day = 8.2 s per image (437/h). 10 h = 10.3 s. 24 h = 24.7 s.
- Today about 28 s per printed image (range 18-36 s, measured) = about 27 h for 3,500. One PC cannot do it.

## Current environment (verified 2026-12-09)
- PC: Intel Core i3-2120 (2011, 2 cores/4 threads, no AVX2), 15.9 GB RAM, Intel HD Graphics (no discrete GPU), SATA SSD, Windows 11 Pro, ~107 GB free on C:.
- Software: Python 3.13 (.venv), RapidOCR 3.10.0 + ONNX Runtime 1.32 (CPU), OpenCV 4.14 headless, NumPy 2.3.5, Pillow 13.0,
  openpyxl 3.1.5, PyTorch 2.15 CPU + Transformers 5.27 + sentencepiece (handwriting only, NOT packaged), PyInstaller 6.22, pytest 9.2.
- Apps (tkinter, PyInstaller `--onedir --windowed`): Citation_OCR, Citation_QC, Citation_Accuracy.
  **Build output folder (owner instruction 2026-12-09): `C:\Citations_new\EXE\<AppName>\`**, e.g. `C:\Citations_new\EXE\Citation_OCR`. Build scripts: `Packaging\build_exe.ps1`, `build_qc_exe.ps1`, `build_accuracy_exe.ps1`.
  The OCR exe excludes torch/transformers (would add ~500 MB) and bundles `valid_codes.json`.

## Measured time split (one image, models loaded, quiet PC)
| Step | CHP 300 DPI | Montebello 500 DPI (left part) | LAPD 500 DPI |
|---|---|---|---|
| Load TIFF | 0.37 | 0.58 | 0.57 |
| Detection | 4.7 | 2.2 | 3.2 |
| Recognition | 15.0 | 15.6 | 31.8 |
| Rules/extraction | 0.17 | 0.44 | 0.87 |
| Total | ~20 | ~18 | ~36 |
- Recognition is 75-90% of the time (~0.11-0.17 s per text line). Lines on page: 99-186.
- CHP pages: avg 139 lines, only 78 (56%) inside the form section.
- Two processes at once on this 2-core PC: 30 s each instead of 18 s; throughput gain only 1.2x.
- Handwriting step (TrOCR small, CPU) adds ~25-90 s per image (~55 s average).

## Recommendation (summary)
1. Software, no cost, ~2x: recognise only needed lines (keep the bottom citation-number area), prefetch next TIFF, parallel workers; re-test accuracy on all layouts.
2. Production hardware (estimate ~10-20x vs today; confirm with a 100-image trial first): 12-16 core modern CPU, 32 GB RAM, 1 TB NVMe, 6-10 parallel workers.
3. GPU (NVIDIA RTX 4060/4070 class, 8-12 GB) only if handwritten share is large or volume grows; needed for practical handwriting and for training on QC data.
4. Ladder: 3x (~10 s) software only; 6x (~5 s) software + modern 6-8 core PC; 10x (~2.8 s) software + 12-16 core workstation (recommended); 50x (~0.6 s) + GPU or two workstations.
5. Hardware gains are ESTIMATES (public CPU benchmark ratios + measurements here). Benchmark before buying (project rule).

## Accuracy status (do not claim more than this)
- CHP (2516SC, 100 images): 99.1% avg vs QC and 98.1% vs Final output (18 fields), by replay of saved OCR; 8-image real run 145/147 fields equal to QC. Weakest: Model 82% vs Final (client uses 3-letter model codes), Height/Race 95%.
- Montebello: 63% -> 72% vs Final in an earlier 5-image trial, before checkbox and code conversion; must be re-measured. LAPD: not measured. Handwriting: ~26% exact on a small hand-checked sample (not ground truth).
- Fixes done 2026-12-09: CHP caption restore from layout (`chp_layout.py`), Commercial Y/N boxes (`checkbox.py`: Y checked and N not -> Y, else blank), valid-code conversion (`code_lists.py`, unknown -> blank), page split for two-part pages, accent/digit fixes.
- Open: Height crop re-read, Model code rule, AM/PM boxes, Montebello/LAPD layout steps, handwriting.

## Rules that stay in force
- Local processing only; no cloud OCR/AI/GPU rental; no use of server 172.20.1.152 except the Quality Check folder (\\172.20.1.152\Citation_OCR_Process\Quality Check), read only by the Accuracy exe; app blocks network while reading.
- No new package (onnxruntime-gpu, OpenVINO, etc.) without owner approval. No rule change without owner approval.
- Learning Application (planned, not built): learns layouts and positions from images with NO OCR; no written-to-code mappings (owner decision); weekly rebuild with learned layouts. Prototype: `Source_Code/layout_learning/layout_learner.py`.

## Open decisions for the owner
- Share of handwritten images in the 3,500/day? (decides GPU)
- Borrow/rent a modern workstation for a 100-image trial?
- 8-hour window or overnight allowed?
- Approve software speed changes (with accuracy re-testing)?
- Approve a rule for 3-letter Model codes from the Final output?

## Update 2026-12-14 (document reissued; no cost column any more - owner instruction)
- Measured with the rebuilt exe (this PC, one worker, quiet): 2516SC 11.3 s/image (101 images, 19.0 min); 2506SC double-side 11.1 s/image (18.7 min). Was ~28 s on 2026-12-09 (about 2.5x faster, software only). 3,500 images = ~10.8 h: 12-hour day met, 8-hour not.
- Remaining speed needs hardware (option B estimate 1-2 s/image) - still estimates, benchmark first. Workers: 1 on this 2-core PC, ~half the threads on bigger CPUs.
- Accuracy vs Final output: 2506SC (double-side, exe run) all fields 95-100%, 99.05% over 19 fields (Model 98, Year 95, Class 97, Hair/Date 98); 2516SC 98.9% (Model 82, Make 97). LAPD and handwriting not re-measured.
- Do not put prices or a cost column in this document.
