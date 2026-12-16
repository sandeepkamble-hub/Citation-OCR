PRODOCS CITATION OCR  -  Prodocs Solutions Limited
==================================================
Install
1. Copy this whole folder (Citation_OCR) to the PC, for example to C:\Citation_OCR. Keep ALL files together:
   Citation_OCR.exe, the _internal folder, Start_Citation_OCR.bat and this file.
   If you received it as a zip: right-click the zip > Properties > tick "Unblock" > OK, then Extract All.
   Do not run the program from inside the zip.
2. Start it with Start_Citation_OCR.bat (double-click). It removes the Windows "downloaded file" block and starts
   the program (about 30 seconds the first time). After that you can also double-click Citation_OCR.exe.
   Needs Windows 10 or 11 (64-bit).

Use
3. Input folder (starts as C:\Citations_new\Images): press Browse and choose EITHER a batch folder (it holds the TIFF images; its name is the batch number)
   OR a folder that holds several batch folders (1, 2, 3 ...). In that case every batch folder inside is read, one
   after the other (folder 1 is finished before folder 2 starts).
   The batch header image 00000000.tif is not read: it only gets a row with the batch and image number.
   All data in the CSV is in capital letters.
4. Output folder (starts as C:\Citations_new\OCR Output): press Browse only to change it.
   The CSV is saved in OCR Output\<today's date>\Phase 1\<BatchName>_Phase 1.csv (the time report is saved beside it).
5. Press Start (the blue button between the folder boxes and the batch counts) and keep the window open. Expect roughly 15-30 seconds per image (the first one is slower while the
   models load). The tiles, bar and table show progress; "Need a look" counts images with a warning.
6. The CSV is saved in a folder named with the date:  <output folder>\<today's date>\<BatchName>.csv (the date folder is created if missing)
   One row per TIFF, in serial order (SAMPLE_1_1, SAMPLE_1_2, ... SAMPLE_1_10).
   Use "Open output folder" in the window to go there.
   When all batches are finished, a time report (one line per batch: images, start, finish, minutes; then a summary: total images, total time and average time per image) is saved in the
   same dated folder as OCR_Time_Report_<time>.csv. Press "Download time report" to save a copy where you want.

Notes
- Everything runs on your PC. No internet is used and nothing is uploaded. The images are never changed.
- An existing CSV with the same batch name on the same date is never overwritten. Move or rename it, then run again.
- Troubleshooting details are saved in the Logs folder next to the Output folder ("Open logs folder" in the window).
  If the program crashes, see crash_log.txt in the program folder.
- The CSV and the Logs folder contain personal information. Keep them on company PCs only.
- Commercial is read from its Y / N check boxes on the CHP form: only Y checked -> Y; N checked, both checked or
  none checked -> N (blank only when the form has no such boxes). Traffic and NonTraffic are left blank. Date of Violation is 999999 when not found.
- Hair, Eyes, Make, Model, Body Style and Color are written as the valid codes of C:\Citations_new\Valid Code list\Masters.xlsx
  (Brown = BRO, 4 Door = 4D). A value that is not in the list and is not a known spelling variant is left blank.
- Pages with the form on the left and pictures on the right: only the left part is read.
- "Refresh" clears the table, counts and log of the previous run.
- If antivirus blocks or removes a file, ask IT to allow this folder.
