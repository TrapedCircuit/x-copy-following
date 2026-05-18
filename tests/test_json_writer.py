from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from copy_follower.json_writer import build_payload, write_users_json
from copy_follower.models import XUser


class JsonWriterTests(unittest.TestCase):
    def test_build_payload_dedupes_and_sorts_users(self) -> None:
        users = [
            XUser(handle="Beta", display_name="Beta", profile_url="https://x.com/Beta"),
            XUser(handle="alpha", display_name="Alpha", profile_url="https://x.com/alpha"),
            XUser(handle="beta", display_name="Duplicate", profile_url="https://x.com/beta"),
        ]

        payload = build_payload("source", users)

        self.assertEqual(payload["source"], "source")
        self.assertEqual(payload["relation"], "following")
        self.assertEqual(payload["count"], 2)
        self.assertEqual([user["handle"] for user in payload["users"]], ["alpha", "Beta"])
        self.assertTrue(str(payload["collected_at"]).endswith("Z"))

    def test_write_users_json_writes_valid_payload(self) -> None:
        with self.subTest("atomic write leaves final JSON"):
            with TemporaryDirectory() as tmp_dir:
                path = Path(tmp_dir) / "following.json"
                write_users_json(
                    path,
                    "source",
                    [XUser(handle="example", display_name="Example", profile_url="https://x.com/example")],
                )

                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(data["count"], 1)
                self.assertEqual(data["users"][0]["handle"], "example")
                self.assertIsNone(data["users"][0]["is_protected"])

    def test_write_users_json_rejects_file_as_parent_directory(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            parent_file = Path(tmp_dir) / "data"
            parent_file.write_text("not a directory", encoding="utf-8")

            with self.assertRaisesRegex(NotADirectoryError, "not a directory"):
                write_users_json(parent_file / "following.json", "source", [])


if __name__ == "__main__":
    unittest.main()
