@echo off
chcp 65001 >nul
rem Обновить соцсеть на сервере текущей версией из этой папки.
rem Просто дважды щёлкните этот файл. IP сервера спросит один раз и запомнит
rem (в файле deploy\server.txt). Если настроен вход по SSH-ключу — пароль не нужен.
setlocal
cd /d "%~dp0"
set "CFG=deploy\server.txt"
set "PKG=%TEMP%\socnet-update.tgz"

if exist "%CFG%" goto have_server
set /p SERVER=IP-адрес сервера (например 31.59.41.195): 
if "%SERVER%"=="" goto fail
>"%CFG%" echo %SERVER%
goto go
:have_server
set /p SERVER=<"%CFG%"

:go
echo.
echo [1/3] Упаковываю проект...
tar -czf "%PKG%" --exclude=node_modules --exclude=.venv --exclude=__pycache__ --exclude=.pytest_cache --exclude=*.db --exclude=uploads --exclude=.env --exclude=vapid.json --exclude=server.txt backend frontend deploy README.md
if errorlevel 1 goto fail

echo [2/3] Отправляю на сервер %SERVER% (может спросить пароль root)...
scp "%PKG%" root@%SERVER%:/root/socnet-update.tgz
if errorlevel 1 goto fail

echo [3/3] Устанавливаю (3-5 минут, перед обновлением делается резервная копия)...
ssh -t root@%SERVER% "rm -rf /root/socnet && mkdir -p /root/socnet && tar -xzf /root/socnet-update.tgz -C /root/socnet && find /root/socnet/deploy -type f -exec sed -i 's/\r$//' {} + && bash /root/socnet/deploy/update.sh"
if errorlevel 1 goto fail

del "%PKG%" >nul 2>&1
echo.
echo Готово! Обновите страницу сайта.
pause
exit /b 0

:fail
echo.
echo Не получилось — посмотрите сообщения выше.
echo Другой сервер? Удалите файл deploy\server.txt и запустите снова.
pause
exit /b 1
