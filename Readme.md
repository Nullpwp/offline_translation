# Offline Translation API

一个基于 `llama-cpp-python` 的离线翻译 HTTP API 服务。项目可以用源码运行，也可以打包成一个可直接执行的单文件程序。

## 文件说明

- `app.py`：翻译 API 服务
- `index.html`：浏览器访问的网页界面
- `test_api.py`：API 测试脚本
- `requirements.txt`：运行依赖
- `build_executable.sh`：单可执行文件构建脚本
- `model.gguf`：本地模型文件，不建议提交到 Git
- `dist/offline_translation`：构建后的单可执行文件

## 源码运行

安装依赖：

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

本机测试启动：

```bash
.venv/bin/python app.py --host 127.0.0.1 --port 8000
```

允许外部机器访问：

```bash
.venv/bin/python app.py --host 0.0.0.0 --port 8000
```

浏览器访问：

```text
http://127.0.0.1:8000/
```

## 单可执行文件

安装打包依赖：

```bash
.venv/bin/pip install pyinstaller
```

构建：

```bash
./build_executable.sh
```

生成文件：

```text
dist/offline_translation
```

直接运行：

```bash
./dist/offline_translation --host 0.0.0.0 --port 8000
```

这个可执行文件已经包含 `model.gguf` 和 `index.html`，复制 `dist/offline_translation` 这一个文件到同类 Linux x86_64 机器即可运行。首次启动会先解包内置资源到临时目录，所以会比普通脚本启动慢一些。

## 网页访问

服务启动后，用浏览器打开：

```text
http://服务器IP:8000/
```

本机访问：

```text
http://127.0.0.1:8000/
```

页面会调用同一个 `/translate` 接口。
输入多行文本时，服务会尽量保留原文的段落、换行和列表结构。

## API 调用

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

返回示例：

```json
{"translation":"你好，世界。"}
```

外部机器调用时，把 `127.0.0.1` 换成服务器 IP：

```bash
curl -X POST http://服务器IP:8000/translate \
  -H "Content-Type: application/json" \
  -d '{"text":"This is a test.","target_lang":"中文"}'
```

## 测试

```bash
.venv/bin/python test_api.py --url http://127.0.0.1:8000 --text "Hello" --target-lang 中文
```

## 注意事项

- `model.gguf` 和 `dist/` 目录体积很大，已经通过 `.gitignore` 忽略。
- `dist/offline_translation` 是当前系统构建的 Linux x86_64 可执行文件；Windows、macOS 或其他 Linux 发行版建议在目标系统上重新构建。
- 如果外部机器访问不了，请确认服务使用 `--host 0.0.0.0` 启动，并检查防火墙、云服务器安全组或端口转发。
