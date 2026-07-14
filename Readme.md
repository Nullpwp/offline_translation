# Offline Translation API

这是一个基于 `llama-cpp-python` 的本地离线翻译服务。程序启动后会从当前目录加载唯一的 `.gguf` 模型文件，提供 HTTP API 和一个简单网页界面。

网页限制的目标语言：

- 中文
- 英文

API 不限制目标语言，实际支持范围取决于所使用的模型。

## 文件说明

- `app.py`：HTTP/HTTPS 服务入口，包含翻译 API 和模型调用逻辑。
- `index.html`：浏览器访问的网页界面。
- `*.gguf`：外置的本地 GGUF 模型文件，启动服务时必须存在，但不会打包进可执行文件。
- `app_icon.ico`：Windows 可执行文件图标。
- `build_executable.ps1`：Windows PyInstaller 打包脚本。
- `build_executable.sh`：Linux/macOS PyInstaller 打包脚本。

## 环境准备

建议使用虚拟环境：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` 已配置 `llama-cpp-python` 官方 CPU 预编译 wheel，Windows
安装时不会回退到容易触发路径过长问题的源码构建。

在 VS Code 中请选择以下解释器：

```text
.venv\Scripts\python.exe
```

Linux/macOS 示例：

```bash
python -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
```

## 模型文件

源码运行时，将一个 `.gguf` 模型文件放在项目根目录。打包运行时，将模型
放在可执行文件所在目录。

模型文件名不限，但目录中必须恰好存在一个 `.gguf` 文件；没有模型或同时
存在多个模型时，程序会在启动阶段报错。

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

- `index.html`
- `llama_cpp` 相关依赖

`.gguf` 模型不会打包进程序。运行时请在可执行文件所在目录放置且只放置
一个 `.gguf` 模型文件。

生成文件：

- Windows：`dist\offline_translation.exe`
- Linux/macOS：`dist/offline_translation`

## 注意事项

- `.gguf` 模型文件通常很大，不建议提交到 Git。
- 首次启动会加载模型，启动耗时取决于模型大小和机器性能。
- 当前模型配置使用 CPU 推理：`n_gpu_layers=0`。
- 如果外部机器无法访问，确认启动参数使用了 `--host 0.0.0.0`，并检查防火墙、安全组和端口转发。
