@echo off
chcp 65001 >nul
title Соцсеть: бэкенд
cd /d "%~dp0backend"

if not exist .venv (
    echo Создаю виртуальное окружение Python...
    python -m venv .venv
)
call .venv\Scripts\activate.bat

echo Проверяю библиотеки...
python -m pip install -q -r requirements.txt

echo.
echo Бэкенд запускается: http://127.0.0.1:8000/docs
echo Не закрывайте это окно, пока работаете с сайтом.
echo.
uvicorn app.main:app --reload
pause
