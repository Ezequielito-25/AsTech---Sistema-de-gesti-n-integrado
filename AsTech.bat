@echo off
title AsTech
rem Se ubica sola en la carpeta donde esta este archivo (no depende de la ruta).
cd /d "%~dp0"
rem Si quedo abierto un servidor anterior (por ejemplo, de otro dia), lo cierra para usar siempre la version actual.
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":8501 .*LISTENING"') do taskkill /f /t /pid %%p >nul 2>&1
start "AsTech servidor" /min cmd /c "python -m streamlit run app.py --server.headless true --server.port 8501"
timeout /t 6 /nobreak >nul
start "" "http://localhost:8501"
