@echo off
setlocal
chcp 65001 >nul
set "LOCAL_PS1=%~dp0installer\install.ps1"
if exist "%LOCAL_PS1%" (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%LOCAL_PS1%" %*
) else (
    echo 正在从 GitHub 获取 LrcPress 安装脚本...
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; try { $s=(Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/Orange-Cat624/LrcPress/main/installer/install.ps1').Content } catch { Write-Host ('无法下载安装脚本：' + $_.Exception.Message); exit 1 }; & ([scriptblock]::Create($s))"
)
if errorlevel 1 (
    echo.
    echo 安装没有完成。请保留上面的错误信息，以便排查或改用 README 里的手动安装方法。
    pause
)
endlocal
