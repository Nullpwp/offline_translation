import json
import threading
import unittest
import urllib.request

import app


class FakeLlama:
    def __init__(self, translation: str = "译文") -> None:
        self.translation = translation
        self.calls: list[dict] = []

    def tokenize(self, text: bytes, add_bos: bool = True, special: bool = True) -> list[int]:
        return list(range(len(text) + int(add_bos)))

    def create_chat_completion(self, **kwargs):
        self.calls.append(kwargs)
        return {"choices": [{"message": {"content": self.translation}}]}


class TranslationFormattingTests(unittest.TestCase):
    def test_terminal_punctuation_uses_target_language(self) -> None:
        self.assertEqual(app._apply_target_punctuation("你好。", "Hello。", "英语"), "Hello.")
        self.assertEqual(app._apply_target_punctuation("Hello.", "你好.", "中文"), "你好。")
        self.assertEqual(app._apply_target_punctuation("等等……", "And so on…", "英语"), "And so on...")
        self.assertEqual(app._apply_target_punctuation("Wait...", "等等...", "中文"), "等等……")

    def test_technical_punctuation_is_preserved(self) -> None:
        translated = app._normalize_target_punctuation("版本 1.2, https://example.com:8080!", "中文")
        self.assertEqual(translated, "版本 1.2， https://example.com:8080！")

    def test_format_is_restored(self) -> None:
        source = "  设置  \r\n\r\n关于\n"
        translated = "Settings\nAbout"
        self.assertEqual(app._restore_source_format(source, translated, "英语"), "  Settings  \r\n\r\nAbout\n")

    def test_prompt_is_concise_without_fixed_translations(self) -> None:
        prompt = app._build_translation_prompt("关于", "英语")
        self.assertIn("可独立成立的标准界面术语", prompt)
        self.assertIn("功能名称使用常见的导航或页面标题", prompt)
        self.assertIn("配置选项类功能使用表示选项集合的复数名词标题", prompt)
        self.assertIn("参数名称必须保留原文中的动作、对象和限定词", prompt)
        self.assertIn("英语译文默认首字母大写", prompt)
        self.assertIn("校验后只输出译文", prompt)
        self.assertNotIn("About", prompt)
        self.assertNotIn("Regarding", prompt)


class TranslationTests(unittest.TestCase):
    def test_translation_uses_deterministic_parameters(self) -> None:
        llm = FakeLlama("Don't。")
        self.assertEqual(app.translate(llm, "不要。", "英语"), "Don't.")
        self.assertEqual(llm.calls[0]["temperature"], 0.0)
        self.assertNotIn("stream", llm.calls[0])

    def test_empty_model_output_is_rejected(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "模型未返回有效译文"):
            app.translate(FakeLlama(""), "Hello", "中文")

    def test_text_exceeding_context_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "text_too_long"):
            app.translate(FakeLlama(), "a" * app.MAX_PROMPT_TOKENS, "中文")

    def test_request_validation(self) -> None:
        self.assertEqual(app._validate_translation_request({"text": "Hello", "target_lang": "中文"}), ("Hello", "中文"))
        for data in ({}, {"text": " "}, {"text": "Hello", "target_lang": "日语"}, []):
            with self.subTest(data=data), self.assertRaises(ValueError):
                app._validate_translation_request(data)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        app.TranslateHandler.llm = FakeLlama("Settings")
        cls.server = app.HTTPServer(("127.0.0.1", 0), app.TranslateHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        app.TranslateHandler.llm = None

    def test_page_and_translation_endpoint(self) -> None:
        with urllib.request.urlopen(f"{self.base_url}/", timeout=2) as response:
            self.assertEqual(response.status, 200)
            page = response.read().decode("utf-8")
        self.assertIn('id="clearBtn"', page)
        self.assertIn('placeholder="输入或粘贴要翻译的文本"', page)
        self.assertIn('aria-live="assertive"', page)

        request = urllib.request.Request(
            f"{self.base_url}/translate",
            data=json.dumps({"text": "设置", "target_lang": "英语"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
        self.assertEqual(payload, {"translation": "Settings"})

if __name__ == "__main__":
    unittest.main()
