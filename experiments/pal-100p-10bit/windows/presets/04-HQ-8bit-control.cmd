@echo off
cd /d "%~dp0"
"..\a7iv-open-gate-test\windows\.venv\Scripts\python.exe" -B preset.py C
if errorlevel 1 echo FAILED - do not record until checked.
pause
