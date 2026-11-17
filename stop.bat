@echo off
chcp 65001 >nul
rem Останавливает серверы соцсети: всё, что слушает порты 8000 (бэкенд) и 5173-5180 (фронтенд).
echo Останавливаю старые серверы...
powershell -NoProfile -Command "$ports = @(8000) + (5173..5180); Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $ports -contains $_.LocalPort } | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"
timeout /t 1 /nobreak >nul
echo Готово.
