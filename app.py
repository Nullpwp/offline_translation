import argparse
import json
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from llama_cpp import Llama


def _configure_utf8_io() -> None:
    """配置 UTF-8 标准输入输出。"""
    try:
        os.environ.setdefault("PYTHONUTF8", "1")
        os.environ.setdefault("PYTHONIOENCODING", "utf-8")
        for stream_name in ("stdout", "stdin"):
            stream = getattr(sys, stream_name, None)
            if stream is not None and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
    except Exception:
        pass


_configure_utf8_io()

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEFAULT_TARGET_LANGUAGE = "中文"
DEFAULT_PROFESSIONAL_CONTEXT = (
    "计算机与信息技术领域的软件界面本地化，涵盖软件开发、系统、网络、数据库、人工智能、信息安全和工业机器视觉检测流程"
)
INDEX_HTML_FILENAME = "index.html"
MODEL_CONTEXT_SIZE = 12800
MAX_TRANSLATION_TOKENS = 4096
MAX_PROMPT_TOKENS = MODEL_CONTEXT_SIZE - MAX_TRANSLATION_TOKENS - 256
MAX_REQUEST_BYTES = 128 * 1024
MAX_TEXT_CHARACTERS = 20_000
SUPPORTED_TARGET_LANGUAGES = frozenset(("中文", "英语"))
TRANSLATION_PREFIXES = ("译文：", "译文:", "Translation:")
LINE_ENDINGS = ("\r\n", "\r", "\n")
TERMINAL_PUNCTUATION = frozenset(".。…!！?？;；:：")
ENGLISH_PUNCTUATION_MAP = str.maketrans(
    {"，": ",", "。": ".", "！": "!", "？": "?", "；": ";", "：": ":", "“": '"', "”": '"', "‘": "'", "’": "'", "、": ","}
)
CHINESE_PUNCTUATION_MAP = {",": "，", ".": "。", "!": "！", "?": "？", ";": "；", ":": "："}
INFERENCE_PARAMETERS = {"temperature": 0.0}

RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
INDEX_HTML_CONTENT = (RESOURCE_DIR / INDEX_HTML_FILENAME).read_text(encoding="utf-8")


def _split_outer_whitespace(text: str, characters: str | None = None) -> tuple[str, str, str]:
    """拆分文本首尾空白。"""
    leading_length = len(text) - len(text.lstrip(characters))
    leading = text[:leading_length]
    remaining = text[leading_length:]
    trailing_length = len(remaining) - len(remaining.rstrip(characters))
    if trailing_length:
        return leading, remaining[:-trailing_length], remaining[-trailing_length:]
    return leading, remaining, ""


def _split_terminal_punctuation(text: str) -> tuple[str, str]:
    """拆分正文和连续句末标点。"""
    punctuation_start = len(text)
    while punctuation_start > 0 and text[punctuation_start - 1] in TERMINAL_PUNCTUATION:
        punctuation_start -= 1
    return text[:punctuation_start], text[punctuation_start:]


def _is_ascii_alphanumeric(character: str) -> bool:
    return character.isascii() and character.isalnum()


def _is_technical_ascii_punctuation(text: str, index: int, character: str) -> bool:
    previous_character = text[index - 1] if index > 0 else ""
    next_character = text[index + 1] if index + 1 < len(text) else ""
    if character == ",":
        return previous_character.isdigit() and next_character.isdigit()
    if character == ".":
        return _is_ascii_alphanumeric(previous_character) and _is_ascii_alphanumeric(next_character)
    if character == ":":
        token_start = max(text.rfind(" ", 0, index), text.rfind("\t", 0, index), text.rfind("\n", 0, index)) + 1
        return (previous_character.isdigit() and next_character.isdigit()) or next_character in "/\\" or "://" in text[token_start:index]
    return False


def _normalize_target_punctuation(text: str, target_lang: str) -> str:
    """转换目标语言标点并保护技术文本。"""
    if target_lang == "英语":
        return text.replace("……", "...").replace("…", "...").translate(ENGLISH_PUNCTUATION_MAP)

    text = text.replace("...", "……")
    result: list[str] = []
    double_quote_open = True
    single_quote_open = True
    for index, character in enumerate(text):
        if character in CHINESE_PUNCTUATION_MAP and not _is_technical_ascii_punctuation(text, index, character):
            result.append(CHINESE_PUNCTUATION_MAP[character])
        elif character == '"':
            result.append("“" if double_quote_open else "”")
            double_quote_open = not double_quote_open
        elif character == "'":
            previous_character = text[index - 1] if index > 0 else ""
            next_character = text[index + 1] if index + 1 < len(text) else ""
            if _is_ascii_alphanumeric(previous_character) and _is_ascii_alphanumeric(next_character):
                result.append(character)
            else:
                result.append("‘" if single_quote_open else "’")
                single_quote_open = not single_quote_open
        else:
            result.append(character)
    return "".join(result)


def _target_terminal_punctuation(source_terminal: str, target_lang: str) -> str:
    if len(source_terminal) >= 2 and all(character in ".。…" for character in source_terminal):
        return "..." if target_lang == "英语" else "……"
    return _normalize_target_punctuation(source_terminal, target_lang)


def _apply_target_punctuation(source_text: str, translated_text: str, target_lang: str) -> str:
    """保持原文是否有句末标点，并转换为目标语言形式。"""
    translated_text = _normalize_target_punctuation(translated_text, target_lang)
    translated_body, _ = _split_terminal_punctuation(translated_text.rstrip())
    _, source_terminal = _split_terminal_punctuation(source_text.rstrip())
    return translated_body.rstrip() + _target_terminal_punctuation(source_terminal, target_lang)


def _is_short_software_ui_text(text: str) -> bool:
    """判断输入是否为独立的软件界面短文本。"""
    stripped_text = text.strip()
    if not stripped_text or len(stripped_text) > 40 or any(ending in stripped_text for ending in LINE_ENDINGS):
        return False
    if any(character in ".。!！?？;；" for character in stripped_text):
        return False
    return len(stripped_text.replace("_", " ").replace("-", " ").split()) <= 6


def _split_line_ending(line: str) -> tuple[str, str]:
    for line_ending in LINE_ENDINGS:
        if line.endswith(line_ending):
            return line[: -len(line_ending)], line_ending
    return line, ""


def _restore_source_format(source_text: str, translated_text: str, target_lang: str) -> str:
    """恢复原文换行以及每行首尾空白。"""
    source_lines = source_text.splitlines(keepends=True)
    translated_lines = translated_text.strip().splitlines(keepends=True)

    if len(source_lines) == len(translated_lines):
        restored_lines: list[str] = []
        for source_line, translated_line in zip(source_lines, translated_lines):
            source_content, source_ending = _split_line_ending(source_line)
            translated_content, _ = _split_line_ending(translated_line)
            leading, source_core, trailing = _split_outer_whitespace(source_content, " \t")
            if not source_core:
                restored_lines.append(source_content + source_ending)
                continue
            _, translated_core, _ = _split_outer_whitespace(translated_content, " \t")
            restored_lines.append(
                leading + _apply_target_punctuation(source_core, translated_core, target_lang) + trailing + source_ending
            )
        return "".join(restored_lines)

    source_nonempty_lines = [line for line in source_lines if _split_line_ending(line)[0].strip(" \t")]
    translated_nonempty_lines = [line for line in translated_lines if _split_line_ending(line)[0].strip(" \t")]
    if source_nonempty_lines and len(source_nonempty_lines) == len(translated_nonempty_lines):
        restored_lines = []
        translated_iterator = iter(translated_nonempty_lines)
        for source_line in source_lines:
            source_content, source_ending = _split_line_ending(source_line)
            leading, source_core, trailing = _split_outer_whitespace(source_content, " \t")
            if not source_core:
                restored_lines.append(source_content + source_ending)
                continue
            translated_content, _ = _split_line_ending(next(translated_iterator))
            _, translated_core, _ = _split_outer_whitespace(translated_content, " \t")
            restored_lines.append(
                leading + _apply_target_punctuation(source_core, translated_core, target_lang) + trailing + source_ending
            )
        return "".join(restored_lines)

    leading, source_core, trailing = _split_outer_whitespace(source_text)
    return leading + _apply_target_punctuation(source_core, translated_text.strip(), target_lang) + trailing


def _build_translation_prompt(text: str, target_lang: str) -> str:
    """构造简洁的 Hy-MT2 格式化翻译提示词。"""
    capitalization = "英语译文默认首字母大写，代码和大小写敏感内容除外。" if target_lang == "英语" else ""
    if _is_short_software_ui_text(text):
        task = (
            f"将以下独立的软件界面文本翻译为{target_lang}。使用准确、简短、可独立成立的标准界面术语，不增减语义。"
            "孤立文本按菜单项、按钮或参数标签处理。功能名称使用常见的导航或页面标题，不解释为安装、初始化等动作；"
            "配置选项类功能使用表示选项集合的复数名词标题，不使用表示搭建过程的词；"
            "操作使用祈使动词，不使用进行时；参数名称必须保留原文中的动作、对象和限定词。"
            "工业视觉中，不合格品处理指剔除机构功能。"
        )
    else:
        task = f"将以下文本准确翻译为{target_lang}，使用规范专业术语并保持换行、空行和缩进，不增减语义。"

    return (
        f"【专业背景】\n{DEFAULT_PROFESSIONAL_CONTEXT}\n\n【任务】\n{task}"
        f"原文无标点时不新增，有标点时使用{target_lang}规范标点。{capitalization}校验后只输出译文。"
        f"\n\n【文本】\n{text}"
    )


def _count_tokens(llm: Any, text: str) -> int:
    encoded_text = text.encode("utf-8")
    try:
        return len(llm.tokenize(encoded_text, add_bos=True, special=True))
    except TypeError:
        return len(llm.tokenize(encoded_text, add_bos=True))


def _validate_translation_request(data: Any) -> tuple[str, str]:
    if not isinstance(data, dict):
        raise ValueError("invalid_request")

    text = data.get("text")
    target_lang = data.get("target_lang", DEFAULT_TARGET_LANGUAGE)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text_required")
    if len(text) > MAX_TEXT_CHARACTERS:
        raise ValueError("text_too_long")
    if target_lang not in SUPPORTED_TARGET_LANGUAGES:
        raise ValueError("unsupported_target_lang")
    return text, target_lang


def _extract_translation(output: Any) -> str:
    try:
        content = output["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("模型未返回有效译文") from exc
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("模型未返回有效译文")
    return content.strip()


def _clean_translation(source_text: str, translated_text: str, target_lang: str) -> str:
    for prefix in TRANSLATION_PREFIXES:
        if translated_text.startswith(prefix):
            translated_text = translated_text[len(prefix) :].lstrip()
            break
    return _restore_source_format(source_text, translated_text, target_lang)


def _model_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def load_model() -> Llama:
    """加载程序目录中唯一的 GGUF 模型。"""
    model_dir = _model_directory()
    model_files = sorted(path for path in model_dir.iterdir() if path.is_file() and path.suffix.lower() == ".gguf")
    if not model_files:
        raise FileNotFoundError(f"当前文件夹中未找到 .gguf 模型文件：{model_dir}")
    if len(model_files) > 1:
        filenames = ", ".join(path.name for path in model_files)
        raise RuntimeError(f"当前文件夹中存在多个 .gguf 模型文件，请只保留一个：{filenames}")
    return Llama(model_path=str(model_files[0]), n_gpu_layers=0, n_ctx=MODEL_CONTEXT_SIZE, verbose=False)


def translate(llm: Any, text: str, target_lang: str = DEFAULT_TARGET_LANGUAGE) -> str:
    prompt = _build_translation_prompt(text, target_lang)
    if _count_tokens(llm, prompt) > MAX_PROMPT_TOKENS:
        raise ValueError("text_too_long")

    output = llm.create_chat_completion(
        messages=[{"role": "user", "content": prompt}],
        max_tokens=MAX_TRANSLATION_TOKENS,
        **INFERENCE_PARAMETERS,
    )
    return _clean_translation(text, _extract_translation(output), target_lang)


class TranslateHandler(BaseHTTPRequestHandler):
    """提供翻译网页和接口。"""

    llm: Any = None
    server_version = "OfflineTranslation"
    sys_version = ""

    def do_GET(self) -> None:
        if urlparse(self.path).path == "/":
            self._send_response(HTTPStatus.OK, INDEX_HTML_CONTENT, "text/html; charset=utf-8")
        else:
            self._send_error(HTTPStatus.NOT_FOUND, "not_found")

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/translate":
            self._send_error(HTTPStatus.NOT_FOUND, "not_found")
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0:
                raise ValueError
        except ValueError:
            self._send_error(HTTPStatus.BAD_REQUEST, "invalid_request")
            return
        if content_length > MAX_REQUEST_BYTES:
            self._send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "text_too_long")
            return

        try:
            data = json.loads(self.rfile.read(content_length).decode("utf-8"))
            text, target_lang = _validate_translation_request(data)
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_error(HTTPStatus.BAD_REQUEST, "invalid_request")
            return
        except ValueError as exc:
            error = str(exc)
            status = HTTPStatus.UNPROCESSABLE_ENTITY if error == "text_too_long" else HTTPStatus.BAD_REQUEST
            self._send_error(status, error)
            return

        try:
            translated_text = translate(self.llm, text, target_lang)
        except ValueError as exc:
            self._send_error(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc))
            return
        except Exception:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, "translation_failed")
            return

        self._send_response(HTTPStatus.OK, {"translation": translated_text})

    def _send_error(self, status: HTTPStatus, error: str) -> None:
        self._send_response(status, {"error": error})

    def _send_response(self, status: HTTPStatus, payload: Any, content_type: str | None = None) -> None:
        if isinstance(payload, (dict, list)):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            content_type = "application/json; charset=utf-8"
        else:
            body = str(payload).encode("utf-8")
            content_type = content_type or "text/plain; charset=utf-8"

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def log_message(self, message_format: str, *args: Any) -> None:
        pass


def run_api(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    llm = load_model()
    TranslateHandler.llm = llm
    server = HTTPServer((host, port), TranslateHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        TranslateHandler.llm = None
        llm.close()


def _show_fatal_error(message: str) -> None:
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, "Offline Translation", 0x10)
            return
        except Exception:
            pass
    if sys.stderr is not None:
        print(message, file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description="本地中英文离线翻译")
    parser.add_argument("--host", default=DEFAULT_HOST, help="监听地址")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="监听端口")
    args = parser.parse_args()
    try:
        run_api(args.host, args.port)
    except Exception as exc:
        _show_fatal_error(f"启动失败：{exc}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
