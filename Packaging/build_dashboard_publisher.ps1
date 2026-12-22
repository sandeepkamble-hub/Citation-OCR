# Builds the Dashboard Publisher into C:\Citations_new\EXE\Citation_Dashboard_Publisher (console program, keep its window open).
# Run from the project folder (not from inside EXE):  powershell -File C:\Prodocs\CitationOCR_New\Packaging\build_dashboard_publisher.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py   = Join-Path $root '.venv\Scripts\python.exe'
$src  = Join-Path $root 'Source_Code'
$work = Join-Path $env:TEMP 'citation_dashboard_pybuild'
$out  = 'C:\Citations_new\EXE'
New-Item -ItemType Directory -Force $out, $work | Out-Null
& $py -B -m PyInstaller --noconfirm --clean --onedir --console --name Citation_Dashboard_Publisher `
  --distpath $out --workpath "$work\work" --specpath $work `
  --paths "$src\core" --paths "$src\review_application" --paths "$src\accuracy_analysis" `
  --hidden-import app_config --hidden-import qc_core --hidden-import qc_batches `
  --hidden-import accuracy_core --hidden-import speed_core --hidden-import volume_core `
  --hidden-import xlrd --hidden-import openpyxl `
  --add-data "$src\accuracy_analysis\assets;assets" `
  --exclude-module onnxruntime --exclude-module rapidocr --exclude-module cv2 --exclude-module numpy --exclude-module tkinter `
  "$src\accuracy_analysis\dashboard_publisher.py"
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
Write-Host "Built: $out\Citation_Dashboard_Publisher"
