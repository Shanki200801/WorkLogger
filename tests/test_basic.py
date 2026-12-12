import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import collectors, session_scan, summarizer


class T(unittest.TestCase):
    def test_prompt_filter(self):
        self.assertIsNone(session_scan._prompt_text({"message": {"content": "<system-reminder>x"}}))
        self.assertEqual(session_scan._prompt_text({"message": {"content": [{"type": "text", "text": " hi "}]}}), "hi")

    def test_web_url(self):
        self.assertEqual(collectors._web_url("git@github.com:a/b.git"), "https://github.com/a/b")

    def test_extract_json(self):
        self.assertEqual(summarizer._extract_json('```json\n{"a":1}\n```'), {"a": 1})


if __name__ == "__main__":
    unittest.main()
