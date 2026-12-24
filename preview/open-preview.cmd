@echo off
title Tablet preview (keep this window open)
cd /d "%~dp0"
echo Opening the tablet preview. Closing this window closes the preview.
wsl.exe -d Alpine -- sh ./run.sh
pause
