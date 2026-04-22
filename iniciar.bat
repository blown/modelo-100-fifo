@echo off
title Lanzador de Aplicacion Modelo 100 FIFO

echo ==============================================
echo   Iniciando Modelo 100 FIFO...
echo ==============================================
echo.

echo [1/2] Iniciando el Backend (Python FastAPI)...
start "Backend API" cmd /k "cd app\backend && python main.py"

echo [2/2] Iniciando el Frontend (React/Vite)...
start "Frontend UI" cmd /k "cd app\frontend && npm run dev"

echo.
echo Esperando unos segundos a que los servidores arranquen...
timeout /t 4 /nobreak >nul

echo Abriendo el navegador...
start http://localhost:5173

echo.
echo ¡Listo! Puedes dejar las dos ventanas negras abiertas mientras usas la aplicacion.
echo.
pause
