# Resume notes: Phase 1 document-type inventory (saved 2026-11-30)

## To resume, paste this to Claude Code

> Read `CLAUDE.md` and `Documentation\Resume_Notes_2026-11-30\HANDOFF.md`.
> Do not run or modify anything until I approve.

## Where we stopped

- Stage 1 (build and test drafts in a temporary folder) was approved, and the two temporary
  scripts were then corrected. **Neither script has ever been run.**
- The corrected versions were re-inspected. Waiting for the owner to reply **"approve run"**.
- Stage 2 (replace project files) needs a separate approval.

## Current project state

- The tools are **half-updated**. Do not use them until Stage 1 and Stage 2 are complete.
  - `3_Check_Inventory.ps1` stops with an error at Section 5.
  - `2_Classify_Images.ps1` has the new 21-field checklist (untested by hand) and still holds
    the unused manual field table code.
  - `README.md` is still the first version.
- `image_inventory.csv`: 110 rows; 4 classified (`SAMPLE_1_1` to `SAMPLE_1_4`: Notice,
  Uncertain, Partial), 106 Not reviewed.
  SHA-256 `6F2B1D6690684BEEEC16E0B258ABA03CA36EE3C8970C1D46BB1E1B84BF952FC0`
- Backup of that inventory: `image_inventory_backup_20261130_205731.csv`
- Script backup: `Testing\Phase1_Inventory\script_backup_20261130_210430`
  (holds the same half-updated versions; the versions before the checklist revision were not saved)
- `image_fields.csv` does not exist yet.
- All 110 TIFFs matched their step 1 fingerprints (`SHA256` column of the inventory).
- Earlier 128-image list kept as `image_inventory_old_128.csv`.

## Saved draft scripts

`build_candidates.ps1.txt` and `test_candidates.ps1.txt` are in this folder. They end in `.txt`
so they cannot be run by accident. To use them: copy both into a **temporary folder outside the
project**, remove `.txt`, and run from there. They write next to their own location, so they
must not be run from inside the project.

Run order (only after "approve run", with the classification window closed):

1. `build_candidates.ps1`
2. Only if it succeeds: `test_candidates.ps1 -Stage <path written in latest_staging.txt>`
   (PowerShell with `-STA`)
3. Report results and stop.

Stage 2 plan: proceed only if all tests passed and fingerprints match; make a new verified
backup; replace only `2_Classify_Images.ps1`, `3_Check_Inventory.ps1` and `README.md`; verify;
on any failure restore those three from the new backup. CSVs and TIFFs are not touched.

## Decisions confirmed by the owner

- CSV output folder: `Output\Batch_CSV`. The blueprint still shows `Output\`; editing it is
  not yet approved.
- Sample batch is 110 images (18 removed on purpose). `CLAUDE.md` is updated.
- File-name groups almost match Excel Sample1 to Sample11. Do not classify from file names.
- Classify every image individually from visible evidence. No bulk or assumed answers.
  Unreviewed images stay "Not reviewed"; saved classifications must be preserved.
- Record all 21 fields per image (Present, Absent, Undetermined). Most captions are usually
  present; use the Excel file in `Requirements` when unsure.
- Report Confirmed and Uncertain document types completely separately. Uncertain ones must not
  establish field applicability.
- Every TIFF gets one row in the batch CSV, whatever its document type.
