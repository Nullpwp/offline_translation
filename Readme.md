# Offline Translation

基于 `llama-cpp-python` 和 Hy-MT2 GGUF 模型的本地中英文翻译工具，提供网页界面和 HTTP 翻译接口。

## 环境要求

- Python 3.11 或兼容版本
- Windows
- 程序目录中一个且只能有一个 `.gguf` 模型文件

## 安装

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 启动

```powershell
.\.venv\Scripts\python.exe app.py
```

浏览器访问 `http://127.0.0.1:8000/`。可使用 `--host` 和 `--port` 修改监听地址及端口。

程序支持自动识别中英文翻译方向，也可手动选择。专业背景固定为计算机与信息技术领域。

## 翻译接口

```bash
curl -X POST http://127.0.0.1:8000/translate \
  -H "Content-Type: application/json" \
  -d '{"text":"Hello, world.","target_lang":"中文"}'
```

返回：

```json
{"translation":"你好，世界。"}
```

`target_lang` 支持：

- `中文`
- `英语`

## 翻译规则

- 使用计算机与信息技术领域的专业语境
- 软件界面短文本使用简短且可独立成立的术语
- 不使用固定中英文词典映射
- 保留原文换行、空行、缩进和首尾空白
- 原文无句末标点时不新增
- 标点转换为目标语言的规范形式
- 保护版本号、URL、数字和英文撇号等技术内容
- 英语译文默认首字母大写，代码和大小写敏感内容除外
- 输入超过模型上下文时返回文本过长提示，不自动拆分

## 测试

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 打包

先安装构建依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

```powershell
.\build_executable.ps1
```

生成文件位于 `dist\offline_translation.exe`。构建脚本直接调用 PyInstaller，不需要提供 spec 文件。

## 注意事项

- 翻译完全在本机完成，不调用外部翻译服务
- 默认仅监听 `127.0.0.1`
- 无控制台版本启动失败时通过系统消息框显示原因
- 程序不写入日志文件
