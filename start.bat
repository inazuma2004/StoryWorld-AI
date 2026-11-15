@echo off
title StoryWorld AI - Launcher
cd /d "%~dp0"

echo =======================================================
echo              StoryWorld AI - Demarrage
echo =======================================================
echo.

REM 1. Lancement de l'API FastAPI (Backend)
echo [*] Demarrage de l'API Backend sur http://localhost:8000 ...
start "StoryWorld - Backend API" cmd /k ".\.venv\Scripts\python.exe -m uvicorn storyworld.api.main:app --host 0.0.0.0 --port 8000 --reload"

REM 2. Lancement du Frontend React (Vite)
echo [*] Demarrage du Frontend Vite sur http://localhost:5173 ...
start "StoryWorld - Frontend" cmd /k "npm --prefix frontend run dev"

echo.
echo =======================================================
echo   Services en cours d'execution :
echo   - Backend API  : http://localhost:8000/docs
echo   - Frontend Web : http://localhost:5173
echo =======================================================
echo.
pause
