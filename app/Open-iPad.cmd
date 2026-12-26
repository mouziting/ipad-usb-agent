@echo off
"%~dp0..\work\v\Scripts\python.exe" "%~dp0bridge.py"
if errorlevel 1 pause
