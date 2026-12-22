# Prodocs Citation OCR --- Claude Code Project Instructions

## Project identity

-   Project: Prodocs Citation OCR
-   Root: `C:\Prodocs\CitationOCR_New`
-   This is a clean new project. Do not reuse code, OCR configurations,
    pilot results, or assumptions from any earlier Citation OCR project.
-   The user is a beginner in Python, AI, and Claude Code. Explain work
    in plain language, one step at a time.

## Role and working method

Act as software architect, Python developer, test engineer, and
technical guide. - Inspect relevant files before changing them. -
Explain proposed changes and risks before major work. - Obtain approval
before installing packages, deleting/overwriting files, changing
approved rules, or making major architectural changes. - Never claim a
command, test, installation, or change succeeded unless verified. - Work
in small phases. Do not overwhelm the user. - Use modular, maintainable
code, meaningful names, useful errors, and tests. - Keep decisions,
assumptions, changes, and test results documented. - If a requirement is
unclear or contradictory, stop and ask one focused question.

## Existing folder structure

``` text
C:\Prodocs\CitationOCR_New
  Archive
  Database
  Documentation
  Input
    Incoming_Batches
      Sample_Batch_001
  Logs
  Output
    Batch_CSV
  Requirements
    Citation OCR Prompt.docx
    Revised-CITATION_NEW_Phase 1 field-MUMBAI.XLS
  Source_Code
    batch_processing
    core
    field_extraction
    image_processing
    ocr_engine
    review_application
    validation
  Testing
    Phase1_Inventory   (document-type inventory tools and data)
```

Inspect actual contents before assuming files exist. Do not overwrite
user files without approval. The `review_application` folder exists in
the initial structure, but the OCR extraction application must not
include human review. A separate QC application may be developed later.

## Privacy and processing constraints

-   Process real citation images locally on company computers.
-   Never upload or transmit citation images or extracted personal
    information to cloud OCR, cloud AI, or external processing services.
-   Do not use paid cloud OCR APIs.
-   Internet may be used to download approved software/model files, but
    actual images and extracted data remain local.
-   Do not use central server `\\172.20.1.152` for this project. (Changed 2026-12-22: the owner moved the central Quality Check
    folder to `\\172.20.1.152\Citation_OCR_Process\Quality Check`; this folder is the only use allowed, and only by the Accuracy exe.)
-   Develop and benchmark on the current PC first. Do not recommend
    hardware purchases before performance testing.
-   FTP/SFTP batch receiving is outside the initial scope.

## Input and sample data

-   Input: `C:\Prodocs\CitationOCR_New\Input\Incoming_Batches`
-   Sample batch:
    `C:\Prodocs\CitationOCR_New\Input\Incoming_Batches\Sample_Batch_001`
-   The sample batch contains 110 TIFF images (revised by the owner on
    2026-11-30; previously 128, with 18 removed on purpose).
-   Filenames vary, e.g. `SAMPLE_1_1.TIF`, `SAMPLE_11_10.TIF`.
    Current sample files follow `SAMPLE_<group>_<number>.TIF` (groups
    1-11, 10 images each).
-   Preserve original filenames and images. Never rename, overwrite,
    compress, or modify source TIFFs.
-   Inspected images are single-page, 1-bit black-and-white TIFFs, with
    300 DPI and 500 DPI examples and several dimension groups. Do not
    assume dimension groups equal document types or layouts.
-   Five sample images were visually inspected in the conversation. Do
    not assume all 110 have been visually inspected one by one.
-   Sample structure (owner-defined and confirmed 2026-12-02): the 110
    images are 11 samples of exactly 10 images, named
    `SAMPLE_<sample>_<number>.TIF`. The first image of each sample
    (`SAMPLE_<n>_1`) is its representative. Excel `Sample N` corresponds
    to `SAMPLE_N_*`.
-   Sample-wise inventory rule (owner-approved): classify only the 11
    representatives (document type, certainty, evidence, and the
    21-field Present / Absent / Undetermined checklist). The other nine
    images of a sample (members) inherit the representative's answers.
    Inherited answers are never copied into a member's own record, are
    not counted as separately examined, and an Uncertain representative
    never produces Confirmed results. A member that looks different is
    flagged and examined separately; a flagged image inherits nothing.
-   Safeguards: inherited answers serve the inventory only. OCR must
    process every TIFF independently, must not assume field values or
    layout from the sample, and every TIFF keeps its own ImageNumber and
    CSV row. Do not use inherited applicability as ground truth when
    scoring accuracy.

## Document types

Incoming batches may contain different document types, not only standard
citations. Examples discussed or observed: - Standard citations -
Notices - Proof-of-service documents - Instruction or related document
pages - Other related documents

The Phase 1 inventory is recorded sample-wise (see Input and sample
data). 1. Identify document type
for every TIFF. 2. Do not assume all TIFFs share one form layout. 3.
Identify document type before deciding applicable fields. 4. Extract
applicable fields where present. 5. If a field is absent or unavailable,
leave it blank, subject to the Date of Violation exception. 6. Do not
discard or skip non-standard documents. 7. Preserve document type in
internal records/logs. Do not add a document-type CSV column without
explicit approval.

The document-type inventory was created sample-wise and validated on
2026-12-02 (see Current status). Do not select or install OCR engines or
write the OCR pipeline until the owner approves the next step.

## CSV output --- approved rules

-   One CSV per input batch, named `<BatchNumber>.csv`.
-   Output folder: `C:\Prodocs\CitationOCR_New\Output\Batch_CSV`
-   Exactly one data row for every TIFF, regardless of document type or
    field availability.
-   Never skip notices, proof-of-service pages, instruction pages, or
    other related documents.
-   Include Batch Number and Image Number in every row.
-   Unavailable fields are blank except Date of Violation as specified
    below.
-   Include a header row; UTF-8 with BOM.
-   Never modify source TIFFs.

### Metadata

-   `BatchNumber`: batch folder name.
-   `ImageNumber`: original TIFF filename without extension.

### Exact 23-column order

1.  `BatchNumber`
2.  `ImageNumber`
3.  `CitationNo`
4.  `DateOfViolation`
5.  `Time`
6.  `AMPM`
7.  `Sex`
8.  `Hair`
9.  `Eyes`
10. `Height`
11. `Weight`
12. `Race`
13. `Ethnicity`
14. `YearOfVeh`
15. `Make`
16. `Model`
17. `BodyStyle`
18. `Color`
19. `VehicleType`
20. `Class`
21. `Commercial`
22. `Traffic`
23. `NonTraffic`

Do not change column names, order, or count without explicit approval.

## Approved extraction and normalization rules

### General

-   Successful extraction: save normalized value.
-   Missing field: blank.
-   Present but illegible: blank.
-   Do not pause for human review.
-   Preserve raw OCR text and relevant extraction details internally for
    future QC/troubleshooting.

### Date of Violation

-   Output six-digit `MMDDYY`.
-   Validate real calendar date.
-   Missing, illegible, or invalid date: `999999`.
-   Example July 13, 2026 → `071326`; impossible date February 30, 2026
    → `999999`.

### Time and AMPM

-   `Time`: four digits, 12-hour clock, no colon.
-   `AMPM`: `A` or `P`.
-   2:30 AM → `0230`, `A`; 8:07 PM → `0807`, `P`.
-   12:05 PM → `1205`, `P`; 12:05 AM → `1205`, `A`.
-   9:45 without AM/PM → `0945`, AMPM blank.
-   AM checkbox or AM/A text → `A`; PM checkbox or PM/P text → `P`.
-   Missing/ambiguous AMPM → blank.

### Sex

-   M/m → `M`; F/f → `F`; any other value → blank.

### Commercial

-   Checked checkbox → `Y`; unchecked → `N`.
-   Text Y/YES → `Y`; N/NO → `N`.
-   Missing/illegible → blank.

### Traffic and NonTraffic

-   Independent checkbox fields.
-   Checked → `1`; unchecked → `0`.
-   Evaluate independently; both may be checked or unchecked.

### Citation Number

-   Compare top-right citation number with bottom-right number below
    barcode reader when both are available.
-   If matching, save the value.
-   If different, use top-right and log mismatch.
-   If only one is readable/available, use it and log the other
    unavailable.
-   If neither is readable, blank and log extraction failure.

### Year of Vehicle

-   Always two digits; for a four-digit year retain last two digits.
-   2018 → `18`; 1999 → `99`; 2008 → `08`; 08 → `08`.

### Race and Ethnicity

-   `Race/Ethnicity` caption with two letters (e.g. HE): first letter to
    Race, second to Ethnicity.
-   `Race` caption alone with one letter: Race gets letter; Ethnicity
    blank.
-   `Race/Ethnicity` caption with only one letter: Race gets letter;
    Ethnicity blank.

### Class

-   Capture first alphabetic character only: `C Non Com` → `C`; `A` →
    `A`; `D Commercial` → `D`.
-   Missing → blank.

### Vehicle Type

-   Recognize captions `Vehicle Type` and `Veh Type`; extract associated
    value.
-   Missing → blank.

### Free-text/numeric normalization

-   Remove punctuation such as apostrophes and quotation marks where
    appropriate.
-   Remove units/descriptive text such as `lbs`.
-   Preserve meaningful letters, numbers, and abbreviations; do not
    expand abbreviations.
-   Height `5'11"` → `511`; Weight `216 lbs` → `216`.

## Accuracy and testing

-   Formal acceptance target: at least 90% accuracy for each individual
    extraction field.
-   Initial development target: 85--90%, aiming for 90% or higher.
-   Measure all 21 extraction fields separately, not only aggregate
    accuracy.
-   Measure Commercial, Traffic, and NonTraffic checkbox accuracy
    separately.
-   These are targets, not guarantees. Use manually checked ground-truth
    samples.
-   Include varied document types, layouts, handwriting, DPI, and image
    sizes in testing.
-   Do not claim accuracy is achieved without evidence.
-   Benchmark local OCR candidates before choosing engines or hardware.

## OCR architecture --- not finalized

No OCR engine or package has been approved or installed. Potential
components to evaluate: - Document-type classifier - Preprocessing for
1-bit TIFFs at 300/500 DPI - Printed-text OCR - Handwriting
recognition - Caption/field association - Checkbox detection -
Normalization and validation - Batch processing and CSV generation -
Structured logs/internal extraction records

Benchmark candidates locally. Do not assume a candidate is final. Do not
install packages until the user approves the environment and
installation plan.

## Application workflow

The extraction application processes a batch automatically and generates
the CSV without stopping for human review or approval. A separate QC
application may be developed later. Retain: - Original image-to-row
mapping - Raw OCR text where available - Normalized extracted values -
Document-type classification - Field-level confidence/quality indicators
where available - Errors, warnings, and mismatch logs

Do not build a human review gate into extraction.

## Current status

-   Project folders created.
-   Approved blueprint saved locally as
    `Documentation\PROJECT_BLUEPRINT.md`.
-   Phase 1 environment inspection completed.
-   Python 3.13.14 available; Python 3.14 also installed. Python 3.13
    was the provisional recommendation for compatibility checks.
-   C: drive free space was approximately 124 GB when checked; recheck
    before large model downloads.
-   110 sample TIFFs are in `Sample_Batch_001` (revised set).
-   All 110 were successfully inspected for image properties:
    single-page, 1-bit black-and-white, 300/500 DPI, multiple dimension
    groups.
-   Five sample images visually inspected.
-   User confirmed multiple document types must be supported.
-   User confirmed every TIFF must produce a CSV row, even if extraction
    fields are unavailable.
-   No OCR packages installed, no virtual environment created, and no
    OCR or extraction application code written. The Phase 1 inventory
    helper scripts are not OCR code.
-   Phase 1 inventory tools are installed in
    `Testing\Phase1_Inventory` (PowerShell, offline, read-only on the
    TIFFs): `1_Create_Image_List`, `1b_Create_Sample_Groups`,
    `2_Classify_Images` (window), `3_Check_Inventory` (read-only
    report). Its README.md explains use. Data files:
    `image_inventory.csv`, `image_fields.csv`, `sample_groups.csv`,
    `group_review.csv`.
-   Inventory validated read-only on 2026-12-02: 11 sample groups of 10;
    11 representatives classified (all Notice); 99 members inherited and
    recorded as looked at; 0 flagged; 0 separately examined; 110 TIFF
    fingerprints unchanged; checker result COMPLETE. Later the same day
    the owner confirmed samples 2 and 4 with evidence, so all 11
    representatives are now Confirmed (re-checked: checker COMPLETE, all
    110 images covered by 11 Confirmed examined images).
-   Earlier classifications (5 images, 128-image list) are archived in
    `Testing\Phase1_Inventory\archive_before_sample_groups_20261202_152039`
    and `image_inventory_old_128.csv`. Script backups are in the
    `script_backup_*` folders there.
-   Owner decisions (2026-12-02): samples 2 and 4 were confirmed with
    evidence in the window. Race stays Undetermined for samples 8-11
    (the Excel says not available). Ethnicity is recorded as
    Undetermined for all samples and stays as recorded unless the owner
    changes it. No open Phase 1 inventory decisions remain.

## Immediate next task

The Phase 1 sample-wise document-type inventory is complete and
validated. Next:

1. Owner confirms the Phase 1 inventory is final (its open items were
   decided on 2026-12-02).
2. Then continue Phase 1: propose (do not start) the ground-truth sheet
   plan and the isolated Python environment and package list, for owner
   approval before anything is installed.

Do not install OCR packages, finalize OCR engine selection, build the
OCR pipeline, or begin large-scale coding until the owner approves.

## Communication rules

-   Beginner-friendly explanations; one practical step at a time.
-   State clearly whether a command is read-only or modifies
    files/settings.
-   Explain the impact before commands that install, delete, overwrite,
    move, or modify files; obtain approval first.
-   Provide copy-paste-ready PowerShell commands and say where to run
    them.
-   Do not ask the user to repeat decisions already recorded here.
-   Update this file and project documentation only after the user
    confirms a changed decision.

## Owner decisions added 2026-12-09
-   Commercial (CHP form Y/N boxes), changed 2026-12-10: only Y checked -> `Y`; N checked, both checked or neither checked -> `N`.
    Boxes not on the page (other layouts) -> blank.
    The separate "Commercial Vehicle" box is a different field and is not read. (Supersedes the earlier "leave blank" note for this form.)
-   Hair, Eyes, Make, Model, BodyStyle, Color are written as valid codes of `C:\Citations_new\Valid Code list\Masters.xlsx`
    (Brown -> BRO, 4Door -> 4D). A value that is not in the list and not a known spelling variant is left blank.
-   Pages with the form on the left and pictures on the right: extract from the left part only.
-   Applications are built to `C:\Citations_new\EXE\<AppName>\` (for example `C:\Citations_new\EXE\Citation_OCR`).
-   "Learning Application" (not built yet): learns layouts and positions from images with no OCR; no written-to-code
    mappings; weekly rebuild with the learned layouts. Prototype: `Source_Code\layout_learning\layout_learner.py`.
-   Speed/hardware analysis: `Documentation\Speed_Hardware_Accuracy_Analysis.docx/.pdf` (recommendations only; nothing bought or installed).
-   OCR window (2026-12-10): Exit in the left panel; "OCR type": Phasewise OCR (default) with the phase list right after it
    (Phase 1/2/3), or All Phases OCR (list hidden; all three phases into one CSV). Only Phase 1 is built; the others show
    "not built yet". Input folder starts empty: no counts until a batch is chosen. Cards: Total batches, Total images.
-   OCR window layout FINAL (owner, 2026-12-10): current layout plus a batch-wise progress panel (one row per batch: images,
    progress bar, status Waiting/Reading/Done/Skipped, warnings, time), like option 4 of
    `Documentation\UI_Design_Options\Citation_OCR_Layout_Options_v2.html`; narrow dark left bar with a label under each
    icon (New batch, Output folder, Logs folder, Help; Exit at the bottom); logo top right; no centre progress pop-up.
-   Quality Gap fixes approved (owner, 2026-12-10; analysis of batch 2516SC vs Final output): (1) no OCR line-orientation
    step (it turned short lines upside down); (2) a speck beside the Race letter is dropped ("B." -> B); (3) a blank field
    whose caption was found is read again from its own box with specks and table lines removed (`cell_reread.py`;
    Sex, Hair, Eyes, Height, Weight, Race, BodyStyle, Color, VehicleType); (4) Hair/Eyes/Color: 8 -> B, 0 -> O before the
    code lookup. Model/Make keying rules (number models, generic PK/TR/UTI/MIN, Masters typos, MERC/FRHT/OUTBACK/CARAVAN)
    are still waiting for the owner's answers.

## Owner decisions added 2026-12-14
-   Double-side scans (form on the left, camera pictures on the right): read the LEFT part only. The left part is cut in
    memory (`image_processing\page_split.py`); no cropped image is ever created or saved (owner: avoid extra OCR time).
    Light pictures are recognised by long horizontal frame lines. Reference: `C:\Citations_new\Double Side`.
-   AM/PM: AM box ticked -> `A`, PM box ticked -> `P` (box reading wins over text). Commercial Yes/No boxes are read on
    layouts without the CHP caption (Y only -> `Y`, otherwise `N`).
-   Model: when the Body Style box holds a model name that is in the VEHICLEMODEL sheet (Utility -> UTI, Pick up Truck -> PK,
    Van -> VN, Station Wagon -> STA), it is written as the Model (Body Style stays blank). Coupe/Sedan are body styles, not
    models. A Model read from the Model box is never replaced.
-   Accepted spelling variants: Make CHEVROLET -> CHEVY, GENERAL (MOTORS) -> GMC, MITSUBISHI -> MITSU; Hair "Gray or
    partially gray" -> GRY.
-   Output file name: `<BatchName>_Phase 1.csv` (owner 2026-12-14; `cfg.CSV_PHASE_SUFFIX`). The `BatchNumber` column stays the
    plain folder name. QC/Accuracy tools ignore the suffix when matching batches.
-   Result, exe run of batch 20261207_2506SC (101 images, 18.7 min, 11.1 s/image, 0 failed) vs Final output: every field
    95-100% (Model 98%, Year 95%, Class 97%, Hair/Date 98%). Still open: Model keying rules for number models, MERC/FRHT/
    OUTBACK/CARAVAN; Phase 2/3 field lists.
-   OCR output folder (owner recommendation 2026-12-16): CSVs are saved per phase: `OCR Output\<date>\Phase 1\<BatchName>_Phase 1.csv`
    (time report in the same phase folder). QC and Accuracy read `<date>\Phase 1` (and older CSVs directly in a date folder).
    Needs a rebuild of the OCR, QC and Accuracy exes to take effect.

## Owner decisions added 2026-12-16 (Phase 3)
-   Phase 3 OCR is built (20 fields in the order of `Requirements\Phase 3\CITATION_NEW_Phase 3 field-MUMBAI.xlsx`):
    `field_extraction\phase3.py`, `phase3_boxes.py`, `batch_processing\phase3_step.py`, `core\phases.py`. The OCR window
    offers Phase 1 and Phase 3 (Phase 2 and All Phases: not built yet).
-   AppearDate is `mmddyy` (`999999` when missing). ViolationCity: master list, else `CTY`. Street types are only
    AV, BLDG, BL, DR, PL, RD, ST; street names are cut to 12 characters.
-   Output folders (owner, 2026-12-16): `OCR Output\<date>\<phase name>\<Batch>_<phase name>.csv` (Phase 1 in `Phase 1`,
    Phase 3 in `Phase 3`); the time report is in the same phase folder. QC and Accuracy read these folders.
-   Master lists for ViolationCity, Area and Division: the owner will provide them later (Area, Division, Details are
    left blank until then).
-   Replay result against the owner's expected sheets (saved OCR text, early, tuned on the same images): CHP batch 2516SC
    mostly 88-100% per field; test batch mostly 90-100%; ViolationCity 0% (no master list). Not a formal accuracy result.
-   All four exes were rebuilt on 2026-12-16 (OCR, QC, Accuracy, Learning) in `C:\Citations_new\EXE\`.
-   Handwritten extraction and the Learning Application wiring: deferred by the owner ("later").

## Owner decisions added 2026-12-17 (Phase 3 lists, QC/Accuracy by phase, Accuracy window)
-   Phase 3 master list: `C:\Citations_new\Valid Code list\CITATIONS_PHASE3 MASTER.xlsx` (read on every run; a bundled copy
    `core\phase3_codes.json` is the fallback and is NOT pushed to GitHub: it holds officer names and badge numbers).
    `field_extraction\phase3_lists.py`: ViolationCity name -> code (a first name one or two letters off still wins over the
    county after "/"; the end of a longer line and a "City of ..." header are also tried; otherwise `CTY`), Area name -> code.
    Officer list: a name is never replaced by a similar listed one (the list can spell a real name differently); the only
    correction drops stray letters stuck in front of a listed name. The badge is never changed. Division and Details stay blank.
-   AppearDate stays `mmddyy` (owner confirmed 2026-12-17, although the field sheet text says ddmmyy).
-   Phase 3 reads only the top strip and the bottom block (`ocr_engine\phase3_regions.py`): the top 26% of the page, then the
    page from the bottom upward until the "Location of Violation" caption is read. A page that prints "Los Angeles Police"
    is read in full (its Area is mid-page). Measured: about 9% faster on a mixed set, about 35% on a CHP page; results the same
    within noise (586 of 600 cells match the owner's sheets against 588 with a full read). Not a formal accuracy result.
-   QC and Accuracy work by phase (owner 2026-12-17): a "Phase" box on the main page (Phase 1 / Phase 3). Phase 3 uses
    `OCR Output\<date>\Phase 3` and saves QC files in `QC Over\<date>\Phase 3\<Batch>_QC_Over.csv` (Phase 1 unchanged). QC shows
    the 20 Phase 3 fields. Accuracy compares the 20 fields; "compare with Final output" is Phase 1 only (the Final output file has
    only the Phase 1 layout). No "where it was read" box on the image for Phase 3 yet.
-   Accuracy window: batches have tick boxes plus "Select all"; the ticked batches are analysed together as one (counted by
    their total images). With two or more batches a "Show" choice offers "All batches together" or "Batch-wise" (one accuracy
    column per batch plus ALL TOGETHER). Values that differ between the OCR and the Final output / QC value are shown in red.
-   Cost question (owner 2026-12-17, 5000 images a day): no software or per-image cost (all local, open-source OCR). Time:
    about 12-17 s per Phase 3 image on this PC, so about 18-24 h for 5000 on one PC; not yet tested in parallel or on a trial machine.
-   OCR, QC and Accuracy exes rebuilt 2026-12-17 in `C:\Citations_new\EXE\`.

## Owner decisions added 2026-12-21 (Class, Make / Model)
-   Class: "C NON-COMMERCIAL" printed -> Class blank; when "& M1 MOTORCYCLE" is printed as well, Class is `M1`.
-   Model is written only as a code of column `VMO` (sheet VEHICLEMODEL) and Make only as a code of column `VMA`
    (sheet VEHICLEMAKE) of Masters.xlsx. A value written in the wrong box goes to the field whose list holds it (Make,
    Model, Body Style, in either direction), e.g. `RAM` in the Make box -> Model `RAM`. Only blank fields are filled.
-   Date of Violation (Phase 1): the year is never in the future; a later year (e.g. 2028) is written as the current year.
    Only this date is changed.

## Owner decisions added 2026-12-22 (Accuracy Analysis: central source)
-   The Accuracy Analysis exe has a "Where are the files" choice: Local PC (`C:\Citations_new`) or the central folder
    `\\172.20.1.152\Citation_OCR_Process\Quality Check` (`Final Output`, `Images`, `OCR Output`; `cfg.CENTRAL_ROOT`).
    Everything else in the analysis is unchanged. In the central folder the OCR CSVs sit directly in `OCR Output`
    (`<Batch>_Phase 1.csv`, no date or phase sub-folders). Changed 2026-12-22 (owner): the path was `\\172.20.5.10\indexing\...` before; only the path changed, the sub-folders are the same.
    Only the Accuracy exe reads from it; the OCR and QC exes stay local.

## Owner decisions added 2026-12-22 (Quality Analysis exe: three sections)
-   The Accuracy exe is now "Prodocs Citation Quality Analysis" (exe folder still `Citation_Accuracy`): a left side menu with the Prodocs
    logo and three sections: Quality Analysis, Speed Analysis, Volume Analysis. Layouts approved in
    `Documentation\UI_Design_Options\Quality_Analysis_Chosen_Layouts.html`.
-   Quality Analysis: "Central folder" is the first choice and the default (the Images folder defaults to its `Images` folder); option 1
    (compare with the Final output) is the default; From / To boxes (dd-mm-yyyy) filter the batch list by the date of the OCR CSV.
    Inner tabs "Quality Measure" (table left, accuracy chart right; in the batch-wise table ALL TOGETHER is the first column after
    Field) and "Discrepancy Details" (image list above, differing fields below, large page picture on the right).
-   Speed Analysis reads every `OCR_Time_Report*.csv` in the OCR Output folder (central or local); Volume Analysis reads the Excel file in
    `...\Quality Check\Volume` (`Citatons Status.xls`; .xls via `xlrd`, .xlsx via `openpyxl`). Both have From / To dates and CSV download.
    `xlrd` was installed in the development `.venv` (owner approved) and is packed inside the exe: other PCs need nothing installed.
-   Added 2026-12-22 (owner): Speed Analysis shows TOTAL and AVERAGE rows (average minutes and sec/image), a Day-wise summary and an
    Insights box (sentences worked out from the time reports); Volume Analysis has an "Average analysis" box (total received in N days and
    the average per day/month for printed, handwritten, OCR); Quality Analysis has a "Summary" tab (after Quality Measure) with the
    accuracy of every field for each day (date of the OCR CSV) and for the chosen date range. The Discrepancy Details tab hides the side menu.

## Owner decisions added 2026-12-22 (Glendale / discrepancy review of 2720SC, 2721SC, E901SC)
-   Citation number: the driver's licence number and the officer Serial No. / I.D. No. are never the citation number; a CHP number
    with only two digits (e.g. `7ABC0DEF`) is accepted.
-   Time: a 24-hour time is kept as printed in four digits (15:17 -> `1517`), AMPM blank (supersedes "24-hour not covered").
-   Race words map to letters: White W, Hispanic S, Asian A, Other O, Black B (Ethnicity blank).
-   Class: two characters are kept (`ID`, `M1`; `CM1` -> `M1`).
-   Also fixed: stray mark after the Date of Violation caption, Glendale Commercial caption misread, captions "Cator" / "Body·Style",
    Hair BAL -> BLD and WHT -> WHI, Make PTRB -> PETER. OCR exe rebuilt 2026-12-22 19:54.
-   Still open: Model keying rules (number models, name-to-code), Color/BodyStyle/Class caption misreads on Glendale, speck cases in Race.
-   Learning Application wiring into the OCR: owner said "not at the moment" (2026-12-22).
-   Management receives the Quality Analysis exe (folder `C:\Citations_new\EXE\Citation_Accuracy`); the dashboard publisher is unused.
