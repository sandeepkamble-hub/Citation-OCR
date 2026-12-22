"""Fixed settings of the Citation OCR application: paths, the 23 approved CSV columns, model files."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Packaged program: Output and Logs sit beside the program. From source: in the project folder.
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT
INCOMING_DIR = ROOT / "Input" / "Incoming_Batches"
COMPANY_NAME = "Prodocs Solutions Limited"
# The shared working folder on every PC (owner, 2026-12-08). Images\<batch>, OCR Output\<date>\<batch>.csv,
# QC Over\<date>\<batch>_QC_Over.csv. Logs holds the internal OCR details (personal data: keep on company PCs).
CITATIONS_ROOT = Path("C:/Citations_new")
DATA_DIR = CITATIONS_ROOT
# Central folder of the company network (owner, 2026-12-22): Final Output, Images and OCR Output of the batches that are
# quality checked. Only the Accuracy Analysis application can read from it (as a second source next to the local folder).
CENTRAL_ROOT = Path(r"\\172.20.1.152\Citation_OCR_Process\Quality Check")
IMAGES_DIR = DATA_DIR / "Images"
PRODUCTION_CSV_DIR = DATA_DIR / "OCR Output"
QC_OVER_DIR = DATA_DIR / "QC Over"
FINAL_OUTPUT_DIR = DATA_DIR / "Final Output"
LOG_DIR = DATA_DIR / "Logs"
TEST_OUTPUT_DIR = ROOT / "Testing" / "App_Test_Output"
VENV_DIR = ROOT / ".venv"

# Approved column order (CLAUDE.md). Do not change without owner approval.
COLUMNS = (
    "BatchNumber", "ImageNumber", "CitationNo", "DateOfViolation", "Time", "AMPM", "Sex", "Hair", "Eyes",
    "Height", "Weight", "Race", "Ethnicity", "YearOfVeh", "Make", "Model", "BodyStyle", "Color", "VehicleType",
    "Class", "Commercial", "Traffic", "NonTraffic",
)
NO_DATE = "999999"
PHASE_FOLDER = "Phase 1"        # owner 2026-12-16: the CSVs are saved in <output folder>\<date>\<phase>\
CSV_PHASE_SUFFIX = "_Phase 1"   # owner 2026-12-14: a finished Phase 1 batch is saved as <BatchName>_Phase 1.csv
DATE_FOLDER_FORMAT = "%Y-%m-%d"   # the CSV is saved in <output folder>\<this date>\<BatchName>.csv
DOCUMENT_TYPE_DEFAULT = "unclassified"   # internal records only; never a CSV column

# OCR settings proven in Phase 1a ("side2000_clson").
MAX_SIDE, MIN_SIDE = 2000, 30
REQUIRED_VERSIONS = {"rapidocr": "3.10.0", "onnxruntime": "1.32.0"}
# Fields the handwriting step reads (measured on a small hand-checked sample: these gave useful readings; the free-text
# fields Hair, Eyes, Make, Model, BodyStyle and Color were mostly wrong, so they stay with the printed OCR).
HANDWRITING_FIELDS = ("DateOfViolation", "Time", "Sex", "Height", "YearOfVeh")
MODELS = {  # role: (file name, SHA-256)
    "Det": ("PP-OCRv6_det_small.onnx", "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f"),
    "Cls": ("ch_ppocr_mobile_v2.0_cls_mobile.onnx", "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c"),
    "Rec": ("PP-OCRv6_rec_small.onnx", "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884"),
}


def default_workers():
    """Images read at the same time. A 2-core / 4-thread PC gains only about 1.2x from two workers (measured
    2026-12-09), so it keeps 1; a bigger CPU uses about half of its threads, at most 8."""
    import os
    threads = os.cpu_count() or 1
    return 1 if threads <= 4 else min(8, threads // 2)
