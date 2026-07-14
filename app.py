import argparse
import json
import os
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from llama_cpp import Llama, llama_supports_gpu_offload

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
SUPPORTED_TARGET_LANGS = {"中文", "英文"}
INDEX_HTML_FILENAME = "index.html"


def resource_path(filename):
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, filename)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)


def load_index_html():
    with open(resource_path(INDEX_HTML_FILENAME), "r", encoding="utf-8") as html_file:
        return html_file.read()


def find_model_path():
    # 脚本运行时查找 app.py 所在目录；打包后查找可执行文件所在目录。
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

    return os.path.join(model_dir, model_files[0])


def load_model():
    gpu_available = llama_supports_gpu_offload()
    device = "GPU" if gpu_available else "CPU"
    print(f"Loading model with {device}...")

    return Llama(
        model_path=find_model_path(),
        n_gpu_layers=-1 if gpu_available else 0,
        n_ctx=12800,
        verbose=False,
    )


def estimate_max_tokens(text):
    return min(MAX_TRANSLATION_TOKENS, max(512, len(text) + 128))


def clean_translation(text):
    return text.replace("<source>", "").replace("</source>", "").strip()


def translate(llm, text, target_lang="中文"):
    # 使用官方推荐的 Prompt 格式
    prompt = (
        f"请将下面“原文”后的全部内容翻译为{target_lang}。\n"
        "要求：保留原文的段落、换行和列表结构；只输出译文，不要解释。\n"
        "原文：\n"
        f"{text}\n"
    )

    # 调用模型生成翻译结果
    output = llm(prompt, max_tokens=estimate_max_tokens(text), temperature=0.1, echo=False)
    return clean_translation(output["choices"][0]["text"])


class TranslateHandler(BaseHTTPRequestHandler):
    llm = None
    llm_lock = threading.Lock()

    def do_GET(self):
        path = urlparse(self.path).path

        if path == "/":
            self.send_html(200, load_index_html())
            return

        if path == "/health":
            self.send_json(200, {"status": "ok"})
            return

        self.send_json(404, {"error": "not_found"})

    def do_POST(self):
        path = urlparse(self.path).path

        if path != "/translate":
            self.send_json(404, {"error": "not_found"})
            return

        try:
            data = self.read_json()
            text = data.get("text")
            target_lang = data.get("target_lang", "中文")

            if not isinstance(text, str) or not text.strip():
                self.send_json(400, {"error": "text is required"})
                return
            if not isinstance(target_lang, str) or not target_lang.strip():
                self.send_json(400, {"error": "target_lang must be a string"})
                return

            with self.llm_lock:
                translated_text = translate(self.llm, text, target_lang=target_lang)

            self.send_json(200, {"translation": translated_text})
        except json.JSONDecodeError:
            self.send_json(400, {"error": "invalid json"})
        except Exception as exc:
            self.send_json(500, {"error": str(exc)})

    def read_json(self):
        content_length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(content_length)
        return json.loads(body.decode("utf-8"))

    def send_json(self, status_code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()

    def send_html(self, status_code, html):
        body = html.encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()

    def log_message(self, format, *args):
        print("%s - - [%s] %s" % (self.address_string(), self.log_date_time_string(), format % args))


def run_api(host="127.0.0.1", port=8000, certfile=None, keyfile=None):
    llm = load_model()
    TranslateHandler.llm = llm
    server = ThreadingHTTPServer((host, port), TranslateHandler)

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
        server.server_close()
        llm.close()


def parse_args():
    parser = argparse.ArgumentParser(description="Offline translation HTTP/HTTPS API")
    parser.add_argument("--host", default="127.0.0.1", help="API bind host")
    parser.add_argument("--port", type=int, default=8000, help="API bind port")
    parser.add_argument("--certfile", help="TLS certificate file for HTTPS")
    parser.add_argument("--keyfile", help="TLS private key file for HTTPS")
    return parser.parse_args()


if __name__ == '__main__':
    args = parse_args()
    run_api(host=args.host, port=args.port, certfile=args.certfile, keyfile=args.keyfile)
