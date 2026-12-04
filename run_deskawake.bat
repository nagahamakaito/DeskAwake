@echo off
setlocal
cd /d "%~dp0"

set "PYTHONW_EXE="

for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%~fD\pythonw.exe" (
        set "PYTHONW_EXE=%%~fD\pythonw.exe"
    )
)

if not defined PYTHONW_EXE (
    for /f "delims=" %%P in ('where pythonw 2^>nul') do (
        echo %%P | findstr /i "WindowsApps" >nul
        if errorlevel 1 (
            set "PYTHONW_EXE=%%P"
            goto :launch
        )
    )
)

:launch
if defined PYTHONW_EXE (
    start "" "%PYTHONW_EXE%" "%~dp0main.py" %*
    exit /b 0
)

echo Python (pythonw.exe) が見つかりませんでした。
pause
exit /b 1
