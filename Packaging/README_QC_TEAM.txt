PRODOCS CITATION QC  -  Prodocs Solutions Limited
==================================================
This program checks the OCR results against the images. It is separate from the OCR program.

Install
1. Copy this whole folder (Citation_QC) to the PC, for example to C:\Citation_QC. Keep all files together.
   If you received it as a zip: right-click the zip > Properties > tick "Unblock" > OK, then Extract All.
2. Double-click Start_Citation_QC.bat (it removes the Windows "downloaded file" block and starts the program).
   Afterwards you can also double-click Citation_QC.exe. Needs Windows 10 or 11 (64-bit).

Folders (fixed, on every PC)
- Images:        C:\Citations_new\Images\<BatchName>\*.TIF       (the TIFF images of each batch)
- OCR CSV files: C:\Citations_new\OCR Output\<date>\Phase 1\<BatchName>_Phase 1.csv   (found automatically; the newest date is used)
- QC results:    C:\Citations_new\QC Over\<today's date>\<BatchName>_QC_Over.csv   (the date folder is created if missing)

Open batches (the main page)
1. The list shows every batch with its OCR date and QC status (Not started / In progress / Done).
   You do not choose a CSV: it is found in OCR Output. Browse changes the images folder only if needed.
2. Select one or more batches (Ctrl or Shift + click, or "Select all ready") and press "Open for review".
   The batches are opened one after the other: after the last page of a batch is saved, the next selected batch
   opens by itself. "Next batch" (top bar) moves on earlier. You do not need to restart the program.
3. Batches without an OCR CSV or without images are shown in grey and cannot be opened.
4. The OCR CSV and the images are never changed.

The review screen
- Left: the image tree (pages grouped by sample). Click a page to open it. Hide or show it with the "Images" button
  or Ctrl+B. Marks: ✓ checked, ✎ corrected.
- Image (on the right): point at or click a field and a light blue box on the image shows where that value was read.
  Zoom with - / + / Fit / Width, Ctrl + mouse wheel, drag to move, Lens for a magnifier.
- Fields: the 21 fields. Type to correct a value: a corrected field turns DARK BLUE and shows "OCR read: ..."
  with the original. Click a field's tick to mark it as checked.
- "Side" / "Stacked" (button at the top, or F2) switches between fields-left-image-right and image-above-fields.
- Save button: saves your corrections and stays on the page.
- Ctrl+S, or "All checked, next": marks the page as checked, saves, and opens the next page.
  Page Down / Page Up move between pages without marking them checked.
- "Back to main page": saves, then returns to the list of batches.
- "Exit": saves and closes the program.

Result files (in the QC Over folder)
- <BatchName>_QC_Over.csv            the corrected CSV (same 23 columns, one row per image)
- <BatchName>_QC_Over_changes.csv    every corrected value: image, field, OCR value, QC value
- <BatchName>_QC_Over_progress.csv   which pages are checked
Open the same batch again and you continue where you stopped.

Notes
- Everything runs on your PC. Nothing is uploaded. The CSV and images contain personal information.
- The character analysis is a separate application and is not part of this program.
- If the program crashes, see qc_crash_log.txt in the program folder.
