# Builds the shareable program into C:\Citations_new\EXE\Citation_OCR (replaces that folder's contents).
# Run from anywhere:  powershell -File C:\Prodocs\CitationOCR_New\Packaging\build_exe.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py   = Join-Path $root '.venv\Scripts\python.exe'
$src  = Join-Path $root 'Source_Code'
$work = Join-Path $env:TEMP 'citation_ocr_pybuild'
$out  = 'C:\Citations_new\EXE'
New-Item -ItemType Directory -Force $out, $work | Out-Null
# The Phase 3 master list stays on each user's PC (C:\Citations_new\Valid Code list). The program reads it on every run.
# A fallback copy (phase3_codes.json, never on GitHub) is packed only when it exists on the build PC.
$phase3Copy = @()
if (Test-Path "$src\core\phase3_codes.json") { $phase3Copy = @('--add-data', "$src\core\phase3_codes.json;.") }
& $py -B -m PyInstaller --noconfirm --clean --onedir --windowed --name Citation_OCR `
  --distpath $out --workpath "$work\work" --specpath $work `
  --paths "$src\core" --paths "$src\ocr_engine" --paths "$src\field_extraction" --paths "$src\validation" `
  --paths "$src\batch_processing" --paths "$src\image_processing" --paths "$root\Testing\Evaluation\Phase1b\src" `
  --hidden-import app_config --hidden-import engine --hidden-import run_batch --hidden-import csv_writer `
  --hidden-import checks --hidden-import section --hidden-import extractor --hidden-import captions --hidden-import normalization `
  --hidden-import line_budget --hidden-import page_split --hidden-import chp_layout --hidden-import checkbox --hidden-import code_lists --hidden-import cell_reread --hidden-import phase3_lists --hidden-import phase3_regions --hidden-import phase3 --hidden-import phase3_boxes --hidden-import phase3_step --hidden-import phases --hidden-import openpyxl --hidden-import field_scoring --hidden-import PIL.ImageTk --hidden-import gloss_style `
  --add-data "$src\batch_processing\assets;assets" --add-data "$src\core\valid_codes.json;." @phase3Copy `
  --exclude-module torch --exclude-module transformers --exclude-module sentencepiece `
  --collect-all rapidocr --copy-metadata rapidocr --copy-metadata onnxruntime `
  "$src\batch_processing\citation_ocr_app.py"
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
Copy-Item "$PSScriptRoot\README_TEAM.txt", "$PSScriptRoot\Start_Citation_OCR.bat" "$out\Citation_OCR\"
Write-Host "Built: $out\Citation_OCR"
