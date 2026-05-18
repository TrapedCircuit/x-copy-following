from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from copy_follower.x_collect import (
    extract_handle_from_profile_url,
    extract_mentioned_handle,
    extract_user_id_from_twid,
    normalize_browser,
    normalize_handle,
    parse_display_name,
    user_from_anchor,
)


class XCollectTests(unittest.TestCase):
    def test_normalize_handle_accepts_at_prefix(self) -> None:
        self.assertEqual(normalize_handle("@Example_123"), "Example_123")

    def test_normalize_handle_rejects_invalid_handles(self) -> None:
        for value in ("", "@too-long-handle-name", "has-dash", "has space"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    normalize_handle(value)

    def test_normalize_browser(self) -> None:
        self.assertEqual(normalize_browser("Chrome"), "chrome")
        with self.assertRaises(ValueError):
            normalize_browser("safari")

    def test_extract_handle_from_profile_url_filters_reserved_paths(self) -> None:
        self.assertIsNone(extract_handle_from_profile_url("/home"))
        self.assertIsNone(extract_handle_from_profile_url("https://x.com/i/bookmarks"))
        self.assertEqual(extract_handle_from_profile_url("/jack"), "jack")
        self.assertEqual(extract_handle_from_profile_url("https://twitter.com/Example_1"), "Example_1")

    def test_extract_handle_from_profile_url_ignores_other_domains(self) -> None:
        self.assertIsNone(extract_handle_from_profile_url("https://example.com/jack"))

    def test_parse_display_name_skips_handle_lines(self) -> None:
        text = "Display Name\n@example\nFollow"
        self.assertEqual(parse_display_name(text, "example"), "Display Name")

    def test_extract_mentioned_handle(self) -> None:
        self.assertEqual(extract_mentioned_handle("Display Name\n@example_123"), "example_123")
        self.assertIsNone(extract_mentioned_handle("Display Name only"))

    def test_extract_user_id_from_twid(self) -> None:
        self.assertEqual(extract_user_id_from_twid("u%3D1434160275775639552"), "1434160275775639552")
        self.assertEqual(extract_user_id_from_twid("1434160275775639552"), "1434160275775639552")
        self.assertIsNone(extract_user_id_from_twid("u%3Dnot-a-number"))

    def test_user_from_anchor_builds_minimal_record(self) -> None:
        user = user_from_anchor({"href": "/example", "text": "Example User\n@example"})

        self.assertIsNotNone(user)
        assert user is not None
        self.assertEqual(user.handle, "example")
        self.assertEqual(user.display_name, "Example User")
        self.assertEqual(user.profile_url, "https://x.com/example")
        self.assertIsNone(user.bio)


if __name__ == "__main__":
    unittest.main()
