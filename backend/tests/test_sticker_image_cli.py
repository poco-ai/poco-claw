import base64
import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "assets/skills/gif-sticker-maker/scripts/minimax_image.py"
)


class StickerImageCliTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "cat.png"

    def run_cli(self, *args: str, base: str = "https://api.minimax.io/v1") -> None:
        with (
            patch.dict(
                os.environ, {"MINIMAX_API_BASE": base, "MINIMAX_API_KEY": "demo"}
            ),
            patch.object(
                sys, "argv", [str(SCRIPT), "a cat", "-o", str(self.output), *args]
            ),
        ):
            runpy.run_path(str(SCRIPT), run_name="__main__")

    @patch("requests.post")
    def test_h3_saves_base64_from_the_regional_endpoint(self, post: Mock) -> None:
        response = post.return_value
        response.status_code = 200
        response.json.return_value = {
            "data": [{"b64_json": base64.b64encode(b"cat").decode()}]
        }
        self.run_cli(
            "--model",
            "MiniMax-H3-Image-Highspeed",
            "--base64",
            base="https://api.minimaxi.com/v1/",
        )
        post.assert_called_once_with(
            "https://api.minimax.cn/v1/images/generations",
            headers={
                "Authorization": "Bearer demo",
                "Content-Type": "application/json",
            },
            json={
                "model": "MiniMax-H3-Image-Highspeed",
                "prompt": "a cat",
                "aspect_ratio": "1:1",
                "n": 1,
                "response_format": "b64_json",
                "output_format": "png",
                "disable_prompt_enhanced": True,
            },
            timeout=600,
            allow_redirects=False,
        )
        self.assertEqual(self.output.read_bytes(), b"cat")

    @patch("requests.get")
    @patch("requests.post")
    def test_partial_response_keeps_successes_with_their_indices(
        self, post: Mock, get: Mock
    ) -> None:
        response = post.return_value
        response.status_code = 200
        response.json.return_value = {
            "data": [
                {
                    "error": {
                        "code": "1027",
                        "message": "output image failed content safety check",
                    }
                },
                {"url": "https://example.org/image.png", "size": "1024x1024"},
            ]
        }
        get.return_value.content = b"cat"
        with self.assertRaisesRegex(SystemExit, "1 of 2 images failed"):
            self.run_cli("--model", "MiniMax-H3-Image", "-n", "2", "--optimize")
        self.assertFalse(self.output.with_name("cat-0.png").exists())
        self.assertEqual(self.output.with_name("cat-1.png").read_bytes(), b"cat")
        post.assert_called_once()
        self.assertEqual(
            post.call_args.args, ("https://api.minimax.io/v1/images/generations",)
        )
        self.assertFalse(post.call_args.kwargs["json"]["disable_prompt_enhanced"])
        get.assert_called_once_with("https://example.org/image.png", timeout=60)

    @patch("requests.post")
    def test_http_error_surfaces_the_message_without_replaying(
        self, post: Mock
    ) -> None:
        post.return_value.status_code = 429
        post.return_value.json.return_value = {
            "type": "error",
            "error": {
                "type": "rate_limit_error",
                "message": "rate limit exceeded",
            },
        }
        with self.assertRaisesRegex(SystemExit, "HTTP 429.*rate limit exceeded"):
            self.run_cli("--model", "MiniMax-H3-Image")
        post.assert_called_once()
        self.assertFalse(self.output.exists())

    @patch("requests.post")
    def test_legacy_character_reference_still_uses_its_original_format(
        self, post: Mock
    ) -> None:
        post.return_value.json.return_value = {"data": {"image_base64": ["Y2F0"]}}
        self.run_cli(
            "--subject-ref",
            "https://example.org/reference.png",
            "--seed",
            "7",
            "--base64",
        )
        self.assertEqual(self.output.read_bytes(), b"cat")
        self.assertEqual(
            post.call_args.args, ("https://api.minimax.io/v1/image_generation",)
        )
        payload = post.call_args.kwargs["json"]
        self.assertEqual(
            payload["subject_reference"],
            [{"type": "character", "image_file": "https://example.org/reference.png"}],
        )
        self.assertEqual(payload["seed"], 7)
        self.assertEqual(payload["response_format"], "base64")

    @patch("requests.post")
    def test_h3_rejects_reference_input_before_reading_the_file(
        self, post: Mock
    ) -> None:
        with self.assertRaises(SystemExit):
            self.run_cli("--model", "MiniMax-H3-Image", "--subject-ref", "absent.png")
        post.assert_not_called()
