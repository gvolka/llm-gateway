@echo off
setlocal
set "PYTHONPATH=%~dp0"
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
rem -P keeps modules in the current folder from shadowing ours
"%PY%" -P -m llmgate %*
