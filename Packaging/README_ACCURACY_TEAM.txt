PRODOCS CITATION ACCURACY ANALYSIS
==================================
Shows how accurate the OCR was, by comparing the OCR CSV with the QC Over CSV of the same batch.
Everything stays on this PC. The CSV files and the images are only read, never changed.

BEFORE YOU START
1. Double-click Start_Citation_Accuracy.bat (first start takes about 30 seconds).
2. The files are found automatically:
     OCR CSV      C:\Citations_new\OCR Output\<date folder>\Phase 1\<Batch>_Phase 1.csv
     QC Over CSV  C:\Citations_new\QC Over\<date folder>\<Batch>_QC_Over.csv
     Images       C:\Citations_new\Images\<Batch>   (change with Browse if yours are elsewhere)

TWO WAYS TO COMPARE (choose one on the main page, above the batch list)
  1. Accuracy comparing to Final output
       The OCR CSV is compared with the Final output text file:  C:\Citations_new\Final Output\<batch>.txt
       The file name has no date: for batch 20261207_2506SC the file is 2506SC.txt.
       The file is fixed length with no header; every field is read from the column positions of the Excel sheet
       CITATION_NEW_OUTPUT_Position_Final_2021 / Output Layout (for example Hair = positions 0488-0490).
       Compared in upper case and cut to the width of the Final output field (Make 7, Model 3, Hair 3 ...).
       "No value" forms are treated as equal: date 999999 = blank, height / weight 000 = blank.
       Traffic and NonTraffic have no field to compare in the Final output, so they are left out of the figures.
       The batch header record (00000000) is not counted.
  2. Accuracy comparing to OCR QC'd data
       The OCR CSV is compared with the QC Over CSV (as described below).
Everything else (tabs, images, reports) works the same for both.

USING IT
1. The main page lists the batches. "Ready" means both CSV files exist. Select one or more and press
   "Show accuracy". Several batches are added together.
2. Tick "Count only the images the QC person marked as checked" if QC of the batch was not finished.
3. Accuracy tab: every field with its field accuracy and character accuracy, and the average of all fields.
   Fields below 90% (the target) are in red. "Where a value exists" leaves out images where the field is blank in
   both files.
4. Images tab: choose "All images" or "Only images with a change" (any value differs between the two CSVs).
   Click an image to see it on the right and, below the list, the OCR value and the QC value of every field
   (changed values in blue).
5. "Save accuracy report" writes the table to a CSV of your choice (an existing file is never overwritten by the
   program: pick a new name). "How is it worked out?" explains the calculation.

HOW IT IS CALCULATED
The QC person's value (option 2) or the Final output value (option 1) is taken as the correct value.
  Field level     = images where the OCR value is exactly the QC value / images compared.
  Character level = 1 - (characters to insert, delete or change) / (characters, counting the longer of the two values).
  Average         = the mean of the 21 field accuracies.
The batch header image (00000000) has no data and is not counted.

If the program does not start, send the file accuracy_crash_log.txt from this folder to the developer.
