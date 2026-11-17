@echo off
chcp 65001 >nul
set "ROOST_ROOT=%~dp0"
echo Останавливаю только процессы Roost из этой папки на портах 8000 и 5173...
powershell -NoProfile -Command "$root = [IO.Path]::GetFullPath($env:ROOST_ROOT).TrimEnd([IO.Path]::DirectorySeparatorChar); Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in 8000,5173 } | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { $process = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_); if ($process.CommandLine -and $process.CommandLine.IndexOf($root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase) -ge 0) { Stop-Process -Id $_ -ErrorAction Continue } else { Write-Host ('Процесс ' + $_ + ' не подтверждён как эта копия Roost; оставлен работающим.') } }"
echo Для обычной остановки можно нажать Ctrl+C в окнах backend и frontend.
pause
