from __future__ import annotations

import json
import os
import shlex
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cookies import extract_user_id_from_cookie_header
from .models import XUser
from .x_collect import profile_url_for


@dataclass(frozen=True, slots=True)
class CurlRequest:
    url: str
    headers: dict[str, str]
    cookie_header: str | None


def save_curl_input(raw: str, path: Path) -> None:
    parsed = parse_curl_command(raw)
    if "Following" not in urllib.parse.urlparse(parsed.url).path:
        raise ValueError("curl command does not look like an X Following GraphQL request")
    path.write_text(raw.strip() + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def collect_following_via_api(
    curl_path: Path,
    limit: int,
    delay_seconds: float = 0.8,
    max_empty_pages: int = 3,
) -> tuple[str, list[XUser]]:
    if limit < 1:
        raise ValueError("limit must be at least 1")

    parsed = parse_curl_command(curl_path.read_text(encoding="utf-8"))
    source = _source_label(parsed)
    users: dict[str, XUser] = {}
    cursor: str | None = None
    empty_pages = 0
    page_number = 0

    while len(users) < limit:
        page_number += 1
        before_count = len(users)
        response = _fetch_following_page(parsed, count=min(100, limit - len(users)), cursor=cursor)
        page_users = extract_users_from_following_response(response)
        for user in page_users:
            users.setdefault(user.handle.lower(), user)
            if len(users) >= limit:
                break

        new_count = len(users) - before_count
        print(f"page {page_number}: fetched {len(page_users)} users, {new_count} new, total {len(users)}")
        if new_count == 0:
            empty_pages += 1
        else:
            empty_pages = 0
        if empty_pages >= max_empty_pages:
            print(f"stopped after {empty_pages} pages without new users")
            break

        next_cursor = extract_bottom_cursor(response)
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        time.sleep(delay_seconds)

    return source, list(users.values())


def parse_curl_command(raw: str) -> CurlRequest:
    command = raw.replace("\\\n", " ")
    parts = shlex.split(command)
    if not parts or parts[0] != "curl":
        raise ValueError("expected a curl command")

    url: str | None = None
    headers: dict[str, str] = {}
    cookie_header: str | None = None

    index = 1
    while index < len(parts):
        part = parts[index]
        if part in {"-H", "--header"} and index + 1 < len(parts):
            name, value = _parse_header(parts[index + 1])
            if name:
                headers[name.lower()] = value
            index += 2
            continue
        if part in {"-b", "--cookie"} and index + 1 < len(parts):
            cookie_header = parts[index + 1]
            index += 2
            continue
        if not part.startswith("-") and url is None:
            url = part
        index += 1

    if not url:
        raise ValueError("curl command did not include a URL")
    return CurlRequest(url=url, headers=headers, cookie_header=cookie_header)


def extract_users_from_following_response(data: Any) -> list[XUser]:
    users: dict[str, XUser] = {}
    for node in _walk_json(data):
        if not isinstance(node, dict):
            continue
        result = None
        user_results = node.get("user_results")
        if isinstance(user_results, dict) and isinstance(user_results.get("result"), dict):
            result = user_results["result"]
        elif node.get("__typename") == "User":
            result = node

        if not isinstance(result, dict):
            continue
        user = _user_from_result(result)
        if user:
            users.setdefault(user.handle.lower(), user)
    return list(users.values())


def extract_bottom_cursor(data: Any) -> str | None:
    for node in _walk_json(data):
        if not isinstance(node, dict):
            continue
        if node.get("cursorType") == "Bottom" and isinstance(node.get("value"), str):
            return node["value"]
    return None


def _fetch_following_page(curl: CurlRequest, count: int, cursor: str | None) -> Any:
    url = _page_url(curl.url, count=count, cursor=cursor)
    headers = dict(curl.headers)
    headers.setdefault("accept", "*/*")
    headers.setdefault("content-type", "application/json")
    headers.setdefault("x-twitter-active-user", "yes")
    headers.setdefault("x-twitter-auth-type", "OAuth2Session")
    if curl.cookie_header:
        headers["cookie"] = curl.cookie_header
        csrf = _cookie_value(curl.cookie_header, "ct0")
        if csrf:
            headers["x-csrf-token"] = csrf

    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        if exc.code == 401:
            raise RuntimeError(
                "X Following API returned HTTP 401: authentication failed. "
                "Copy a fresh Following request as curl from the logged-in account, then run `copy-follower save-curl` again."
            ) from exc
        raise RuntimeError(f"X Following API returned HTTP {exc.code}: {body[:300]}") from exc


def _page_url(url: str, count: int, cursor: str | None) -> str:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    variables = _json_query_param(query, "variables")
    variables["count"] = count
    if cursor:
        variables["cursor"] = cursor
    else:
        variables.pop("cursor", None)

    query["variables"] = [json.dumps(variables, separators=(",", ":"))]
    encoded = urllib.parse.urlencode(query, doseq=True)
    return urllib.parse.urlunparse(parsed._replace(query=encoded))


def _json_query_param(query: dict[str, list[str]], name: str) -> dict[str, Any]:
    values = query.get(name)
    if not values:
        raise ValueError(f"Following API URL is missing {name}= query parameter")
    data = json.loads(values[0])
    if not isinstance(data, dict):
        raise ValueError(f"{name}= query parameter must be a JSON object")
    return data


def _source_label(curl: CurlRequest) -> str:
    referer = curl.headers.get("referer", "")
    path_parts = [part for part in urllib.parse.urlparse(referer).path.split("/") if part]
    if path_parts:
        return path_parts[0]
    if curl.cookie_header:
        user_id = extract_user_id_from_cookie_header(curl.cookie_header)
        if user_id:
            return f"user_{user_id}"
    return "me"


def _user_from_result(result: dict[str, Any]) -> XUser | None:
    legacy = result.get("legacy")
    if not isinstance(legacy, dict):
        legacy = {}
    core = result.get("core")
    if not isinstance(core, dict):
        core = {}

    handle = legacy.get("screen_name") or core.get("screen_name")
    if not isinstance(handle, str) or not handle:
        return None

    display_name = legacy.get("name") or core.get("name")
    if not isinstance(display_name, str) or not display_name:
        display_name = None

    bio = legacy.get("description")
    if not isinstance(bio, str) or not bio:
        bio = None

    protected = legacy.get("protected")
    is_protected = protected if isinstance(protected, bool) else None

    return XUser(
        handle=handle,
        display_name=display_name,
        profile_url=profile_url_for(handle),
        bio=bio,
        is_protected=is_protected,
    )


def _walk_json(value: Any):
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_json(child)


def _parse_header(value: str) -> tuple[str | None, str]:
    if ":" not in value:
        return None, ""
    name, header_value = value.split(":", 1)
    return name.strip(), header_value.strip()


def _cookie_value(cookie_header: str, name: str) -> str | None:
    for part in cookie_header.split(";"):
        if "=" not in part:
            continue
        cookie_name, value = part.split("=", 1)
        if cookie_name.strip() == name:
            return value.strip().strip('"')
    return None
