# Prodocs Citation OCR — Project Blueprint

> **Version control:** This file is the approved v1.0 baseline. The approved decision register near the end takes precedence over any earlier draft wording in the original analysis sections. Recommendations remain recommendations unless explicitly approved.

| | |
|---|---|
| **Project folder** | `C:\Prodocs\CitationOCR_New` |
| **Document status** | APPROVED v1.0 — owner approval received on 2026-11-18. No application code exists yet. |
| **Date** | 2026-11-18 |
| **Written for** | The project owner (a beginner in Python and AI), so explanations are in plain language. |

---

## 0. How to read this document

Every statement in this blueprint carries one of these labels, so you can always tell *where it came from*:

| Label | Meaning |
|---|---|
| **[SRC]** | Taken directly from your two specification documents. |
| **[DEC]** | A project decision you gave me in chat (not written in the documents). |
| **[DERIVED]** | Follows directly from a [SRC] rule (for example, an example worked through). |
| **[GAP]** | The documents say nothing. I have **not** invented an answer. It is listed in Section 11 for your decision. |
| **[REC]** | My technical **recommendation**. Not a requirement. You can accept, change or reject it. |

Sections 1–10 describe **only what the sources say**. Section 11 lists the unclear points. All recommendations are in Part B (Sections 12–23).

> **Privacy rule [DEC]:** All citation images and all OCR processing stay on your own computers. No paid cloud OCR API. No uploading citation images to any external AI service.

---

## 1. Source documents examined

| # | File | What it contains |
|---|---|---|
| 1 | `Requirements\Citation OCR Prompt.docx` | 14 short paragraphs of business description plus **3 embedded example pictures** (date, time, and a row of person details). No tables. |
| 2 | `Requirements\Revised-CITATION_NEW_Phase 1 field-MUMBAI.XLS` | One sheet named `Fields_wiseDetails`: **21 fields**, an "Instruction" column, and **11 sample columns** (Sample1–Sample11) with Yes/No availability. No hidden rows, hidden columns, comments or merged cells. |

**What was NOT provided:** no actual citation images (TIFFs), no example CSV, no accuracy target, no hardware list. The 11 "samples" exist only as Yes/No flags, not as pictures. The three pictures inside the DOCX are small cropped examples.

Both files were opened read-only. Neither was modified, moved or renamed.

---

## 2. Original business requirements (complete understanding)

**What the business does [SRC]:** Prodocs receives approximately **5,000 citation images per day**. A citation is a parking/traffic ticket. The images are **TIFF files** that contain **handwritten as well as printed** information. The images arrive in **multiple batches**. A batch may contain 100 images, "or more or fewer".

**What is wanted [SRC]:** An OCR application that extracts handwritten or printed information for the fields listed in the Excel file.

**The Excel file gives three things per field [SRC]:**
1. the field name list,
2. an instruction describing how the field is available on the image,
3. a sample number and whether the field is available or not.

**Layout fact [SRC]:** "99% field have caption above field". A *caption* is the small printed label (for example "Time") and the *value* is what is written or printed beneath it.

**Output [SRC]:** The application must save data in a **CSV file**. Every batch gets a **separate output CSV**. The file is **named with the batch number**. **All output CSVs go in one main output folder.**

**Your question [SRC]:** "Which is the best platform, tool, API to build this application." (Answered in Part B, Sections 12–23, as recommendations, within your local-only rule.)

**Project decisions you added in chat [DEC]:**
- Completely fresh project. No reuse of any previous Citation OCR work or code.
- No paid cloud OCR APIs. No external upload of images. Everything local.
- FTP/SFTP is **excluded** from initial development (maybe later).
- Input is initially **locally available batch folders**.
- One CSV per batch, named after the batch number, all in one main output folder.
- Columns: **21 extraction fields + Batch Number + Image Number** (23 columns).

---

## 3. The 21 extraction fields — complete list with instructions

The "Instruction" text below is copied from the Excel as faithfully as possible. Spelling mistakes in the original are kept where quoting, and my notes are in *italics*.

| Sr | Field name (as in Excel) | Instruction in Excel [SRC] | Notes |
|---|---|---|---|
| 1 | **Citation No** | "The citation number appears below the barcode reader in the bottom-right corner and at the top-right side of the image. The font size is larger than the other fields." | Appears in **two places**. Not stated which one wins if they differ. Number format/length not stated. |
| 2 | **Date of Violation (mm/dd/yyyy) OR Date of Violation** | "It is in format of 'mm/dd/yy. If date is illegible, missing or invalid, we put '999999' in this field" | Field name says `yyyy`, instruction says `yy`. See Gap G2. |
| 3 | **Time** | "Time is appears after issue date. '2:30' should be capture as '0230'. It is in 12-hours" | 4 digits, no colon, leading zero [DERIVED]. |
| 4 | **AMPM** | "In Some images, there will be separate check boxes for AM and PM. If AM is chcked need to capture A in this field. If PM is captured then P is need to captured in this field. In most of the images there will be separate check boxes for AM and PM, AM and PM or A or P is written after time. need to capture if AM is written then A and PM is written then P." | Value is `A` or `P`. Two layouts: tick boxes, or letters written after the time. (The text says "separate check boxes" twice; the second mention probably means "no" check boxes — see Gap G9.) |
| 5 | **Sex** | "Sex field has letters 'M', 'F' depending upon whether the person is a male or female. If a letter other than M or F appears in the image then leave the field blank" | Values: `M`, `F`, or blank. |
| 6 | **Hair** | *(no instruction)* | Example picture shows `BLK`. |
| 7 | **Eyes** | *(no instruction)* | Example picture shows `BRO`. |
| 8 | **Height** | *(no instruction)* | Example picture shows `5'11"`. Output format not stated. |
| 9 | **Weight** | *(no instruction)* | Example picture shows `216 lbs`. Output format not stated. |
| 10 | **Race/Ethnicity OR Race** | "1. in some images this field labled as Race/Ethinicity, if this is the case then first alpha need to capture in Race field and Second alpha need to capture in Ethnicity field 2. in some images this field labled as only RACE, then data need to capture in RACE field only" | Example picture shows caption "Race / Ethnicity" with value `H`. |
| 11 | **Ethnicity** | "No separate field as Ethinicity but in some images this field labled as Race/Ethinicity, if this is the case then first alpha need to capture in Race field and Second alpha need to capture in Ethnicity field" | Never a separate caption. Filled only by the second letter of the combined field [DERIVED]. |
| 12 | **Year of Veh OR Yr of Veh** | *(no instruction)* | Two possible captions. 2- or 4-digit year not stated. |
| 13 | **Make** | *(no instruction)* | |
| 14 | **Model** | *(no instruction)* | |
| 15 | **Body Style** | *(no instruction)* | |
| 16 | **Color** | *(no instruction)* | |
| 17 | **Vehicle Type OR Veh Type** | *(no instruction)* | Two possible captions. |
| 18 | **Class** | "For some images it is available and for some images it is not available. Only capture first alpha eg C Non Com should be as C" | First letter only. |
| 19 | **Commercial** | "1. for some images, under commercial two check boxes are available. Y and N. check boxes are available Check box - NoChck =0,Chck=1 2. for some images field labled as 'commercial'" | Check box rule: not checked = 0, checked = 1. See Gap G6. |
| 20 | **Traffic** | "In some images available in some images do not available. Traffic - Top of the side check box - NoCheck =0,Check=1" | Check box rule. Position described only as "top of the side". |
| 21 | **NonTraffic** | Same wording as Traffic, including the word "Traffic" (copy-paste) | See Gap G7. |

**Count check:** 21 fields, Sr No 1–21. Ethnicity (11) is counted as its own output field.

### 3.1 Sample availability table [SRC]

The Excel has 11 sample columns. For most fields every sample says "Yes". The exceptions are:

| Field | What the 11 samples say |
|---|---|
| AMPM | Row asks about *check boxes*: **Available in samples 8, 9, 11**; "not available" in samples 1–7 and 10. |
| Race/Ethnicity OR Race | Yes in samples 1–7; **No in samples 8–11**. |
| Ethnicity | **No in all 11** (expected — it is never a separate caption). |
| Vehicle Type OR Veh Type | **Yes only in sample 2**; No in the other 10. |
| Class | **No only in sample 2**; Yes in the other 10. |
| Traffic | **No in all 11.** |
| NonTraffic | **No in all 11.** |
| All other fields (Citation No, Date, Time, Sex, Hair, Eyes, Height, Weight, Year of Veh, Make, Model, Body Style, Color, Commercial) | Yes in all 11. |

> What this means in plain words: **not every citation has every field.** Vehicle Type, Class, Traffic and NonTraffic are often missing, and the application must be able to say "this field is not on this image".

---

## 4. Two additional metadata fields

| Field | Source | What is known |
|---|---|---|
| **Batch Number** | **[DEC]** only. Not in either document. | The CSV file is named after the batch number [SRC], so a batch number exists. How it is written (digits? letters?) and where it comes from (folder name?) is **not specified** [GAP G1]. |
| **Image Number** | **[DEC]** only. Not in either document. | Not defined. It could be the file name, a running count inside the batch, or something else [GAP G1]. |

---

## 5. How printed and handwritten information appears

**What the documents say [SRC]:** The images contain "handwritten information as well as printed information". Captions are printed and sit **above** the value (99% of fields). Citation number is printed in a **larger font**. Check boxes exist for AM/PM, Commercial (Y and N), Traffic and NonTraffic.

**What the three example pictures show (my observation [DERIVED]):**
- **Date picture:** Caption "Date of Violation (mm/dd/yy)" inside a ruled box. Value `07/13/26` is bold sans-serif **printed-looking** text just below. A thin curved line and a thick black bar from the form/scan overlap the box edge — the scan contains **marks and borders touching the text**.
- **Time picture:** Caption "Time", value `8:07 AM` — printed-looking. AM is **part of the same text** as the time (the "written after time" case).
- **Person-details picture:** One row of boxes: Race / Ethnicity = `H`, Sex = `M`, Hair = `BLK`, Eyes = `BRO`, Height = `5'11"`, Weight = `216 lbs`. Hair and Eyes use **3-letter abbreviations**.

**Important gap:** All three examples *look* computer-printed. The document says handwriting exists, but **does not say which fields are handwritten**, and no handwritten sample was provided [GAP G8]. Handwriting is the hardest part of OCR, so this must be clarified with real samples.

---

## 6. How field captions and values are associated

**Rule from the source [SRC]:** The caption is **above** the value for 99% of fields. Examples given: Date of Violation, Time, and the person-details row.

**Caption variants named in the Excel [SRC]** (one field can have different labels on different images):
- `Date of Violation (mm/dd/yyyy)` OR `Date of Violation`
- `Race/Ethnicity` OR `Race`
- `Year of Veh` OR `Yr of Veh`
- `Vehicle Type` OR `Veh Type`
- Commercial: sometimes two Y/N check boxes, sometimes a field simply labelled "commercial"

**Not specified [GAP G10]:** the other ~1% of fields where the caption is *not* above the value (side-by-side? below?), and whether all images share one layout or several (the file name contains "MUMBAI" but its meaning is not explained).

---

## 7. Handling of missing, illegible and unavailable fields — strictly from the specification

Only these rules are written in the documents:

| Situation | Rule [SRC] |
|---|---|
| Date is **illegible, missing or invalid** | Write `999999` in the Date field. |
| Sex is any letter **other than M or F** | **Leave the field blank.** |
| Check box **not checked** | `0` |
| Check box **checked** | `1` |
| A field/check box that exists only on some images (Class, Vehicle Type, Traffic, NonTraffic, AM/PM boxes) | The Excel confirms they are "available in some images, not in others". **It does not say what to write when absent.** |

**Everything else is [GAP G5]:** the documents give **no rule** for a missing or unreadable Citation No, Time, Hair, Eyes, Height, Weight, Make, Model, Body Style, Color, Year, Vehicle Type, Class, or Race. Whether to write blank, `UNREADABLE`, or flag for review is **your decision** (see Section 11). Also unspecified: what to do when a check box is smudged or half-marked, and what a *missing* (as opposed to unchecked) check box should output (blank or 0).

---

## 8. Input image and batch requirements

| Item | Requirement |
|---|---|
| Image type [SRC] | TIFF files. |
| Volume [SRC] | About 5,000 images/day. |
| Batches [SRC] | Multiple batches/day; size varies (e.g. ~100, "or more or fewer"). |
| Input source [DEC] | Local batch folders on the computer. FTP/SFTP excluded for now. |
| Processing location [DEC] | Local only. |
| **Not specified [GAP G11]** | Folder structure, how a batch folder is named, how many pages per TIFF (single or multi-page), front/back sides, resolution/colour depth, typical file size, whether other file types may appear, how duplicates or corrupt files must be handled, how late/re-sent images are treated. |

---

## 9. Output CSV requirements

| Item | Requirement |
|---|---|
| One CSV per batch [SRC] | Yes. |
| File name [SRC] | The respective batch number (for example batch `12345` → `12345.csv`; the `.csv` extension is implied by "csv file" [DERIVED]). |
| Location [SRC] | All CSVs together in **one main output folder**. |
| Columns [DEC] | 21 extraction fields + Batch Number + Image Number. |
| Value formats [SRC] | Date: `999999` when bad. Time: 4 digits, e.g. `0230`. AMPM: `A`/`P`. Sex: `M`/`F`/blank. Class: first letter only. Check boxes: `0`/`1`. Race and Ethnicity: letter 1 and letter 2 of the combined field. |
| **Not specified [GAP G12]** | Column order, whether there is a header row, header names, delimiter, text encoding, quoting, one row per image or per page, behaviour when a batch CSV already exists (overwrite? new version?), where the main output folder is. |

---

## 10. Accuracy, validation and manual-review requirements

**Accuracy target [SRC]:** **None stated.** [GAP G13]

**Validation rules [SRC]:** Only the field-specific rules in Section 3 (valid date or `999999`; Sex = M/F or blank; Time → 4 digits; AMPM → A/P; check boxes → 0/1).

**Manual review [SRC]:** **None stated.** The documents do not mention human review or correction. A review and correction application appeared only in the numbered list in your chat instruction, so it is treated as **your requirement [DEC]** with no details specified. [GAP G14]

**Technical/operational requirements [SRC/DEC]:** Local processing, no cloud, 5,000 images/day. **Nothing is stated about** time limits ("done by what hour?"), operating system beyond your Windows PC, number of users, security, backup, retention, audit trail or error reporting. [GAP G15]

---

## 11. Ambiguity register — clarifications and decisions needed

| ID | Topic | The problem | What I need from you |
|---|---|---|---|
| **G1** | Batch Number / Image Number | In neither document. Meaning and source undefined. | How is the batch number written, and does it equal the folder name? What is "Image Number" — file name, sequence number, or something printed on the image? |
| **G2** | Date format | Field name says `mm/dd/yyyy`; instruction and picture say 2-digit year; invalid value `999999` has 6 digits. | Output `071326`, `07/13/26`, or `07/13/2026`? (If 2-digit year, which century?) |
| **G3** | Time details | Seconds? How to write 12:xx? Is Time always on the same line as the date? | Confirm: `12:05` → `1205`? What if time missing? |
| **G4** | "Issue date" | Time instruction says it follows the "issue date" but the field is the *violation* date. | Same thing, or two different dates on the image? |
| **G5** | Missing/illegible/absent values | Only date and sex have rules. | Choose a rule for everything else (blank? placeholder like `UNREADABLE`? send to review?). |
| **G6** | Commercial | Two check boxes (Y, N) but one output value; the "labelled commercial" layout has no instruction. | Output `1` when Y is checked and `0` when N is checked? Or something else? What if neither or both are marked? What is the output when the label is just "commercial" with text? |
| **G7** | Traffic / NonTraffic | Identical copy-pasted instruction; "Top of the side check box" is unclear; "No" in all 11 samples so I cannot see them. | Where are these boxes on the image? Is it two separate boxes? Provide samples that have them. |
| **G8** | Handwriting | Not clear which fields are handwritten. | Provide handwritten samples and say which fields. |
| **G9** | AM/PM text | "In most of the images there will be separate check boxes…" contradicts "In Some images…" and the sample row (check boxes in only 3 of 11 samples). | Confirm: check boxes in *some* images; letters AM/PM/A/P written after time in *most*. |
| **G10** | Layout variety | "99%" caption-above. File name says "MUMBAI". | One form layout or several? What is the layout of the other 1%? |
| **G11** | Image details | Folder structure, pages, resolution unknown. | Provide 20+ real sample TIFFs and one sample batch folder. |
| **G12** | CSV format | Order, header, encoding unknown. | Provide an existing CSV sample if one exists, or choose (Section 17 gives a recommendation). |
| **G13** | Accuracy target | None given. | Required accuracy per field and overall? |
| **G14** | Review | Details unknown. | Who reviews, how many reviewers, what is reviewed (all images, or only low-confidence)? |
| **G15** | Operations | Deadlines, retention, backup, users unknown. | Daily deadline? How long are images and results kept? |
| **G16** | Free-text fields | Hair, Eyes, Height, Weight, Year, Make, Model, Body Style, Color, Vehicle Type, Citation No have no instruction. | Keep exactly as written (`BLK`, `5'11"`, `216 lbs`) or clean up (`511`, `216`)? Should abbreviations be expanded? 2- or 4-digit year? |
| **G17** | Race / Ethnicity | Samples 8–11 say Race = "No" although a "labelled only RACE" layout exists; unclear what happens if only one letter is present. | Clarify these cases. |
| **G18** | Citation No | Appears at two places. | Which location is trusted? Do the two copies need to match? Is there a known number format/length? |
| **G19** | Multiple citations per image / blank pages | Not discussed. | Confirm: one citation per TIFF image? |
| **G20** | "Phase 1" | The Excel file name says "Phase 1". | Are there later phases with more fields or other layouts to plan for? |
| **G21** | Third-party licences | I have recommended open-source tools below. | Confirm open-source licences are acceptable. |

---
---

# PART B — TECHNICAL RECOMMENDATIONS

> **Everything below is [REC] — my recommendation, not a requirement.** None of it has been tested yet on your images. OCR accuracy on your real handwriting is **unknown** until we test. Figures for speed/hardware are **planning estimates** to be confirmed by a benchmark in the first development phase.

## 12. Simple explanation of the proposed architecture

Think of a factory line with a few stations:

1. **Intake desk** — you place a batch folder on the computer. The program notes the batch number and lists every TIFF.
2. **Scanner clean-up** — each picture is straightened and cleaned a little so text is easier to read.
3. **Finding the boxes** — the program finds the printed captions ("Time", "Sex"…) and cuts out the small box under each caption.
4. **Reading** — each small cut-out is read by a "reader". One reader is good at *printed* text, another is better at *handwriting*, and a simple check-box checker decides 0 or 1.
5. **Rule checker** — your rules are applied (Time `2:30` → `0230`, invalid date → `999999`, Sex not M/F → blank, etc.).
6. **Confidence check** — each answer gets a "how sure am I?" score. Unsure answers are flagged.
7. **Storage** — everything is saved in a small local database, together with the cut-out picture, so nothing is lost.
8. **Review desk** — a person sees only the flagged answers next to the cut-out image and fixes them.
9. **Output** — when a batch is complete, one CSV named `<batch number>.csv` is written to the main output folder.

All of this runs on your own computer(s). No image leaves the machine.

## 13. Proposed image-processing architecture

```
Batch folder (TIFFs)
   │
   ▼
[1 Ingest]        list files, validate TIFF opens, record in database, skip duplicates
   ▼
[2 Load/Normalise] read TIFF (all pages), convert to grayscale, record DPI/size
   ▼
[3 Clean-up]      deskew (straighten), remove specks, fix rotation; keep original untouched
   ▼
[4 Locate fields] find caption text → crop the area below it (caption-anchored)
   │               fallback: fixed-position zones if the form layout is identical
   ▼
[5 Recognise]     printed text reader | handwriting reader | check-box detector
   ▼
[6 Post-process]  apply Excel rules (formats, 999999, M/F, first letter, 0/1 …)
   ▼
[7 Score & flag]  confidence per field; flag low confidence / rule failures
   ▼
[8 Save]          database (+ keep field crops for review)
   ▼
[9 Review]        human fixes flagged fields
   ▼
[10 Export]       <BatchNumber>.csv → main output folder
```

Design principles:
- **Never overwrite the original TIFF.** Cleaned copies are temporary.
- **Save raw OCR text *and* the final cleaned value** so you can see what the machine read vs what rule changed it.
- **Caption-anchored cropping**, because the specification says captions sit above values and caption wording varies per field (Section 6). This is more reliable than fixed pixel positions if scans shift or differ in size, but a fixed-zone fallback is cheaper if all forms are identical — decide after seeing samples.
- **Each image is processed independently**, so a crash on one image never loses the batch; the batch can be resumed.

## 14. Comparison of local OCR technologies

All options below can run **fully offline** on your computer after a one-time download. (The download of software and model files needs internet *once*; citation images are never sent anywhere.)

| Option | Good at | Weak at | Hardware | Effort for a beginner | Fit |
|---|---|---|---|---|---|
| **Tesseract** (open source) | Clean printed text, simple, very mature, runs on CPU | Handwriting is poor; sensitive to noise and box lines; needs good pre-cleaning | CPU only | Easy | Good as a **baseline** for printed fields |
| **PaddleOCR** (open source) | Strong modern printed-text detection and recognition; fast; works on CPU or GPU | Handwriting is only moderate; some setup friction on Windows | CPU or GPU | Medium | Strong candidate for **printed text** and locating captions |
| **EasyOCR** (open source) | Very easy to start; decent general reading | Slower than Paddle; handwriting weak | CPU/GPU | Easy | Good for quick experiments |
| **docTR** (open source) | Clean two-stage detect+read design; good accuracy on documents | Handwriting limited | CPU/GPU | Medium | Alternative to PaddleOCR |
| **TrOCR (handwriting variants)** | Transformer model made for **handwritten single-line text** | Needs the text cropped into lines first; slower; mostly English-trained | GPU recommended | Medium–Hard | Candidate for the **handwritten** crops |
| **Local vision-language model (VLM)** run through a local tool (for example open-weight Qwen-VL or similar) | Can read **handwriting and printed text together**, understands "the value under the Time caption", can follow your rules in plain words | Needs a **GPU with lots of memory**; slower per image; may sometimes "guess" plausible text; must be validated carefully | GPU 16–24 GB VRAM recommended | Medium–Hard | Candidate for the **hard handwritten fields** or as a second opinion |
| **Commercial cloud OCR (Google/Azure/AWS)** and cloud AI | — | **Excluded by your decision** | — | — | **Not allowed** |
| **Commercial local OCR software (ABBYY etc.)** | Mature, supports hand-print (ICR) | Paid licence; closed | CPU | Medium | Optional, only if open source fails the accuracy test |

**Honest conclusion [REC]:** No single free tool is known to be perfect for *both* clean printed text and messy handwriting. I recommend a **hybrid** and a **bake-off test**: run the 2–3 best candidates on ~200–500 of your real images whose correct answers you (or staff) have typed in, and measure per-field accuracy. The winner per field type (printed / handwritten / check box) is then chosen with evidence, not guesswork.

## 15. Recommended Python technology stack

| Purpose | Recommended tool | Why |
|---|---|---|
| Language | **Python 3.13** (already installed) | You have it. Note: some AI libraries lag behind the newest Python; if a library does not support 3.13 we may use a second Python version (3.11/3.12) inside a *virtual environment*. Decision needed. |
| Isolated environment | **venv** (built into Python) | Keeps this project's packages separate. |
| Reading TIFF | **Pillow** (+ **tifffile** for unusual TIFFs) | Standard image libraries. |
| Image clean-up | **OpenCV** (opencv-python) | Industry standard for deskew/denoise/crop. |
| Number crunching | **NumPy** | Required by the above. |
| Printed OCR | **PaddleOCR** and/or **Tesseract** (candidates) | See Section 14. |
| Handwriting OCR | **TrOCR** or a local **VLM** (candidates) | See Section 14. |
| ML runtime | **PyTorch** (and/or PaddlePaddle) | Needed by the above. |
| Database | **SQLite** to start (built into Python); **PostgreSQL** if several reviewers work at once | See Section 16. |
| Database access | **SQLAlchemy** (or plain `sqlite3` to keep things simple) | |
| Data/CSV handling | **pandas** (installed) and Python's built-in **csv** module | |
| Excel reading (for the field spec only) | **xlrd** / **openpyxl** (installed) | |
| Parallel processing | **multiprocessing** / **concurrent.futures** (built-in) | Uses multiple CPU cores. |
| Review application | **Streamlit** for the first version; move to **FastAPI + web page** if we need faster keyboard-driven review | Streamlit is the easiest for a beginner and runs in a browser on your own network. |
| Configuration | **YAML/TOML config file** | Field rules and paths outside the code. |
| Logging | Python **logging** module | Records every step and error. |
| Testing | **pytest** | Automated tests. |
| Dev environment | **VS Code** (you already use it) | |

Nothing above has been installed. Every package will be requested for your approval before installation.

## 16. Database design

**Recommendation:** Start with **SQLite** (one file, no server, zero admin work). Switch to **PostgreSQL** if multiple reviewers must edit at the same time on different computers.

**Why a database at all** (simple language): The CSV is only the *final delivery*. The database is the *memory* — it remembers which images are done, what the machine read, what a human corrected, and which pictures are waiting for review.

Tables:

| Table | Purpose | Key columns |
|---|---|---|
| `batches` | One row per batch | `batch_id`, `batch_number`, `source_path`, `status` (new / processing / needs_review / complete / exported), `image_count`, `created_at`, `completed_at`, `csv_path` |
| `images` | One row per TIFF | `image_id`, `batch_id`, `image_number`, `file_name`, `file_hash` (detect duplicates), `page_count`, `status`, `error_message` |
| `field_definitions` | The 21 fields and rules (loaded from the spec) | `field_no`, `field_name`, `csv_column`, `caption_variants`, `rule_notes`, `field_type` (text / checkbox / combined) |
| `field_results` | **One row per image per field** | `result_id`, `image_id`, `field_no`, `raw_text`, `machine_value`, `confidence`, `engine_name`, `engine_version`, `crop_path`, `box_x/y/w/h`, `status` (ok / absent / illegible / flagged), `final_value` |
| `corrections` | Every human change (audit trail) | `correction_id`, `result_id`, `old_value`, `new_value`, `reviewer`, `corrected_at`, `reason` |
| `processing_log` | Errors and timings | `log_id`, `image_id`, `stage`, `duration_ms`, `message` |
| `users` (if multi-user) | Reviewers | `user_id`, `name`, `role` |

Key ideas:
- `final_value` = human-corrected value if one exists, else the machine value after rules. The CSV is built from `final_value`.
- A separate **status per field** (`absent`, `illegible`, `flagged`) lets us record *why* a field is empty — this directly supports your unresolved gap G5.
- Store the **crop image path**, not image bytes, inside the database.

## 17. CSV output design

**Folder:** one main output folder (path to be chosen), for example `C:\Prodocs\CitationOCR_New\Output\`.
**File name:** `<BatchNumber>.csv`.
**One row per image.**

Recommended column order (metadata first, then the Excel's Sr No order):

| # | Column | # | Column |
|---|---|---|---|
| 1 | BatchNumber | 13 | Ethnicity |
| 2 | ImageNumber | 14 | YearOfVeh |
| 3 | CitationNo | 15 | Make |
| 4 | DateOfViolation | 16 | Model |
| 5 | Time | 17 | BodyStyle |
| 6 | AMPM | 18 | Color |
| 7 | Sex | 19 | VehicleType |
| 8 | Hair | 20 | Class |
| 9 | Eyes | 21 | Commercial |
| 10 | Height | 22 | Traffic |
| 11 | Weight | 23 | NonTraffic |
| 12 | Race | | |

That is 2 metadata columns + 21 extraction fields = **23 columns**.

Recommendations:
- **Header row:** include one (unless your downstream system forbids it — G12).
- **Encoding:** UTF-8; add a BOM if people open it directly in Excel.
- **Leading zeros warning:** Excel will turn `0230` into `230` and `071326` into `71326` when you simply double-click the file. The CSV itself is correct; this is how Excel *displays* it. Decide whether staff open it in Excel (then we may need a text-format workaround).
- **Safe writing:** write to a temporary file, check the row count equals the number of images in the batch, then rename to `<BatchNumber>.csv`. This prevents half-written files.
- **Re-runs:** if the CSV exists, keep the old one as `<BatchNumber>_v1.csv` (or refuse to overwrite) — your choice.
- **Companion files (optional):** a separate `<BatchNumber>_review_report.csv` listing flagged/unresolved fields, kept *outside* the main output so it never pollutes the delivery files.

## 18. Manual review and correction application

**Purpose:** Fix what the machine is unsure about, and give proof of every change.

**Recommended behaviour:**
- Shows the **cropped field image next to the machine's answer**, one field at a time or one image at a time; reviewer presses Enter to accept or types a correction.
- Review queue shows **only flagged fields** (low confidence, rule failure, caption not found, handwritten fields). Optionally a **random sample** of confident results (for example 2–5%) is also shown, to catch silent mistakes.
- Shows the **full image** with the field highlighted, with zoom.
- Keyboard-first design (fast for thousands of items).
- Check-box fields show the crop and big `0` / `1` buttons.
- Every correction is stored in `corrections` (who, when, old, new).
- A batch cannot be exported until every flagged field is resolved (or deliberately marked unreadable).
- Reviewer statistics (items/hour) to plan staffing.

**Technology:** Streamlit browser app for Phase 1; runs on one PC and can be opened by other staff on the office network. No internet involved.

## 19. Batch processing architecture

- **Trigger (initial):** you point the program at a batch folder (a simple command or button). Automatic folder-watching can be added later. FTP/SFTP is excluded for now, but the *Ingest* stage is designed as a separate piece so FTP can be plugged in later without touching the rest.
- **Queue:** the database holds a to-do list of images per batch.
- **Workers:** several worker processes each take one image at a time (parallel processing). A GPU, if used, is accessed by a limited number of workers.
- **Resilience:** per-image status in the database; if the PC restarts the batch resumes where it stopped; failures are retried a set number of times and then flagged.
- **Isolation:** each batch is independent; one bad batch never blocks another.
- **Order:** the images of different batches may be processed in parallel, but each CSV is written **only when its own batch is complete**.
- **Monitoring:** a simple status page/command: batches waiting, images done, flagged items, errors, estimated finish time.
- **Housekeeping:** logs, temporary crops cleanup, and a retention policy (G15).

## 20. Hardware requirements for 5,000 images per day

**Working assumptions (not from the spec):** processing within an 8-hour window; one page per image; typical TIFF 200–300 DPI. If any of these is wrong, the numbers change.

**Throughput needed:** 5,000 ÷ 8 h ≈ **625 images/hour ≈ 10.4 images/minute**, i.e. the system may spend about **5–6 seconds per image per worker if only one worker runs**; with 4 parallel workers about 23 seconds per image each. Peak days or late batches need headroom, so I recommend capacity for **2–3× the average**.

| Item | Minimum (printed-text-heavy, CPU only) | Recommended (handwriting + local AI model) |
|---|---|---|
| CPU | 8 cores modern (e.g. Ryzen 7 / Core i7) | 12–16 cores |
| RAM | 32 GB | 64 GB |
| GPU | none | **NVIDIA GPU, 16–24 GB VRAM** (e.g. RTX 4080/4090 class or a workstation card). NVIDIA is recommended because most local AI tools support it best. |
| Disk | 1 TB NVMe SSD | 2 TB NVMe SSD for working data + separate backup drive |
| Storage growth | TIFF size not known: typical black-and-white scans are tens to a few hundred KB, colour or high-DPI scans can be several MB. So **roughly 0.5 GB to 25 GB/day** — measure from real files. | Plan retention and backup (G15). |
| OS | Windows 11 Pro (what you have) | same |
| Network | Not needed for processing | Office LAN only for the review screen |
| Power/backup | UPS recommended | UPS recommended |
| Review desks | 2–4 ordinary PCs with a decent monitor (22"+); browser only | same |

**Honest note:** Whether CPU-only is enough depends entirely on which engine wins the bake-off and how many fields are handwritten. If the plan stays with printed-text engines on small crops, a good CPU machine can plausibly keep up. If a local vision-language model is needed for many fields, the GPU becomes necessary. **Do not buy hardware before the Phase 2 benchmark** — it will tell us the real seconds-per-image.

Also confirm what your current PC has (CPU, RAM, GPU, free disk); I have not inspected your machine.

## 21. Development phases and testing methodology

### 21.1 Phases (each ends with your approval before the next starts)

| Phase | Name | What happens | Output |
|---|---|---|---|
| **0** | Approval and clarification | You answer the Section 11 gaps and approve decisions in Section 23. Provide real sample TIFFs. | Approved blueprint v1.0 |
| **1** | Setup and sample intake | Create project folders, virtual environment, install approved packages, load sample images, build the "ground truth" answer sheet (a table of correct values typed by hand for ~300–500 images). | Working environment, labelled test set |
| **2** | OCR bake-off | Test candidate engines per field type on the labelled set; measure accuracy and speed; choose engines; confirm hardware. | Benchmark report + engine decision |
| **3** | Pipeline core | Ingest, clean-up, field locator, recognisers, rule engine (all spec rules in Section 3). | Command that processes one image |
| **4** | Database and CSV | Store results; build CSV exporter with safe writing and the naming convention. | Per-batch CSV |
| **5** | Batch engine | Parallel processing, resume, error handling, status reporting. | Process whole batch folders |
| **6** | Review application | Queue, crops, corrections, audit trail, export gate. | Review app v1 |
| **7** | Scale and hardening | Test with 5,000 images/day load; tune; backups; logging; documentation. | Production-ready candidate |
| **8** | User acceptance and go-live | Parallel run beside the current process; compare; sign-off. | Go-live decision |

### 21.2 Testing methodology

1. **Ground-truth test set:** staff type the correct value of every field for a representative set (cover all layouts, handwriting styles, poor scans, every check-box variant, images with missing Class/Vehicle Type/Traffic/NonTraffic, both AM/PM styles, both Race layouts). Keep a separate **never-tuned-on "final exam" set**.
2. **Per-field accuracy:** exact-match accuracy for each of the 21 fields (more useful than a single overall number), plus character error rate for free text.
3. **Rule tests (automatic):** unit tests for every rule in Section 3 — `2:30`→`0230`; bad date→`999999`; Sex `X`→blank; `C Non Com`→`C`; check box 0/1; Race/Ethnicity split; missing-field handling per your decision on G5.
4. **Confidence calibration:** check that "confident" answers really are right; set the review threshold so that wrong answers rarely slip through.
5. **Robustness tests:** skewed, faint, stamped-over, folded, blank, corrupt and duplicate TIFFs.
6. **Performance test:** run a simulated full day (5,000 images) and record time, CPU/GPU/RAM use.
7. **End-to-end test:** batch folder in → reviewed CSV out; verify file name, column order, row count and values against ground truth.
8. **Regression test:** re-run the labelled set after every change; no field accuracy may drop.
9. **Privacy test:** confirm no outgoing network traffic carries images (and optionally block the OCR machine's internet after setup).
10. **Parallel run (UAT):** during acceptance, run the OCR output beside your existing process and compare.
11. **Acceptance thresholds:** to be set by you (G13). I recommend setting them **per field**, with stricter targets for critical fields such as Citation No and Date.

## 22. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Handwriting accuracy lower than hoped | More manual review | Bake-off first; hybrid engines; review queue |
| Layouts vary more than the 99% rule suggests | Wrong crops | Caption-anchored locator; multi-layout test set; sample requests (G10, G11) |
| Spec gaps interpreted wrongly | Wrong CSV values | Resolve G1–G21 before coding |
| Library does not support Python 3.13 | Install problems | Virtual environment with a supported Python version |
| Hardware under-sized | Day's batches late | Benchmark before buying; 2–3× headroom |
| Excel strips leading zeros | Staff think values are wrong | Education / text-format workaround |
| Single PC failure | Work stops | Backups, resumable batches |

## 23. Decisions requiring your approval

**A. Business clarifications (Section 11):** G1 batch/image number meaning · G2 date format · G5 missing/illegible rule · G6 Commercial · G7 Traffic/NonTraffic location · G8 handwritten fields · G12 CSV details · G13 accuracy target · G14 review scope · G15 deadlines/retention · G16 free-text field formats.

**B. Technical approvals (recommendations):**
1. Approve the **local-only, hybrid** approach (printed reader + handwriting reader + check-box detector + rule engine) and the **Phase 2 bake-off** before choosing final engines.
2. Approve a Python **virtual environment**, and permission to use Python 3.11/3.12 inside it if libraries do not yet support 3.13.
3. Approve **open-source tools** (OpenCV, Pillow, PaddleOCR/Tesseract, PyTorch, etc.) and the **one-time internet download** of software and model files (no citation images are ever sent).
4. Approve **SQLite first** (PostgreSQL later if many simultaneous reviewers).
5. Approve **Streamlit** for the first review application.
6. Approve the CSV column order, header row and encoding in Section 17.
7. Approve **no hardware purchase** until the Phase 2 benchmark; and tell me your current PC specification.
8. Provide **real sample TIFFs** (including handwritten, check-box and missing-field examples) and a sample batch folder. Confirm they may be used for local testing only.
9. Approve the **phase plan** in Section 21 and the rule that no phase starts without your approval.


---

# APPROVED DECISION REGISTER — VERSION 1.0

**Status: APPROVED BY PROJECT OWNER — 18 November 2026**

This register records decisions confirmed during project clarification. If an earlier paragraph in this blueprint conflicts with this register, **this register is authoritative**. It does not mean that OCR accuracy has already been achieved; accuracy must be demonstrated by testing.

## A. Project scope, privacy and operating model

1. This is a **new project from scratch**. Do not reuse code, pilot results, OCR configurations, or decisions from any previous Citation OCR project.
2. All real citation images and OCR processing must remain on local computers. Do not upload images to cloud OCR, external AI services, or paid cloud APIs. One-time local software/model downloads are permitted; actual citation images stay local.
3. Initial input is locally available batch folders. FTP/SFTP receiving is deferred to a later phase.
4. Develop and benchmark on the current PC first. Production hardware will be decided only after performance benchmarking; **do not purchase hardware before the benchmark**.
5. No central company server is part of the initial setup.
6. OCR Extraction is an unattended extraction-and-export application. It must not stop for human review or require manual intervention before generating the batch CSV. A separate QC application will be planned as a later, standalone application to review extracted fields against original images.
7. Preserve image-to-output mapping, raw OCR text, normalized values, field status, confidence (where available), engine/version details, and processing logs to support the future QC application.

## B. Input and metadata rules

- Each batch is a folder. **BatchNumber** is taken from the batch folder name.
- **ImageNumber** is the original TIFF filename without its extension.
- Original TIFF files must never be modified.
- The application processes batches independently and produces one CSV per batch.

## C. Field extraction and normalization rules

| Field | Approved rule |
|---|---|
| CitationNo | Read both top-right and bottom-right (below barcode reader) locations when available. If values match, use the matching value. If they differ, use the top-right value and log the mismatch. If only one is readable/available, use it and log the other location as unavailable. If neither is readable, leave blank and log extraction failure. |
| DateOfViolation | Output six digits in **MMDDYY** format (example `071326`). Validate that it is a real calendar date. Missing, illegible, or invalid/impossible date → `999999`. |
| Time | Four digits, no colon, 12-hour clock. Examples: `2:30` → `0230`; `8:07` → `0807`; `12:05` → `1205`. |
| AMPM | AM checkbox or AM/A notation → `A`; PM checkbox or PM/P notation → `P`; missing or ambiguous → blank. |
| Sex | Case-insensitive M/m → `M`; F/f → `F`; any other value → blank. |
| Hair, Eyes, Make, Model, BodyStyle, Color, VehicleType | Remove punctuation such as apostrophes/quotation marks and remove unit/descriptive text where applicable. Preserve meaningful letters, numbers and abbreviations; do not expand abbreviations. |
| Height | Remove punctuation/separators. Example `5'11\"` → `511`. |
| Weight | Remove units/descriptive text. Example `216 lbs` → `216`. |
| Race / Ethnicity | If caption is Race/Ethnicity and two letters are present (e.g. `HE`), first letter → Race and second → Ethnicity. If only one letter is present, store it in Race and leave Ethnicity blank. If caption is Race only, store the value in Race and leave Ethnicity blank. |
| YearOfVeh | Always two digits. Four-digit year → last two digits (`2018` → `18`, `1999` → `99`, `2008` → `08`); two-digit input remains two digits. |
| Class | First alphabetic character only. Examples: `C Non Com` → `C`; `D Commercial` → `D`. |
| Commercial | Checked checkbox → `Y`; unchecked checkbox → `N`. If a text value is present, Y/YES → `Y`; N/NO → `N`. Missing or illegible → blank. |
| Traffic | Independent checkbox field: checked → `1`; unchecked → `0`. |
| NonTraffic | Independent checkbox field: checked → `1`; unchecked → `0`. It is independent of Traffic; both may be checked or unchecked. |

**General missing/illegible policy:** Successful extraction → save the extracted value. Missing field, absent field, or present-but-illegible value → blank, except DateOfViolation which must be `999999`. OCR must continue and export; no human review gate.

**Layout strategy:** Printed captions and caption-to-value association are the primary field-location method because approximately 99% of formats have printed captions above values. Support multiple layouts. Use fixed-coordinate fallback only where useful and validated for a known layout.

## D. CSV export specification

- Output folder: `C:\\Prodocs\\CitationOCR_New\\Output\\Batch_CSV` (amended by the owner on 2026-11-30, see section H; the original v1.0 text named the `Output\` folder).
- File name: `<BatchNumber>.csv`.
- One row per TIFF image; include a header row.
- Encoding: UTF-8 with BOM.
- Exactly 23 columns in this order:

| # | Column |
|---:|---|
| 1 | BatchNumber |
| 2 | ImageNumber |
| 3 | CitationNo |
| 4 | DateOfViolation |
| 5 | Time |
| 6 | AMPM |
| 7 | Sex |
| 8 | Hair |
| 9 | Eyes |
| 10 | Height |
| 11 | Weight |
| 12 | Race |
| 13 | Ethnicity |
| 14 | YearOfVeh |
| 15 | Make |
| 16 | Model |
| 17 | BodyStyle |
| 18 | Color |
| 19 | VehicleType |
| 20 | Class |
| 21 | Commercial |
| 22 | Traffic |
| 23 | NonTraffic |

## E. Accuracy acceptance criteria

- **Formal acceptance target:** at least **90% exact-match accuracy for each individual extracted field**, measured separately across the 21 extraction fields. An overall average cannot hide a field that falls below target.
- **Initial development expectation:** 85–90%, with the objective of reaching or exceeding 90% per field.
- Accuracy is not guaranteed by this document. It must be measured against a manually prepared ground-truth dataset containing correct answers.
- Report field-level accuracy separately. Report checkbox fields Commercial, Traffic and NonTraffic separately.
- Keep a final holdout test set that is not used to tune the OCR system.

## F. Revised phase sequence and approval gates

The phase plan below supersedes any earlier phase descriptions that imply the OCR extraction application must contain a human review step.

| Phase | Name | Work and deliverable | Approval gate |
|---|---|---|---|
| 0 | Requirements baseline | This approved blueprint v1.0 and decision register. | **Approved — complete.** |
| 1 | Environment and sample preparation | Inspect the project folder and local TIFF samples; prepare a ground-truth sheet; create an isolated Python environment; install only packages explicitly approved after compatibility checks. | Owner approves setup and package list before installation. |
| 2 | OCR engine evaluation | Compare suitable local printed-text, handwriting and checkbox approaches using the labelled sample set. Measure field accuracy and processing speed. | Owner approves engine choice after reviewing benchmark. |
| 3 | Extraction pipeline | Build image loading, preprocessing, caption detection, value association, OCR, checkbox detection and field normalization. | Owner approves single-image test results. |
| 4 | Batch and CSV output | Add batch-folder processing, metadata mapping, logs, resumability and the 23-column CSV export. | Owner approves sample batch CSV. |
| 5 | Performance and reliability | Test batch sizes and daily throughput; measure CPU/RAM/GPU; harden error handling and restart behaviour. | Owner approves production-readiness recommendation. |
| 6 | Separate QC application planning/build | Design and build a standalone QC tool that compares extracted values with source images. This is not part of the OCR extraction workflow and must not block CSV generation. | Separate approval required before QC development. |
| 7 | User acceptance and deployment | Run representative batches locally, compare results with ground truth and existing business process, document operating procedure. | Owner signs off before go-live. |

## G. Current status and next action

- Requirements baseline: **approved**.
- Accuracy target: **approved**.
- Application code: **not started**.
- Python packages for this project: **not installed**.
- OCR engine: **not selected**; selection waits for the Phase 2 benchmark.
- Production hardware: **not selected**; selection waits for benchmarking.

**Next action:** begin Phase 1 with a read-only check of the project folders, Python installation and sample TIFF availability. Then propose the virtual environment and package list for owner approval before installing anything.

---

## H. Amendments after v1.0 (owner-approved)

These amendments take precedence over the text above where they differ.

| Date | Amendment |
|---|---|
| 2026-11-30 | The CSV output folder is `C:\Prodocs\CitationOCR_New\Output\Batch_CSV`. This replaces the `Output\` target in section D. |
| 2026-11-30 | The sample batch was revised to 110 TIFFs (18 removed on purpose). |
| 2026-12-02 | The 110 images are 11 samples of 10 (`SAMPLE_<n>_<1-10>.TIF`). The Phase 1 document-type inventory is sample-wise: the first image of each sample is classified (document type, certainty, 21-field Present / Absent / Undetermined checklist) and the other nine inherit its answers unless flagged as different. Inherited answers are for the inventory only. OCR still processes every TIFF independently, and every TIFF keeps its own ImageNumber and CSV row. The 23-column CSV is unchanged. |
| 2026-12-02 | The Phase 1 inventory was installed in `Testing\Phase1_Inventory` and validated read-only: 11 groups of 10, 11 representatives classified, 110 TIFF fingerprints unchanged. Section G above is superseded by the "Current status" and "Immediate next task" sections of `CLAUDE.md`. |
| 2026-12-02 | Owner decisions on the inventory: samples 2 and 4 were confirmed with evidence, so all 11 representatives are Confirmed. Race stays Undetermined for samples 8-11. |

---

*End of approved decision register — Prodocs Citation OCR Blueprint v1.0, with amendments in section H.*


