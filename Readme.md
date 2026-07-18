# Offline Translation API

一个基于 `llama-cpp-python` 的离线翻译 HTTP API 服务。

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

网页中的“专业背景”可以按原文类型选择，例如软件工程、医疗、法律、金融或学术领域。专业背景用于帮助模型理解上下文，本身不会被翻译。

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

添加专业背景时，在请求中加入 `context` 字段：

```bash
curl -X POST http://127.0.0.1:8000/translate \
  -H "Content-Type: application/json" \
  -d '{"text":"The repository uses a lock-free queue.","target_lang":"中文","context":"软件工程与信息技术领域"}'
```

`context` 是可选字段，不需要专业背景时可以省略。

外部机器调用时，把 `127.0.0.1` 换成服务器 IP：

```bash
curl -X POST http://服务器IP:8000/translate \
  -H "Content-Type: application/json" \
  -d '{"text":"This is a test.","target_lang":"中文"}'
```

## 注意事项

- 程序目录中必须存在一个且只能存在一个 `.gguf` 模型文件。
- 网页仅支持中文和英文自动互译；API 的目标语言由 `target_lang` 指定。
- 外部设备访问时，服务需要使用 `--host 0.0.0.0` 启动，并允许防火墙通过对应端口。
- 专业背景应与原文领域一致，错误的背景可能降低翻译质量。
- 长文本翻译速度取决于处理器性能、模型大小和原文长度。
- 翻译过程在本机完成，原文不会发送到外部翻译服务。
