from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from copy_follower.api_collect import (
    extract_bottom_cursor,
    extract_users_from_following_response,
    parse_curl_command,
    save_curl_input,
)
from copy_follower.cookies import extract_user_id_from_cookie_header


class ApiCollectTests(unittest.TestCase):
    def test_parse_curl_command_extracts_url_headers_and_cookie(self) -> None:
        raw = (
            "curl 'https://x.com/i/api/graphql/op/Following?variables=%7B%7D' "
            "-H 'authorization: Bearer token' "
            "-H 'referer: https://x.com/example/following' "
            "-b 'auth_token=secret; ct0=csrf; twid=u%3D123'"
        )

        parsed = parse_curl_command(raw)

        self.assertIn("/Following", parsed.url)
        self.assertEqual(parsed.headers["authorization"], "Bearer token")
        self.assertEqual(parsed.headers["referer"], "https://x.com/example/following")
        self.assertEqual(parsed.cookie_header, "auth_token=secret; ct0=csrf; twid=u%3D123")

    def test_extract_users_and_bottom_cursor_from_response(self) -> None:
        response = {
            "data": {
                "user": {
                    "result": {
                        "timeline": {
                            "timeline": {
                                "instructions": [
                                    {
                                        "entries": [
                                            {
                                                "content": {
                                                    "itemContent": {
                                                        "user_results": {
                                                            "result": {
                                                                "__typename": "User",
                                                                "legacy": {
                                                                    "screen_name": "example",
                                                                    "name": "Example",
                                                                    "description": "Bio",
                                                                    "protected": True,
                                                                },
                                                            }
                                                        }
                                                    }
                                                }
                                            },
                                            {
                                                "content": {
                                                    "cursorType": "Bottom",
                                                    "value": "cursor-value",
                                                }
                                            },
                                        ]
                                    }
                                ]
                            }
                        }
                    }
                }
            }
        }

        users = extract_users_from_following_response(response)

        self.assertEqual(len(users), 1)
        self.assertEqual(users[0].handle, "example")
        self.assertEqual(users[0].display_name, "Example")
        self.assertEqual(users[0].bio, "Bio")
        self.assertIs(users[0].is_protected, True)
        self.assertEqual(extract_bottom_cursor(response), "cursor-value")

    def test_extract_user_id_from_cookie_header(self) -> None:
        self.assertEqual(extract_user_id_from_cookie_header("twid=u%3D1434160275775639552"), "1434160275775639552")
        self.assertIsNone(extract_user_id_from_cookie_header("auth_token=secret"))

    def test_save_curl_input_requires_following_endpoint(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "x_following.curl"

            save_curl_input("curl 'https://x.com/i/api/graphql/op/Following?variables=%7B%7D'", path)

            self.assertTrue(path.exists())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

            with self.assertRaises(ValueError):
                save_curl_input("curl 'https://x.com/home'", path)


if __name__ == "__main__":
    unittest.main()
