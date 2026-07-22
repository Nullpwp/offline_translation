param(
    [switch]$Console
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path
Push-Location -LiteralPath $projectRoot

try {
    foreach ($requiredFile in @("index.html", "app_icon.ico", "app.py")) {
        if (-not (Test-Path -LiteralPath $requiredFile -PathType Leaf)) {
            throw "Missing required file: $requiredFile"
        }
    }

    $pythonBin = $env:PYTHON
    if ([string]::IsNullOrWhiteSpace($pythonBin)) {
        $pythonBin = ".\.venv\Scripts\python.exe"
    }
    if (-not (Test-Path -LiteralPath $pythonBin -PathType Leaf) -and -not (Get-Command $pythonBin -ErrorAction SilentlyContinue)) {
        throw "Python executable not found: $pythonBin. Set PYTHON to override."
    }

    $pyinstallerArgs = @(
        "--clean", "--noconfirm", "--onefile",
        "--name", "offline_translation",
        "--icon", "app_icon.ico",
        "--add-data", "index.html;.",
        "--collect-binaries", "llama_cpp",
        "--exclude-module", "llama_cpp.server"
    )
    if (-not $Console) {
        $pyinstallerArgs += "--noconsole"
    }
    $pyinstallerArgs += "app.py"

    & $pythonBin -m PyInstaller @pyinstallerArgs
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE"
    }

    Write-Host "Executable created: $projectRoot\dist\offline_translation.exe"
}
finally {
    Pop-Location
}
