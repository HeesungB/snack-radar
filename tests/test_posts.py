import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))
import posts  # noqa: E402


class Posts(unittest.TestCase):
    def ask(self, path, read):
        h, got = posts.handler.__new__(posts.handler), {}
        h.path, h.wfile = path, io.BytesIO()
        h.send_response = lambda c: got.update(code=c)
        h.send_header = lambda k, v: None
        h.end_headers = lambda: None
        with mock.patch.dict(posts.READ, {"/api/posts?store=cu": read}):
            h.do_GET()
        return got["code"], json.loads(h.wfile.getvalue())

    def test_seen_posts_come_from_the_file_shipped_with_the_server(self):
        """저장소를 비공개로 바꿔도 읽을 수 있어야 한다."""
        code, got = self.ask("/api/posts?store=cu", lambda seen: sorted(seen)[:1])
        self.assertEqual((code, got), (200, sorted(json.loads((ROOT / "data/seen.json").read_text("utf-8")))[:1]))

    def test_unknown_address(self):
        self.assertEqual(self.ask("/api/posts?store=gs25", None)[0], 404)

    def test_needed_files_are_uploaded(self):
        allowed = (ROOT / ".vercelignore").read_text("utf-8").split()
        for path in ("!/api", "!/docs", "!/collect.py", "!/data/seen.json"):
            self.assertIn(path, allowed)
        self.assertLess(allowed.index("/data/*"), allowed.index("!/data/seen.json"))


if __name__ == "__main__":
    unittest.main()
