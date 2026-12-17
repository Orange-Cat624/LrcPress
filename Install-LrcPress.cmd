@echo off
setlocal
chcp 65001 >nul
set "PS1=%~dp0installer\install.ps1"
set "REMOTE_PS1="
if exist "%PS1%" goto :run
set "REMOTE_PS1=%TEMP%\LrcPress-bootstrap-%RANDOM%-%RANDOM%.ps1"
echo 正在从 GitHub 获取 LrcPress 安装脚本...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; try { Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/Orange-Cat624/LrcPress/main/installer/install.ps1' -OutFile $env:REMOTE_PS1 -ErrorAction Stop } catch { Write-Host ('无法下载安装脚本：' + $_.Exception.Message); exit 1 }"
if errorlevel 1 goto :failed
set "PS1=%REMOTE_PS1%"
:run
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%PS1%" %*
set "RC=%ERRORLEVEL%"
if defined REMOTE_PS1 del /q "%REMOTE_PS1%" >nul 2>&1
if not "%RC%"=="0" goto :failed
endlocal & exit /b 0
:failed
echo.
echo 安装没有完成。请保留上面的错误信息，以便排查或改用 README 里的手动安装方法。
pause
endlocal & exit /b 1
