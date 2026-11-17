@echo off
chcp 65001 >nul
title Соцсеть: фронтенд
cd /d "%~dp0frontend"

echo Папка frontend: %CD%
echo Сборка: roost-2026-11-17.2

rem Проверяем зависимости и при обновлении поверх старого node_modules.
echo Проверяю зависимости фронтенда...
call npm install --prefer-offline --no-audit --no-fund
if errorlevel 1 (
    echo Не удалось установить зависимости. Проверьте сообщения npm выше.
    pause
    exit /b 1
)

echo.
echo Сайт запускается: http://127.0.0.1:5173
echo Не закрывайте это окно, пока работаете с сайтом.
echo.
call npm run dev
pause
