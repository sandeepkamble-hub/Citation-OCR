# Builds the QC program into C:\Citations_new\EXE\Citation_QC (replaces that folder's contents).
# Run:  powershell -File C:\Prodocs\CitationOCR_New\Packaging\build_qc_exe.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py   = Join-Path $root '.venv\Scripts\python.exe'
$src  = Join-Path $root 'Source_Code'
$work = Join-Path $env:TEMP 'citation_qc_pybuild'
$out  = 'C:\Citations_new\EXE'
New-Item -ItemType Directory -Force $out, $work | Out-Null
& $py -B -m PyInstaller --noconfirm --clean --onedir --windowed --name Citation_QC `
  --distpath $out --workpath "$work\work" --specpath $work `
  --paths "$src\core" --paths "$src\review_application" `
  --hidden-import app_config --hidden-import qc_core --hidden-import PIL.ImageTk `
  --add-data "$src\review_application\assets;assets" `
  --exclude-module onnxruntime --exclude-module rapidocr --exclude-module cv2 --exclude-module numpy `
  "$src\review_application\qc_app.py"
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
Copy-Item "$PSScriptRoot\README_QC_TEAM.txt" "$out\Citation_QC\README_TEAM.txt"
Copy-Item "$PSScriptRoot\Start_Citation_QC.bat" "$out\Citation_QC\"
Write-Host "Built: $out\Citation_QC"
