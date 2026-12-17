@echo off
setlocal
set "PY=C:\a7iv\a7iv-open-gate-test\windows\.venv\Scripts\python.exe"
if not exist "%PY%" (
 echo Missing Windows kit Python: "%PY%"
 pause
 exit /b 2
)
"%PY%" -I -B "%~dp0clear_og.py" %*
set "RESULT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RESULT%
