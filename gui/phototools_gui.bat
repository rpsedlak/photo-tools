@echo off
setlocal
where py >nul 2>nul
if not errorlevel 1 (
    py -3 "%~dp0phototools_gui.py" %*
) else (
    python "%~dp0phototools_gui.py" %*
)
