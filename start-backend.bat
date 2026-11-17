@echo off
chcp 65001 >nul
title Соцсеть: бэкенд
cd /d "%~dp0backend"

if not exist .venv (
    echo Создаю виртуальное окружение Python...
    python -m venv .venv
)
echo Папка backend: %CD%
echo Сборка: roost-0.3-privacy

echo Проверяю библиотеки...
"%CD%\.venv\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo Ошибка установки зависимостей.
    pause
    exit /b 1
)

echo.
echo Бэкенд запускается: http://127.0.0.1:8000/docs
echo Не закрывайте это окно, пока работаете с сайтом.
echo.
"%CD%\.venv\Scripts\python.exe" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
pause
