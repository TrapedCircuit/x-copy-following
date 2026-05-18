from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from copy_follower.cookies import extract_cookie_input, load_cookies, save_cookie_input


class CookieTests(unittest.TestCase):
    def test_load_playwright_storage_state(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "cookies.json"
            path.write_text(
                json.dumps(
                    {
                        "cookies": [
                            {
                                "name": "auth_token",
                                "value": "secret",
                                "domain": ".x.com",
                                "path": "/",
                                "secure": True,
                                "httpOnly": True,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            cookies = load_cookies(path)

            self.assertEqual(cookies[0]["name"], "auth_token")
            self.assertEqual(cookies[0]["domain"], ".x.com")

    def test_load_cookie_header(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "x_cookies.txt"
            path.write_text("auth_token=secret; ct0=csrf", encoding="utf-8")

            cookies = load_cookies(path)

            self.assertEqual([cookie["name"] for cookie in cookies], ["auth_token", "ct0"])
            self.assertTrue(cookies[0]["httpOnly"])
            self.assertEqual(cookies[1]["domain"], ".x.com")

    def test_extract_cookie_input_from_curl(self) -> None:
        raw = "curl 'https://x.com' -H 'accept: */*' -b 'auth_token=secret; ct0=csrf'"

        self.assertEqual(extract_cookie_input(raw), "auth_token=secret; ct0=csrf")

    def test_save_cookie_input_writes_mode_600(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "x_cookies.txt"

            count = save_cookie_input("auth_token=secret; ct0=csrf", path)

            self.assertEqual(count, 2)
            self.assertEqual(path.read_text(encoding="utf-8").strip(), "auth_token=secret; ct0=csrf")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_load_netscape_cookies_filters_to_x_domains(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "cookies.txt"
            path.write_text(
                "# Netscape HTTP Cookie File\n"
                "#HttpOnly_.x.com\tTRUE\t/\tTRUE\t1893456000\tauth_token\tsecret\n"
                ".example.com\tTRUE\t/\tTRUE\t1893456000\tignored\tvalue\n",
                encoding="utf-8",
            )

            cookies = load_cookies(path)

            self.assertEqual(len(cookies), 1)
            self.assertEqual(cookies[0]["name"], "auth_token")
            self.assertTrue(cookies[0]["httpOnly"])


if __name__ == "__main__":
    unittest.main()
