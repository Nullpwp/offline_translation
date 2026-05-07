param(
    [switch]$Console
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath "model.gguf" -PathType Leaf)) {
    Write-Error "Missing required file: model.gguf"
    exit 1
}

if (-not (Test-Path -LiteralPath "index.html" -PathType Leaf)) {
    Write-Error "Missing required file: index.html"
    exit 1
}

$iconPath = ".\app_icon.ico"
if (-not (Test-Path -LiteralPath $iconPath -PathType Leaf)) {
    Write-Error "Missing required file: $iconPath"
    exit 1
}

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
    "--icon", $iconPath,
    "--add-data", "model.gguf;.",
    "--add-data", "index.html;.",
    "--collect-all", "llama_cpp"
)

if (-not $Console) {
    $pyinstallerArgs += "--noconsole"
}

$pyinstallerArgs += "app.py"

& $pythonBin -m PyInstaller @pyinstallerArgs

Write-Host "Executable created: dist\offline_translation.exe"
