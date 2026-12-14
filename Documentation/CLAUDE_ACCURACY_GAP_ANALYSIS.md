# Prodocs Citation OCR --- Accuracy Gap Analysis (project context file)

Written 2026-12-10. Same purpose as CLAUDE.md: a short context file for the next session. It records measurements,
fixes and open decisions. It changes no approved rule. Details and tables:
`Accuracy_Gap_Analysis_Recommendations_20261210.docx` / `.pdf`. Follows `CLAUDE_SPEED_HARDWARE_ANALYSIS.md`.

## Inputs
- `C:\Citations_new\Quality Gap`: owner's OCR CSV `20261207_2516SC.csv`, Final output `2516SC.txt`, the 101 TIFFs.
- Compared with `accuracy_core.read_final` / `final_compare_value` (Final layout positions); 100 images, 19 fields.
  Traffic/NonTraffic are not in the Final output. Ethnicity and Class are blank in all 100 Final rows (100% = blank vs blank).

## Before the fixes: 36 wrong of 1,900 (98.1%)
- Model 82% (18): read correctly, lost in code conversion: Masters typos `TACOIMA (TRUCK0`=TAC, `CAROLLA`=COA (4);
  number models UX200->200, CLA250->250, IS300/300 SER->300, 3301->330 (7); not in list, keyers type general code
  CANYON->PK, VNL->TR, FLEX/UTILITY->UTI, COUNTRY->MIN (5); OUTBACK->SPT, CARAVAN->CVN (app gave CRV) (2).
- Race 94% (6): scan specks beside the letter ('B.', '7', 'F.H', letter not detected) (4); wrong neighbour 'Reg. Exp.',
  misread caption 'Ethnicily' (2).
- Height 95% (5): RapidOCR line-orientation (use_cls) turned short lines over: 5'06" -> '90.9' (4); Eyes value taken (1).
- Make 96% (4): NISS -> 'SSIN' (flip) (1); MERC ambiguous MERCB/MERCU, keyers use MERCU (2); FRHT not in list (1).
- Color 98% (2): speck 'T:' taken; line below taken. Eyes 99% (1): '8RN'.

## Fixes (owner approved 2026-12-10), verified
1. `engine.py`: `use_cls` False and no `cls_and_rotate` call (RapidOCR's cls_and_rotate ignores use_cls).
2. `extractor.py`: Race text stripped of `.,:;'`_-` before the rule.
3. `cell_reread.py` (new) + `run_batch.reread_blank_boxes`: blank field with caption found -> box from caption left to
   next caption on the row, down to the next text row (max 1.3 line heights); keep marks 0.4-1.5 line heights high and
   >= 0.8 of the tallest mark; read with `OcrEngine.recognize`. Only blank fields; never changes a read value.
4. `code_lists.py`: Hair/Eyes/Color 8->B, 0->O before look-up.
- Real run `Testing\App_Test_Output\run_20261210_203630`: 101 images, 0 failed, checks passed; **21 wrong of 1,900
  (98.9%)**; Height/Race/Color/Eyes 100%, Make 97%, Model 82%; no field worse. 102 tests pass. Exe rebuilt.
- Speed of that run (17.7 s/image) is not valid: the exe build ran at the same time. Owner's earlier exe run: 11.4 s/image.

## Open decisions for the owner
- Number models keep only the number? General codes PK/TR/UTI/MIN when not in list? Treat TACOMA/COROLLA as correct
  (Masters not changed)? Add MERC->MERCU, FRHT->FREIGHT, OUTBACK->SPT, CARAVAN->CVN? (would cover all 21 on 2516SC, estimate)
- Correct Masters.xlsx at the source?
- Next measurements: 2506SC, 2507SC, 2511SC, 2514SC Final outputs; Montebello/LAPD; clean speed run of the new exe.
