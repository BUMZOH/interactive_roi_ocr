@echo off

REM Move current directory
cd /d "%~dp0"


REM Run application using global environment
REM python main.py

REM Run application using virtual environment
.venv\Scripts\python.exe main.py


REM Development mode: Always pause
REM pause

REM Release mode: Pause only if an error occurs
if errorlevel 1 pause