# Builds the Accuracy Analysis program into C:\Citations_new\EXE\Citation_Accuracy (replaces that folder's contents).
# Run from the project folder (not from inside EXE):  powershell -File C:\Prodocs\CitationOCR_New\Packaging\build_accuracy_exe.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py   = Join-Path $root '.venv\Scripts\python.exe'
$src  = Join-Path $root 'Source_Code'
$work = Join-Path $env:TEMP 'citation_accuracy_pybuild'
$out  = 'C:\Citations_new\EXE'
New-Item -ItemType Directory -Force $out, $work | Out-Null
& $py -B -m PyInstaller --noconfirm --clean --onedir --windowed --name Citation_Accuracy `
  --distpath $out --workpath "$work\work" --specpath $work `
  --paths "$src\core" --paths "$src\review_application" --paths "$src\accuracy_analysis" `
  --hidden-import app_config --hidden-import qc_core --hidden-import qc_batches --hidden-import qc_app `
  --hidden-import accuracy_core --hidden-import speed_core --hidden-import volume_core `
  --hidden-import xlrd --hidden-import openpyxl --hidden-import PIL.ImageTk `
  --add-data "$src\accuracy_analysis\assets;assets" --add-data "$src\review_application\assets;assets" `
  --exclude-module onnxruntime --exclude-module rapidocr --exclude-module cv2 --exclude-module numpy `
  "$src\accuracy_analysis\accuracy_app.py"
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
Copy-Item "$PSScriptRoot\README_ACCURACY_TEAM.txt" "$out\Citation_Accuracy\README_TEAM.txt"
Copy-Item "$PSScriptRoot\Start_Citation_Accuracy.bat" "$out\Citation_Accuracy\"
Write-Host "Built: $out\Citation_Accuracy"
