from __future__ import annotations

import json
import os
import shlex
from pathlib import Path
from typing import Any
from urllib.parse import unquote


def load_cookies(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        raise FileNotFoundError(f"cookie file not found: {path}")

    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError(f"cookie file is empty: {path}")

    return load_cookies_text(raw)


def load_cookies_text(raw: str) -> list[dict[str, object]]:
    raw = extract_cookie_input(raw)

    if raw.startswith("{") or raw.startswith("["):
        return _load_json_cookies(raw)
    if "\t" in raw and any(len(line.split("\t")) == 7 for line in raw.splitlines()):
        return _load_netscape_cookies(raw)
    return _load_cookie_header(raw)


def save_cookie_input(raw: str, path: Path) -> int:
    cookie_input = extract_cookie_input(raw)
    cookies = load_cookies_text(cookie_input)
    path.write_text(cookie_input.strip() + "\n", encoding="utf-8")
    os.chmod(path, 0o600)
    return len(cookies)


def extract_cookie_input(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise ValueError("cookie input is empty")

    normalized = value.replace("\\\n", " ")
    try:
        parts = shlex.split(normalized)
    except ValueError:
        parts = []

    for index, part in enumerate(parts[:-1]):
        if part in {"-b", "--cookie", "--cookie-jar"}:
            return parts[index + 1].strip()

    lower = value.lower()
    if lower.startswith("cookie:"):
        return value.split(":", 1)[1].strip()
    return value


def extract_user_id_from_cookie_header(cookie_header: str) -> str | None:
    for part in cookie_header.split(";"):
        if "=" not in part:
            continue
        name, value = part.split("=", 1)
        if name.strip() != "twid":
            continue
        decoded = unquote(value.strip().strip('"'))
        if decoded.startswith("u="):
            decoded = decoded.removeprefix("u=")
        return decoded if decoded.isdigit() else None
    return None


def _load_json_cookies(raw: str) -> list[dict[str, object]]:
    data = json.loads(raw)
    if isinstance(data, dict):
        cookies = data.get("cookies")
    else:
        cookies = data

    if not isinstance(cookies, list):
        raise ValueError("JSON cookie file must be a cookie list or an object with a cookies list")

    normalized = [_normalize_cookie(cookie) for cookie in cookies if isinstance(cookie, dict)]
    if not normalized:
        raise ValueError("JSON cookie file did not contain any usable cookies")
    return normalized


def _load_netscape_cookies(raw: str) -> list[dict[str, object]]:
    cookies: list[dict[str, object]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        http_only = False
        if line.startswith("#HttpOnly_"):
            line = line.removeprefix("#HttpOnly_")
            http_only = True
        elif line.startswith("#"):
            continue

        parts = line.split("\t")
        if len(parts) != 7:
            continue
        domain, _include_subdomains, path, secure, expires, name, value = parts
        if not _is_x_cookie_domain(domain):
            continue
        cookie: dict[str, object] = {
            "name": name,
            "value": value,
            "domain": domain,
            "path": path or "/",
            "secure": secure.upper() == "TRUE",
        }
        if http_only:
            cookie["httpOnly"] = True
        if expires.isdigit() and int(expires) > 0:
            cookie["expires"] = int(expires)
        cookies.append(cookie)

    if not cookies:
        raise ValueError("cookies.txt did not contain any x.com/twitter.com cookies")
    return cookies


def _load_cookie_header(raw: str) -> list[dict[str, object]]:
    cookies: list[dict[str, object]] = []
    for part in raw.replace("\n", ";").split(";"):
        if "=" not in part:
            continue
        name, value = part.split("=", 1)
        name = name.strip()
        value = value.strip()
        if not name or not value:
            continue
        cookies.append(
            {
                "name": name,
                "value": value,
                "domain": ".x.com",
                "path": "/",
                "secure": True,
                "httpOnly": name == "auth_token",
                "sameSite": "Lax",
            }
        )

    if not cookies:
        raise ValueError("cookie header file did not contain any name=value pairs")
    return cookies


def _normalize_cookie(cookie: dict[str, Any]) -> dict[str, object]:
    name = str(cookie.get("name", "")).strip()
    value = str(cookie.get("value", "")).strip()
    if not name or not value:
        raise ValueError("cookie entries must include name and value")

    normalized: dict[str, object] = {"name": name, "value": value}

    domain = cookie.get("domain")
    url = cookie.get("url")
    if isinstance(domain, str) and domain:
        normalized["domain"] = domain
    elif isinstance(url, str) and url:
        normalized["url"] = url
    else:
        normalized["domain"] = ".x.com"

    normalized["path"] = str(cookie.get("path") or "/")

    for field in ("secure", "httpOnly"):
        if field in cookie:
            normalized[field] = bool(cookie[field])

    expires = cookie.get("expires", cookie.get("expirationDate"))
    if isinstance(expires, (int, float)) and expires > 0:
        normalized["expires"] = int(expires)

    same_site = cookie.get("sameSite")
    same_site_map = {
        "strict": "Strict",
        "lax": "Lax",
        "none": "None",
        "no_restriction": "None",
    }
    if isinstance(same_site, str) and same_site.lower() in same_site_map:
        normalized["sameSite"] = same_site_map[same_site.lower()]

    return normalized


def _is_x_cookie_domain(domain: str) -> bool:
    normalized = domain.lstrip(".").lower()
    return normalized in {"x.com", "twitter.com"} or normalized.endswith(".x.com") or normalized.endswith(".twitter.com")
