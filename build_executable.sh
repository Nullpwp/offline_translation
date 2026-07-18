#!/usr/bin/env bash
set -euo pipefail

# 打包前检查网页和图标资源。
if [[ ! -f "index.html" ]]; then
  echo "Missing required file: index.html" >&2
  exit 1
fi

if [[ ! -f "app_icon.ico" ]]; then
  echo "Missing required file: app_icon.ico" >&2
  exit 1
fi

# 默认使用项目虚拟环境，也可以通过 PYTHON 环境变量指定解释器。
python_bin="${PYTHON:-.venv/bin/python}"

pyinstaller_args=(
  --onefile
  --name offline_translation
  --icon "app_icon.ico"
  --add-data "index.html:."
  --collect-all llama_cpp
)

# 默认隐藏控制台；设置 CONSOLE=1 时保留控制台窗口。
if [[ "${CONSOLE:-0}" != "1" ]]; then
  pyinstaller_args+=(--noconsole)
fi

pyinstaller_args+=(app.py)

"${python_bin}" -m PyInstaller "${pyinstaller_args[@]}"

# 只删除 PyInstaller 中间目录，最终文件保留在 dist 中。
rm -rf build

echo "Executable created: dist/offline_translation"
