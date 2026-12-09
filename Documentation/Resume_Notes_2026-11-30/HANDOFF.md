# Resume notes: Phase 1 document-type inventory (updated 2026-12-02)

This note replaces the version written on 2026-11-30. That version is kept in
`Documentation\doc_backup_20261202_164713_before_sample_groups_docs\HANDOFF.md`.

## To resume, paste this to Claude Code

> Read `CLAUDE.md` and `Documentation\Resume_Notes_2026-11-30\HANDOFF.md`.
> Do not run or modify anything until I approve.

## Where we are

The Phase 1 **sample-wise document-type inventory is complete and validated**.
The owner tested the classification window and approved the result on 2026-12-02.

- 110 TIFFs = 11 samples x 10 images (`SAMPLE_<n>_<1-10>.TIF`). Image 1 of each sample is its
  representative; the other nine inherit its answers unless flagged.
- All 11 representatives are classified with all 21 fields: every one is **Notice** and
  **Confirmed**. Samples 2 and 4 were first Uncertain; the owner confirmed them with evidence
  later on 2026-12-02 (checker re-run: COMPLETE, 11 Confirmed examined images cover all 110).
- 99 members inherited (all recorded as looked at); 0 flagged; 0 examined separately.
- Read-only validation on 2026-12-02: structure PASS, window behaviour PASS, checker COMPLETE,
  110 TIFF fingerprints unchanged, archive intact.

## Where things are (`Testing\Phase1_Inventory`)

| What | Where |
|---|---|
| Scripts and README | `1_Create_Image_List.ps1`, `1b_Create_Sample_Groups.ps1`, `2_Classify_Images.ps1`, `3_Check_Inventory.ps1`, `Inventory.Common.ps1`, `README.md` |
| Data | `image_inventory.csv`, `image_fields.csv`, `sample_groups.csv`, `group_review.csv` |
| Archive of the earlier classifications (5 images) | `archive_before_sample_groups_20261202_152039\` (two verified copies) |
| Earlier 128-image list | `image_inventory_old_128.csv` and `.bak` |
| Script backups | `script_backup_20261130_210430`, `script_backup_20261201_180110_stage2`, `script_backup_20261202_152039_before_sample_groups` |
| Document backups taken before the 2026-12-02 documentation update | `Documentation\doc_backup_20261202_164713_before_sample_groups_docs\` |

Commands: classify with `2_Classify_Images.ps1`, check with `3_Check_Inventory.ps1`
(see the README for the exact PowerShell lines).

## Owner decisions made (2026-12-02)

1. Samples 2 and 4: confirmed with evidence in the window.
2. Race stays Undetermined for samples 8-11. Ethnicity is recorded as Undetermined for all
   samples and stays as recorded unless the owner changes it.

No open Phase 1 inventory decisions remain.

## What has NOT been done

- No OCR packages installed, no virtual environment, no OCR or extraction code.
- No engine selection. No hardware recommendation.

## Next steps (each needs the owner's approval first)

1. Owner confirms the Phase 1 inventory is final.
2. Propose (not start) the ground-truth sheet plan and the isolated Python environment and
   package list.

## Rules to keep

- Inherited answers are for the inventory only. OCR processes every TIFF independently and every
  TIFF keeps its own ImageNumber and CSV row (23 columns, unchanged).
- Never modify the original TIFFs. Back up and verify before replacing anything. Archive, do not
  delete.
- Show the plan and wait for explicit approval before running scripts or changing files.

## Obsolete files in this folder

`build_candidates.ps1.txt` and `test_candidates.ps1.txt` belong to the superseded Stage 1 plan.
They are no longer needed and are kept only for the record.
