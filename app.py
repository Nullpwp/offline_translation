import argparse
import json
import os
import ssl
import sys
import threading
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from llama_cpp import Llama

# 强制标准 I/O 使用 UTF-8，兼容 Windows 控制台，避免长期运行后输出乱码
try:
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        except Exception:
            pass
    if hasattr(sys, "stdout") and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys, "stdin") and hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
except Exception:
    pass

MAX_TRANSLATION_TOKENS = 4096
INDEX_HTML_FILENAME = "index.html"

# PyInstaller 打包后，资源位于临时解压目录；源码运行时位于脚本目录。
RESOURCE_DIR = getattr(
    sys,
    "_MEIPASS",
    os.path.dirname(os.path.abspath(__file__)),
)

# HY-MT1.5 官方推荐的推理参数。
INFERENCE_PARAMETERS = {
    "temperature": 0.7,
    "top_k": 20,
    "top_p": 0.6,
    "repeat_penalty": 1.05,
}

# 非中英互译时，英文 Prompt 使用英文语言名更稳定。
LANGUAGE_NAMES = {
    "中文": "Chinese",
    "繁体中文": "Traditional Chinese",
    "英文": "English",
    "英语": "English",
    "法语": "French",
    "越南语": "Vietnamese",
}


def load_model():
    """查找当前目录中唯一的 GGUF 文件并加载模型。"""
    # 源码运行时查找 app.py 所在目录；打包后查找可执行文件所在目录。
    if getattr(sys, "frozen", False):
        model_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        model_dir = os.path.dirname(os.path.abspath(__file__))

    model_files = sorted(
        filename
        for filename in os.listdir(model_dir)
        if filename.lower().endswith(".gguf")
        and os.path.isfile(os.path.join(model_dir, filename))
    )

    if not model_files:
        raise FileNotFoundError(f"当前文件夹中未找到 .gguf 模型文件：{model_dir}")
    if len(model_files) > 1:
        raise RuntimeError(
            "当前文件夹中存在多个 .gguf 模型文件，请只保留一个："
            + ", ".join(model_files)
        )

    model_path = os.path.join(model_dir, model_files[0])
    return Llama(model_path=model_path, n_gpu_layers=0, n_ctx=12800, verbose=False)


def translate(llm, text, target_lang="中文", context=""):
    """构造专业翻译 Prompt，调用模型并清理输出。"""
    context = context.strip()

    # 中外文互译使用中文 Prompt，其他语种互译使用官方英文 Prompt。
    unicode_names = (
        unicodedata.name(character, "")
        for character in text
    )
    contains_chinese = any(
        name.startswith("CJK") and "IDEOGRAPH" in name
        for name in unicode_names
    )
    use_chinese_prompt = (
        target_lang in ("中文", "繁体中文", "粤语") or contains_chinese
    )

    # 上下文只用于消除歧义，不要求模型翻译这部分内容。
    prompt_sections = []
    if context:
        prompt_sections.append(context)

    # 构造专业翻译指令，要求术语一致并保留原文格式。
    if use_chinese_prompt:
        lead = "参考上面的信息，" if context else ""
        instruction = (
            f"{lead}将以下文本翻译为{target_lang}。"
            "译文应准确、自然，符合目标语言的专业表达习惯，同一术语保持一致；"
            "保留原文的段落、换行、列表及格式；"
            "注意只需要输出翻译后的结果，不要额外解释："
        )
    else:
        target_name = LANGUAGE_NAMES.get(target_lang, target_lang)
        lead = "Using the contextual information above, " if context else ""
        instruction = (
            f"{lead}translate the following segment into {target_name}. "
            "Use accurate, natural, domain-appropriate wording and keep terminology consistent. "
            "Preserve the original paragraphs, line breaks, lists, and formatting. "
            "Output only the translation, without additional explanation."
        )

    prompt_sections.extend((instruction, text))
    prompt = "\n\n".join(prompt_sections) + "\n"

    # 使用 HY-MT1.5 官方推荐的解码参数。
    output = llm(
        prompt,
        max_tokens=min(MAX_TRANSLATION_TOKENS, max(512, len(text) + 128)),
        echo=False,
        **INFERENCE_PARAMETERS,
    )

    # 移除模型偶尔附带的包装标签或“译文”前缀。
    translated_text = output["choices"][0]["text"].strip()
    for opening_tag, closing_tag in (
        ("<target>", "</target>"),
        ("<source>", "</source>"),
    ):
        if (
            translated_text.startswith(opening_tag)
            and translated_text.endswith(closing_tag)
        ):
            translated_text = translated_text[
                len(opening_tag) : -len(closing_tag)
            ].strip()

    for prefix in ("译文：", "译文:", "Translation:"):
        if translated_text.startswith(prefix):
            translated_text = translated_text[len(prefix) :].lstrip()
            break
    return translated_text


class TranslateHandler(BaseHTTPRequestHandler):
    """处理网页、健康检查和翻译 API 请求。"""

    llm = None
    # llama.cpp 同一模型实例不并发推理，避免请求之间相互干扰。
    llm_lock = threading.Lock()

    def do_GET(self):
        """返回翻译页面或服务健康状态。"""
        path = urlparse(self.path).path

        if path == "/":
            index_path = os.path.join(RESOURCE_DIR, INDEX_HTML_FILENAME)
            with open(index_path, "r", encoding="utf-8") as html_file:
                self.send_response_body(
                    200,
                    html_file.read(),
                    "text/html; charset=utf-8",
                )
            return

        if path == "/health":
            self.send_response_body(200, {"status": "ok"})
            return

        self.send_response_body(404, {"error": "not_found"})

    def do_POST(self):
        """校验翻译请求并串行调用本地模型。"""
        path = urlparse(self.path).path

        if path != "/translate":
            self.send_response_body(404, {"error": "not_found"})
            return

        try:
            # 按 UTF-8 读取 JSON 请求体。
            content_length = int(self.headers.get("Content-Length", "0"))
            request_body = self.rfile.read(content_length)
            data = json.loads(request_body.decode("utf-8"))

            text = data.get("text")
            target_lang = data.get("target_lang", "中文")
            context = data.get("context", "")

            if not isinstance(text, str) or not text.strip():
                self.send_response_body(400, {"error": "text is required"})
                return
            if not isinstance(target_lang, str) or not target_lang.strip():
                self.send_response_body(
                    400,
                    {"error": "target_lang must be a string"},
                )
                return
            if not isinstance(context, str):
                self.send_response_body(400, {"error": "context must be a string"})
                return

            # 单实例模型使用互斥锁，确保一次只处理一个生成任务。
            with self.llm_lock:
                translated_text = translate(
                    self.llm,
                    text,
                    target_lang=target_lang.strip(),
                    context=context,
                )

            self.send_response_body(200, {"translation": translated_text})
        except json.JSONDecodeError:
            self.send_response_body(400, {"error": "invalid json"})
        except Exception as exc:
            self.send_response_body(500, {"error": str(exc)})

    def send_response_body(self, status_code, payload, content_type=None):
        """统一编码并发送 JSON 或文本响应。"""
        if isinstance(payload, (dict, list)):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            content_type = "application/json; charset=utf-8"
        else:
            body = str(payload).encode("utf-8")
            content_type = content_type or "text/plain; charset=utf-8"

        self.send_response(status_code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()

    def log_message(self, format, *args):
        print(
            "%s - - [%s] %s"
            % (self.address_string(), self.log_date_time_string(), format % args)
        )


def run_api(host="127.0.0.1", port=8000, certfile=None, keyfile=None):
    """加载模型并启动 HTTP/HTTPS 翻译服务。"""
    llm = load_model()
    TranslateHandler.llm = llm
    server = ThreadingHTTPServer((host, port), TranslateHandler)

    # 提供证书时启用 HTTPS，否则使用普通 HTTP。
    if certfile:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certfile=certfile, keyfile=keyfile)
        server.socket = context.wrap_socket(server.socket, server_side=True)

    scheme = "https" if certfile else "http"
    print(f"API server is running: {scheme}://{host}:{port}")
    print(f"Web page: {scheme}://{host}:{port}/")
    print("POST /translate with JSON: {\"text\": \"Hello\", \"target_lang\": \"中文\"}")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping API server...")
    finally:
        # 无论正常退出还是发生异常，都释放端口和模型内存。
        server.server_close()
        llm.close()


if __name__ == '__main__':
    # 仅在直接运行脚本时解析命令行参数。
    parser = argparse.ArgumentParser(description="本地离线翻译 HTTP/HTTPS API")
    parser.add_argument("--host", default="127.0.0.1", help="服务监听地址")
    parser.add_argument("--port", type=int, default=8000, help="服务监听端口")
    parser.add_argument("--certfile", help="HTTPS 证书文件")
    parser.add_argument("--keyfile", help="HTTPS 私钥文件")
    args = parser.parse_args()
    run_api(host=args.host, port=args.port, certfile=args.certfile, keyfile=args.keyfile)
