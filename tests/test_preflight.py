import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import config
import main


class ConfigTests(unittest.TestCase):
    def test_render_only_still_validates_gemini_key(self):
        with patch.object(config, "GEMINI_API_KEY", ""):
            with self.assertRaisesRegex(ValueError, "GEMINI_API_KEY"):
                config.validate_config(require_upload=False)

    def test_render_only_does_not_require_youtube_settings(self):
        with patch.multiple(
            config, GEMINI_API_KEY="test", UPLOAD_PRIVACY="invalid"
        ):
            config.validate_config(require_upload=False)

    def test_cached_token_can_be_used_without_client_secret(self):
        with tempfile.TemporaryDirectory() as folder:
            token = Path(folder) / "token.json"
            token.touch()
            with patch.multiple(
                config,
                GEMINI_API_KEY="test",
                UPLOAD_PRIVACY="private",
                TOKEN_PATH=token,
                YOUTUBE_CLIENT_SECRET_PATH=str(Path(folder) / "missing.json"),
            ):
                config.validate_config()

    def test_cli_preflights_render_only_mode_before_starting(self):
        validate = Mock(side_effect=ValueError("missing key"))
        with (
            patch("sys.argv", ["main.py", "example", "--skip-upload"]),
            patch.object(main, "_load_config_validator", return_value=validate),
            patch.object(main, "run_pipeline") as pipeline,
            patch("builtins.print"),
        ):
            with self.assertRaises(SystemExit) as result:
                main.main()
        self.assertEqual(result.exception.code, 1)
        validate.assert_called_once_with(require_upload=False)
        pipeline.assert_not_called()


if __name__ == "__main__":
    unittest.main()
