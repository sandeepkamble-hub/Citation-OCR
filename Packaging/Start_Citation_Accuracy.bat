@echo off
echo Preparing Prodocs Citation Accuracy Analysis. This takes about 30 seconds the first time - please wait...
rem Removes Windows' "downloaded file" block from this folder (fixes "Failed to load Python DLL"), then starts the program.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%~dp0' -Recurse | Unblock-File"
start "" "%~dp0Citation_Accuracy.exe"
