# Offline Translation API

这是一个基于 `llama-cpp-python` 的本地离线翻译服务。程序启动后会加载当前目录下的 `model.gguf`，提供 HTTP API 和一个简单网页界面。

网页限制的目标语言：

- 中文
- 英文

API不做限制，具体语言范围的看模型

## 文件说明

- `app.py`：HTTP/HTTPS 服务入口，包含翻译 API 和模型调用逻辑。
- `index.html`：浏览器访问的网页界面。
- `model.gguf`：本地 GGUF 模型文件，启动服务时必须存在。
- `app_icon.ico`：Windows 可执行文件图标。
- `build_executable.ps1`：Windows PyInstaller 打包脚本。
- `build_executable.sh`：Linux/macOS PyInstaller 打包脚本。

## 环境准备

建议使用虚拟环境：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install llama-cpp-python
```

如果需要打包可执行文件，再安装：

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
```

Linux/macOS 示例：

```bash
python -m venv .venv
.venv/bin/python -m pip install llama-cpp-python
.venv/bin/python -m pip install pyinstaller
```

## 模型文件

把模型文件放到项目根目录，并命名为：

```text
model.gguf
```

如需换成其他文件名，修改 `app.py` 中的：

```python
MODEL_FILENAME = "model.gguf"
```

## 启动服务

本机访问：

```powershell
.\.venv\Scripts\python.exe app.py --host 127.0.0.1 --port 8000
```

允许局域网或外部机器访问：

```powershell
.\.venv\Scripts\python.exe app.py --host 0.0.0.0 --port 8000
```

启动后打开：

```text
http://127.0.0.1:8000/
```

## API

健康检查：

```bash
curl http://127.0.0.1:8000/health
```

翻译接口：

```bash
curl -X POST http://127.0.0.1:8000/translate \
  -H "Content-Type: application/json" \
  -d '{"text":"Hello, world.","target_lang":"中文"}'
```

请求字段：

- `text`：要翻译的文本，必填字符串。
- `target_lang`：`目标语言`，默认 `中文`。

返回示例：

```json
{"translation":"你好，世界。"}
```

## HTTPS

如果已有证书和私钥，可以这样启动：

```powershell
.\.venv\Scripts\python.exe app.py --host 0.0.0.0 --port 8443 --certfile cert.pem --keyfile key.pem
```

访问地址会变为：

```text
https://服务器IP:8443/
```

## 打包

Windows：

```powershell
.\build_executable.ps1
```

保留控制台窗口：

```powershell
.\build_executable.ps1 -Console
```

Linux/macOS：

```bash
./build_executable.sh
```

打包脚本会把这些资源放进单文件程序：

- `model.gguf`
- `index.html`
- `llama_cpp` 相关依赖

生成文件：

- Windows：`dist\offline_translation.exe`
- Linux/macOS：`dist/offline_translation`

## 注意事项

- `model.gguf` 文件通常很大，不建议提交到 Git。
- 首次启动会加载模型，启动耗时取决于模型大小和机器性能。
- 当前模型配置使用 CPU 推理：`n_gpu_layers=0`。
- 如果外部机器无法访问，确认启动参数使用了 `--host 0.0.0.0`，并检查防火墙、安全组和端口转发。
