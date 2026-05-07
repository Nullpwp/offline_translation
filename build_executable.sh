#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f "model.gguf" ]]; then
  echo "Missing required file: model.gguf" >&2
  exit 1
fi

if [[ ! -f "index.html" ]]; then
  echo "Missing required file: index.html" >&2
  exit 1
fi

icon_path="./app_icon.ico"
if [[ ! -f "${icon_path}" ]]; then
  echo "Missing required file: ${icon_path}" >&2
  exit 1
fi

python_bin="${PYTHON:-.venv/bin/python}"

pyinstaller_args=(
  --onefile
  --name offline_translation
  --icon "${icon_path}"
  --add-data "model.gguf:."
  --add-data "index.html:."
  --collect-all llama_cpp
)

if [[ "${CONSOLE:-0}" != "1" ]]; then
  pyinstaller_args+=(--noconsole)
fi

pyinstaller_args+=(app.py)

"${python_bin}" -m PyInstaller "${pyinstaller_args[@]}"

echo "Executable created: dist/offline_translation"
