# Builds the Citation Learning program into C:\Citations_new\EXE\Citation_Learning (replaces that folder's contents only).
# Run from the project folder (not from inside EXE):  powershell -File C:\Prodocs\CitationOCR_New\Packaging\build_learning_exe.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py   = Join-Path $root '.venv\Scripts\python.exe'
$src  = Join-Path $root 'Source_Code'
$work = Join-Path $env:TEMP 'citation_learning_pybuild'
$out  = 'C:\Citations_new\EXE'
New-Item -ItemType Directory -Force $out, $work | Out-Null
& $py -B -m PyInstaller --noconfirm --clean --onedir --windowed --name Citation_Learning `
  --distpath $out --workpath "$work\work" --specpath $work `
  --paths "$src\core" --paths "$src\image_processing" --paths "$src\layout_learning" `
  --hidden-import app_config --hidden-import layout_learner --hidden-import page_split --hidden-import PIL.ImageTk `
  --add-data "$src\accuracy_analysis\assets;assets" `
  --exclude-module onnxruntime --exclude-module rapidocr --exclude-module torch --exclude-module transformers `
  "$src\layout_learning\learning_app.py"
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
Copy-Item "$PSScriptRoot\README_LEARNING_TEAM.txt" "$out\Citation_Learning\README_TEAM.txt"
Copy-Item "$PSScriptRoot\Start_Citation_Learning.bat" "$out\Citation_Learning\"
Write-Host "Built: $out\Citation_Learning"
