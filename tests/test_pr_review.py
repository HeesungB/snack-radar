import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / ".github"))
import pr_review as review


class Review(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, PR_NUMBER="25", PR_HEAD="abc",
                              GITHUB_REPOSITORY="example/snacks", GEMINI_API_KEY="test-key")
        env.start()
        self.addCleanup(env.stop)
        self.pr = {"head": {"sha": "abc"}, "state": "open", "draft": False, "changed_files": 2}
        self.file = {"filename": "build.py", "patch": "+print(1)"}

    def test_only_allowed_patches_fit(self):
        files = [{"filename": name, "patch": "private"} for name in (
            "data/insta.json", "data/posts.py", "docs/index.html", "tests/test_insta.py",
            "tests/test_insta_photos.py", ".env", "token.pem")]
        files += [dict(self.file, previous_filename="docs/index.html"),
                  dict(self.file, patch="x" * review.MAX_CHARS), {"filename": "photo.py"}, self.file]
        self.assertEqual(review.patches(files), [self.file])

    @mock.patch.object(review.urllib.request, "urlopen")
    def test_neon_interaction(self, open_url):
        message = {"type": "model_output", "content": [{"type": "text", "text": "결과"}]}
        result = {"status": "completed", "steps": [{"type": "thought"}, message]}
        read = open_url.return_value.__enter__.return_value.read
        read.return_value = json.dumps(result).encode()
        self.assertEqual(review.review([self.file]), "결과")
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "https://generativelanguage.googleapis.com/v1beta/interactions")
        self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
        self.assertNotIn(b"test-key", request.data)
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "gemini-4-neon")
        self.assertFalse(payload["store"])
        self.assertEqual(payload["system_instruction"], review.INSTRUCTIONS)
        self.assertEqual(json.loads(payload["input"]), [self.file])
        for bad in (dict(result, status="incomplete"), {"status": "completed", "steps": []}):
            read.return_value = json.dumps(bad).encode()
            with self.assertRaises(SystemExit):
                review.review([self.file])

    @mock.patch.object(review.urllib.request, "urlopen")
    def test_key_and_model_access(self, open_url):
        with mock.patch.dict(os.environ, GEMINI_API_KEY=""):
            with self.assertRaisesRegex(SystemExit, "GEMINI_API_KEY"):
                review.review([self.file])
        open_url.assert_not_called()
        open_url.side_effect = review.urllib.error.HTTPError("url", 403, "test-key", {}, None)
        with self.assertRaisesRegex(SystemExit, "403.*사용 권한") as err:
            review.review([self.file])
        self.assertNotIn("test-key", str(err.exception))
        open_url.assert_called_once()

    @mock.patch.object(review, "github")
    @mock.patch.object(review, "review", return_value="결과\n@user")
    def test_updates_only_own_comment_across_pages(self, ask, gh):
        other = {"id": 1, "user": {"login": "other"}, "body": review.MARKER}
        bot = dict(other, id=2, user={"login": "github-actions[bot]"})
        gh.side_effect = [self.pr, [[], [self.file]], [[other], [bot]], self.pr, {}]
        review.main()
        ask.assert_called_once_with([self.file])
        self.assertEqual(gh.call_args.args, ("issues/comments/2", "--method", "PATCH"))
        body = gh.call_args.kwargs["body"]
        self.assertIn("Gemini Neon", body)
        self.assertIn("2개 중 1개", body)
        self.assertIn("    결과\n    @user", body)

    @mock.patch.object(review, "github")
    @mock.patch.object(review, "review")
    def test_no_patch_skips_api_and_explains(self, ask, gh):
        gh.side_effect = [self.pr, [[]], [[]], self.pr, {}]
        review.main()
        ask.assert_not_called()
        self.assertEqual(gh.call_args.args, ("issues/25/comments", "--method", "POST"))
        self.assertIn("0개", gh.call_args.kwargs["body"])

    @mock.patch.object(review, "github")
    @mock.patch.object(review, "review", return_value="결과")
    def test_old_commit_does_not_publish(self, ask, gh):
        newer = dict(self.pr, head={"sha": "def"})
        gh.side_effect = [self.pr, [[self.file]], [[]], newer, newer]
        review.main()
        review.main()
        ask.assert_called_once()
        self.assertEqual(gh.call_count, 5)
