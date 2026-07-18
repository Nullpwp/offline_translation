param(
    [switch]$Console
)

$ErrorActionPreference = "Stop"

# 打包前检查网页和图标资源。
if (-not (Test-Path -LiteralPath "index.html" -PathType Leaf)) {
    Write-Error "Missing required file: index.html"
    exit 1
}

if (-not (Test-Path -LiteralPath "app_icon.ico" -PathType Leaf)) {
    Write-Error "Missing required file: app_icon.ico"
    exit 1
}

# 默认使用项目虚拟环境，也可以通过 PYTHON 环境变量指定解释器。
$pythonBin = $env:PYTHON
if ([string]::IsNullOrWhiteSpace($pythonBin)) {
    $pythonBin = ".\.venv\Scripts\python.exe"
}

if (-not (Get-Command $pythonBin -ErrorAction SilentlyContinue)) {
    Write-Error "Python executable not found: $pythonBin. Set PYTHON to override."
    exit 1
}

$pyinstallerArgs = @(
    "--onefile",
    "--name", "offline_translation",
    "--icon", "app_icon.ico",
    "--add-data", "index.html;.",
    "--collect-all", "llama_cpp"
)

# 默认隐藏控制台；传入 -Console 时保留控制台窗口。
if (-not $Console) {
    $pyinstallerArgs += "--noconsole"
}

$pyinstallerArgs += "app.py"

& $pythonBin -m PyInstaller @pyinstallerArgs

# 只删除 PyInstaller 中间目录，最终文件保留在 dist 中。
Remove-Item -Recurse -Force -LiteralPath "build"

Write-Host "Executable created: dist\offline_translation.exe"
