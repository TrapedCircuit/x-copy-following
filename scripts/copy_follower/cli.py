from __future__ import annotations

import argparse
import getpass
import subprocess
from pathlib import Path

from .api_collect import collect_following_via_api, save_curl_input
from .cookies import save_cookie_input
from .json_writer import write_users_json
from .x_collect import collect_authenticated_following, collect_following, normalize_browser, normalize_handle


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="x-following-export",
        description="Read-only local exporter for X following lists.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    collect = subparsers.add_parser("collect", help="collect an account's following list")
    collect_source = collect.add_mutually_exclusive_group(required=True)
    collect_source.add_argument("--source", help="source X handle, with or without @")
    collect_source.add_argument("--me", action="store_true", help="collect following from the current logged-in X account")
    collect.add_argument("--limit", type=int, default=500, help="maximum accounts to collect")
    collect.add_argument("--out", type=Path, help="output JSON path; defaults to data/<source>_following.json")
    collect.add_argument(
        "--profile-dir",
        type=Path,
        default=Path(".local/browser-profile"),
        help="local Playwright browser profile directory",
    )
    collect.add_argument(
        "--browser",
        default="chromium",
        help="browser engine to launch: chromium, chrome, or msedge",
    )
    collect.add_argument(
        "--cookies",
        type=Path,
        help="local cookie file to inject; supports Playwright JSON, cookie JSON arrays, cookies.txt, or Cookie header text",
    )
    collect.add_argument("--headless", action="store_true", help="run browser without UI if already logged in")

    save_cookies = subparsers.add_parser("save-cookies", help="write a local cookie file without echoing secrets")
    save_cookies.add_argument("--out", type=Path, default=Path("x_cookies.txt"), help="cookie file to write")
    save_cookies.add_argument(
        "--from-clipboard",
        action="store_true",
        help="read cookie text or a full curl command from the macOS clipboard",
    )

    save_curl = subparsers.add_parser("save-curl", help="write a local X Following API curl file without echoing secrets")
    save_curl.add_argument("--out", type=Path, default=Path("x_following.curl"), help="curl file to write")
    save_curl.add_argument(
        "--from-clipboard",
        action="store_true",
        help="read the full curl command from the macOS clipboard",
    )

    collect_api = subparsers.add_parser("collect-api", help="collect following via a saved X Following API curl")
    collect_api.add_argument("--curl", type=Path, default=Path("x_following.curl"), help="saved X Following API curl file")
    collect_api.add_argument("--limit", type=int, default=500, help="maximum accounts to collect")
    collect_api.add_argument("--out", type=Path, default=Path("my_following.json"), help="output JSON path")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "collect":
        browser = normalize_browser(args.browser)
        if args.me:
            source, users = collect_authenticated_following(
                limit=args.limit,
                profile_dir=args.profile_dir,
                headless=args.headless,
                browser=browser,
                cookies_path=args.cookies,
            )
        else:
            source = normalize_handle(args.source)
            if source.upper() == "HANDLE":
                parser.error("--source HANDLE is a placeholder; replace it with a real X handle, for example --source elonmusk")
            users = collect_following(
                source=source,
                limit=args.limit,
                profile_dir=args.profile_dir,
                headless=args.headless,
                browser=browser,
                cookies_path=args.cookies,
            )

        output_path = args.out or Path("data") / f"{source}_following.json"
        payload = write_users_json(output_path, source, users)
        print(f"wrote {payload['count']} users to {output_path}")
        return 0

    if args.command == "save-cookies":
        if args.from_clipboard:
            result = subprocess.run(["pbpaste"], check=True, capture_output=True, text=True)
            raw_cookie_input = result.stdout
        else:
            raw_cookie_input = getpass.getpass("Paste Cookie header or curl command (input hidden): ")

        count = save_cookie_input(raw_cookie_input, args.out)
        print(f"wrote {count} cookies to {args.out}")
        return 0

    if args.command == "save-curl":
        if args.from_clipboard:
            result = subprocess.run(["pbpaste"], check=True, capture_output=True, text=True)
            raw_curl_input = result.stdout
        else:
            raw_curl_input = getpass.getpass("Paste full Following API curl command (input hidden): ")

        save_curl_input(raw_curl_input, args.out)
        print(f"wrote Following API curl to {args.out}")
        return 0

    if args.command == "collect-api":
        source, users = collect_following_via_api(args.curl, args.limit)
        payload = write_users_json(args.out, source, users)
        print(f"wrote {payload['count']} users to {args.out}")
        return 0

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
