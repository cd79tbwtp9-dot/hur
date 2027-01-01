@echo off
cd /d %~dp0
if not exist .venv py -m venv .venv
.venv\Scripts\python -c "import PySide6,geographiclib,xlrd,openpyxl,matplotlib,pandas" 2>nul || .venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
pause
