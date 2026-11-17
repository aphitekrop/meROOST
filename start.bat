@echo off
chcp 65001 >nul
rem Запускает бэкенд и фронтенд в двух отдельных окнах и открывает сайт.
rem Чтобы остановить: закройте окна "Соцсеть: бэкенд" и "Соцсеть: фронтенд" или запустите stop.bat.

rem Сначала гасим то, что могло остаться от прошлых запусков.
call "%~dp0stop.bat"

start "Соцсеть: бэкенд" cmd /k "%~dp0start-backend.bat"
start "Соцсеть: фронтенд" cmd /k "%~dp0start-frontend.bat"

echo Ждём, пока сайт запустится (при первом запуске может занять пару минут)...
rem Одна команда PowerShell ждёт до 3 минут, проверяя сайт раз в секунду.
powershell -NoProfile -Command "for ($i = 0; $i -lt 180; $i++) { try { Invoke-WebRequest http://127.0.0.1:5173 -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { Start-Sleep -Seconds 1 } }; exit 1"
if errorlevel 1 goto fail

start http://127.0.0.1:5173
exit /b

:fail
echo.
echo Сайт так и не запустился. Посмотрите окно "Соцсеть: фронтенд" - там будет ошибка.
pause
