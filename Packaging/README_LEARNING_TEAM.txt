PRODOCS CITATION LEARNING
=========================
Learns the form layouts and the positions of the printed rules and check boxes from the images.
No OCR is run. Images are only read, never changed. Everything stays on this PC (the program has no network code).

BEFORE YOU START
1. Double-click Start_Citation_Learning.bat (first start takes about 30 seconds).
2. Images folder: the folder that holds the batch folders of the week (one sub-folder per batch, with the TIFF images).
     Default:  C:\Citations_new\Learning\Print\Images
3. Output folder: where the result is saved.
     Default:  C:\Citations_new\Learning\Learned

USING IT
1. Press "Start learning". The progress bar shows the image being read (about 0.3 seconds per image).
2. When it is done the table lists one row per layout found: how many images, which batches, DPI, number of rules and
   check boxes, and how much the scans shift from page to page.
3. Review column: "New" (orange) = a layout that the earlier learned file did not have. Look at it before the weekly
   rebuild. "Known" = the earlier file already had this layout.
4. Two files are saved in the Output folder:
     learned_layouts.json            the learned layouts and positions (the OCR program reads this when it is rebuilt)
     learning_report_<time>.txt      the same table as text, and the images that could not be used
   The earlier learned_layouts.json is kept as learned_layouts_<time>.bak.json, so a bad week can be undone.
5. "Stop" ends a run and saves nothing. "Open output folder" opens the Output folder.

WEEKLY ROUTINE
  Run this program on the week's images, check the "New" layouts, then ask the developer to rebuild the OCR program with
  the new learned_layouts.json.

WHAT IT DOES NOT DO
  It does not change the OCR by itself, does not learn written values or codes, and does not name the fields of a new
  layout. A new form still needs the developer.
