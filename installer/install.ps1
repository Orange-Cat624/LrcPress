# SPDX-License-Identifier: GPL-3.0-only
# One-click installer for LrcPress (Windows 10/11 x64).
# Run through Install-LrcPress.cmd, or directly with Windows PowerShell 5.1.

[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'LrcPress'),
    [switch]$SkipFidelityModels,
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Repo = 'Orange-Cat624/LrcPress'
$Branch = 'main'
$SourceZipUrl = "https://codeload.github.com/$Repo/zip/refs/heads/$Branch"
$WhisperJavVersion = '1.10.4'
$WhisperJavInstallerUrl = "https://github.com/meizhong986/WhisperJAV/releases/download/v$WhisperJavVersion/WhisperJAV-$WhisperJavVersion-Windows-x86_64.exe"
$WhisperJavInstallerSha256 = 'ca5e916c4fc40b9180125091a17ecbe37c7549a80dd0f51aed30485abd041c29'
$OpenAiWhisperUrl = 'https://openaipublic.azureedge.net/main/whisper/models/81f7c96c852ee8fc832187b0132e569d6c3065a3252ed18e56effd0b6a73e524/large-v2.pt'
$OpenAiWhisperSha256 = '81f7c96c852ee8fc832187b0132e569d6c3065a3252ed18e56effd0b6a73e524'
$OpenAiWhisperSize = 3086999982

function Write-Step {
    param([string]$Message)
    Write-Host ''
    Write-Host "== $Message ==" -ForegroundColor Cyan
}

function Get-UsableProxy {
    try {
        $settings = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction Stop
        if ([int]$settings.ProxyEnable -ne 1 -or -not $settings.ProxyServer) { return $null }
        $server = [string]$settings.ProxyServer
        if ($server -match '=') {
            $parts = @{}
            foreach ($part in ($server -split ';')) {
                if ($part -match '^([^=]+)=(.+)$') { $parts[$Matches[1]] = $Matches[2] }
            }
            $server = $parts['https']
            if (-not $server) { $server = $parts['http'] }
        }
        if (-not $server) { return $null }
        if ($server -notmatch '://') { $server = 'http://' + $server }
        return $server
    } catch {
        return $null
    }
}

function Get-CurlExe {
    $command = Get-Command curl.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $builtin = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (Test-Path -LiteralPath $builtin) { return $builtin }
    throw '找不到 Windows 自带的 curl.exe。请使用 README 里的手动安装方法。'
}

function Invoke-CurlDownload {
    param(
        [string]$Url,
        [string]$Destination,
        [string]$Label,
        [switch]$Resume
    )
    $parent = Split-Path -Parent $Destination
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    Write-Host "↓ $Label"
    $curlArgs = @('-L', '--fail', '--retry', '5', '--retry-delay', '3', '--connect-timeout', '30', '--progress-bar')
    if ($Resume -and (Test-Path -LiteralPath $Destination) -and ((Get-Item -LiteralPath $Destination).Length -gt 0)) {
        $curlArgs += @('-C', '-')
    }
    if ($script:Proxy) { $curlArgs += @('-x', $script:Proxy) }
    $curlArgs += @('-o', $Destination, $Url)
    & (Get-CurlExe) @curlArgs
    if ($LASTEXITCODE -ne 0) { throw "下载失败：$Label（curl 退出码 $LASTEXITCODE）" }
}

function Get-NormalizedSha256 {
    param([string]$Path)
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Test-InstallDirectory {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $entries = @(Get-ChildItem -LiteralPath $Path -Force -ErrorAction SilentlyContinue)
    if ($entries.Count -gt 0 -and -not (Test-Path -LiteralPath (Join-Path $Path 'desktop_app.py'))) {
        throw "安装目录已存在但不是 LrcPress：$Path。请换一个空目录或使用 -InstallDir 指定别的位置。"
    }
}

function New-LrcPressShortcut {
    param([string]$ShortcutPath, [string]$Target, [string]$Arguments, [string]$WorkDir, [string]$Icon)
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($ShortcutPath)
    $shortcut.TargetPath = $Target
    $shortcut.Arguments = $Arguments
    $shortcut.WorkingDirectory = $WorkDir
    $shortcut.IconLocation = $Icon
    $shortcut.Description = 'LrcPress · 幕读字幕工坊'
    $shortcut.Save()
}

try {
    $InstallDir = [IO.Path]::GetFullPath($InstallDir)
    Write-Host 'LrcPress · 幕读字幕工坊 —— 一键安装' -ForegroundColor Yellow
    Write-Host "安装位置：$InstallDir"
    if ($SkipFidelityModels) {
        Write-Host '模式：均衡 Balanced（跳过 Fidelity 的额外模型）'
    } else {
        Write-Host '模式：安装 Balanced 与 Fidelity 的全部模型（下载约 6.2GB）'
    }
    Write-Host '需要联网；整个过程可能持续数分钟到更久，请不要关闭窗口。'
    if (Get-Process | Where-Object { $_.MainWindowTitle -match 'LrcPress' }) {
        throw '请先关闭正在运行的 LrcPress，再运行安装器。'
    }
    Test-InstallDirectory -Path $InstallDir
    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    $script:Proxy = Get-UsableProxy
    if ($script:Proxy) { Write-Host "检测到系统代理：$($script:Proxy)" }

    $tempRoot = Join-Path ([IO.Path]::GetTempPath()) ('LrcPress-Setup-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $tempRoot -Force | Out-Null
    try {
        Write-Step '1/6  下载 LrcPress 程序文件'
        $sourceZip = Join-Path $tempRoot 'LrcPress-main.zip'
        Invoke-CurlDownload -Url $SourceZipUrl -Destination $sourceZip -Label 'LrcPress 程序源码（很小）'
        $extractRoot = Join-Path $tempRoot 'source'
        Expand-Archive -LiteralPath $sourceZip -DestinationPath $extractRoot -Force
        $sourceDir = Get-ChildItem -LiteralPath $extractRoot -Directory | Select-Object -First 1
        if (-not $sourceDir -or -not (Test-Path -LiteralPath (Join-Path $sourceDir.FullName 'desktop_app.py'))) {
            throw '下载的 LrcPress 源码包内容不正确。'
        }
        Get-ChildItem -LiteralPath $sourceDir.FullName -Force | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $InstallDir -Recurse -Force
        }
        Write-Host "程序源码已放入：$InstallDir"

        Write-Step '2/6  准备 WhisperJAV 运行环境'
        $runtimeWJ = Join-Path $InstallDir 'runtime\WhisperJAV'
        $wjPython = Join-Path $runtimeWJ 'python.exe'
        $wjExe = Join-Path $runtimeWJ 'Scripts\whisperjav.exe'
        if ((Test-Path -LiteralPath $wjPython) -and (Test-Path -LiteralPath $wjExe)) {
            Write-Host '已检测到 WhisperJAV，跳过安装，沿用现有环境。'
        } else {
            $driveName = [IO.Path]::GetPathRoot($InstallDir).TrimEnd('\').TrimEnd(':')
            $drive = Get-PSDrive -Name $driveName -ErrorAction SilentlyContinue
            if ($drive -and $drive.Free -lt 16GB) {
                throw "安装盘剩余空间不足 16GB（当前约 $([math]::Round($drive.Free / 1GB, 1))GB）。请使用 -InstallDir 换到空间更大的盘。"
            }
            Write-Host '首次安装 WhisperJAV：下载官方 1.10.4 安装器并静默安装。'
            Write-Host '这一步会下载 PyTorch / CUDA 等依赖，可能需要较久；窗口看起来没动时请继续等待。'
            $wjInstaller = Join-Path $tempRoot "WhisperJAV-$WhisperJavVersion-Windows-x86_64.exe"
            Invoke-CurlDownload -Url $WhisperJavInstallerUrl -Destination $wjInstaller -Label "WhisperJAV $WhisperJavVersion 安装器"
            $installerHash = Get-NormalizedSha256 -Path $wjInstaller
            if ($installerHash -ne $WhisperJavInstallerSha256) {
                throw 'WhisperJAV 安装器校验失败（SHA-256 不匹配），已停止安装。'
            }
            $installArgs = @('/S', '/InstallationType=JustMe', '/NoShortcuts=1', "/D=`"$runtimeWJ`"")
            $installProcess = Start-Process -FilePath $wjInstaller -ArgumentList $installArgs -PassThru -Wait
            if ($installProcess.ExitCode -ne 0) {
                throw "WhisperJAV 静默安装失败（退出码 $($installProcess.ExitCode)）。请打开 README 的「手动安装（备用）」按步骤安装。"
            }
            if (-not (Test-Path -LiteralPath $wjPython)) {
                throw 'WhisperJAV 安装器没有生成预期的 python.exe。请按 README 的手动安装方法重试。'
            }
        }

        if (-not (Test-Path -LiteralPath $wjExe)) {
            throw "找不到 $wjExe。请确认 WhisperJAV 安装完整，或使用 README 的手动安装方法。"
        }
        $checkLog = Join-Path $tempRoot 'whisperjav-check.txt'
        & $wjExe --check *> $checkLog
        if ($LASTEXITCODE -ne 0) {
            if (Test-Path -LiteralPath $checkLog) {
                Write-Host 'WhisperJAV 自检最后几行：'
                Get-Content -LiteralPath $checkLog -Tail 15 | ForEach-Object { Write-Host "  $_" }
            }
            throw "WhisperJAV 自检失败（退出码 $LASTEXITCODE）。请使用 README 的手动安装方法检查。"
        }
        Write-Host 'WhisperJAV 自检通过。'

        Write-Step '3/6  检查界面组件 pywebview'
        & $wjPython -c "import webview, win32com" 2>$null
        if ($LASTEXITCODE -ne 0) {
            Write-Host '缺少 pywebview 或 pywin32（MTP 手机导入所需），正在安装...'
            & $wjPython -m pip install -r (Join-Path $InstallDir 'requirements.txt')
            if ($LASTEXITCODE -ne 0) { throw 'pywebview / pywin32 安装失败。' }
        } else {
            Write-Host 'pywebview 与 pywin32 已安装。'
        }

        Write-Step '4/6  下载 Balanced 模型与 FireRedVAD'
        $env:HF_HUB_DISABLE_XET = '1'
        $env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
        if ($script:Proxy) {
            $env:HTTP_PROXY = $script:Proxy
            $env:HTTPS_PROXY = $script:Proxy
        }
        $fetchModels = Join-Path $InstallDir 'installer\fetch_models.py'
        $modelArgs = @($fetchModels)
        if ($SkipFidelityModels) { $modelArgs += '--skip-fidelity' }
        & $wjPython @modelArgs
        if ($LASTEXITCODE -ne 0) {
            Write-Host 'Hugging Face 首次下载失败，尝试从 hf-mirror.com 镜像重试...' -ForegroundColor Yellow
            $env:HF_ENDPOINT = 'https://hf-mirror.com'
            & $wjPython @modelArgs
            if ($LASTEXITCODE -ne 0) {
                throw 'Hugging Face 模型下载失败。请检查网络后重新运行安装器。'
            }
        }

        Write-Step '5/6  下载 Fidelity 模型'
        if ($SkipFidelityModels) {
            Write-Host '已按 -SkipFidelityModels 跳过 Fidelity 模型。之后可在界面里选择 Fidelity，首次使用时会下载。'
        } else {
            $whisperDir = Join-Path $env:USERPROFILE '.cache\whisper'
            if (-not (Test-Path -LiteralPath $whisperDir)) {
                New-Item -ItemType Directory -Path $whisperDir -Force | Out-Null
            }
            $whisperPt = Join-Path $whisperDir 'large-v2.pt'
            $whisperPart = $whisperPt + '.part'
            $alreadyDownloaded = $false
            if (Test-Path -LiteralPath $whisperPt) {
                if ((Get-Item -LiteralPath $whisperPt).Length -eq $OpenAiWhisperSize) {
                    Write-Host 'OpenAI Whisper large-v2 已存在，跳过下载。'
                    $alreadyDownloaded = $true
                } else {
                    Remove-Item -LiteralPath $whisperPt -Force
                }
            }
            if (-not $alreadyDownloaded) {
                Invoke-CurlDownload -Url $OpenAiWhisperUrl -Destination $whisperPart -Label 'OpenAI Whisper large-v2（约 3.1GB）' -Resume
                $partItem = Get-Item -LiteralPath $whisperPart
                if ($partItem.Length -ne $OpenAiWhisperSize) {
                    throw "OpenAI Whisper 模型大小不对：$($partItem.Length) 字节。请重新运行安装器。"
                }
                $whisperHash = Get-NormalizedSha256 -Path $whisperPart
                if ($whisperHash -ne $OpenAiWhisperSha256) {
                    Remove-Item -LiteralPath $whisperPart -Force
                    throw 'OpenAI Whisper 模型校验失败（SHA-256 不匹配），请重新运行安装器。'
                }
                Move-Item -LiteralPath $whisperPart -Destination $whisperPt -Force
                Write-Host 'OpenAI Whisper large-v2 下载并校验完成。'
            }
        }

        Write-Step '6/6  创建快捷方式并完成'
        $pythonW = Join-Path $runtimeWJ 'pythonw.exe'
        if (-not (Test-Path -LiteralPath $pythonW)) { $pythonW = $wjPython }
        $launcher = Join-Path $InstallDir 'desktop_app.py'
        $icon = Join-Path $InstallDir 'ui\app.ico'
        $desktop = [Environment]::GetFolderPath('Desktop')
        if (-not $desktop) { $desktop = Join-Path $env:USERPROFILE 'Desktop' }
        $desktopLink = Join-Path $desktop 'LrcPress.lnk'
        New-LrcPressShortcut -ShortcutPath $desktopLink -Target $pythonW -Arguments "`"$launcher`"" -WorkDir $InstallDir -Icon $icon
        try {
            $programs = [Environment]::GetFolderPath('Programs')
            if ($programs) {
                New-LrcPressShortcut -ShortcutPath (Join-Path $programs 'LrcPress.lnk') -Target $pythonW -Arguments "`"$launcher`"" -WorkDir $InstallDir -Icon $icon
            }
        } catch { }
        Write-Host "桌面快捷方式：$desktopLink"
        Write-Host ''
        Write-Host '安装完成！' -ForegroundColor Green
        Write-Host '打开 LrcPress 后，请点右侧「设置 Key」填入自己的 DeepSeek API Key。'
        Write-Host '默认听写模式是 Balanced；右侧可切换到 Fidelity。'
        if (-not $NoLaunch) {
            Start-Process -FilePath $desktopLink
            Write-Host '已为你打开 LrcPress。'
        }
    } finally {
        if (Test-Path -LiteralPath $tempRoot) {
            Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
} catch {
    Write-Host ''
    Write-Host '安装没有完成。' -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
    Write-Host ''
    Write-Host '可以重新运行安装器；如果仍然失败，请使用 README 中的「手动安装（备用）」。'
    exit 1
}
exit 0
