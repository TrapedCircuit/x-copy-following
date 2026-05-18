from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote, urlparse

from .cookies import load_cookies
from .models import XUser

X_BASE_URL = "https://x.com"
DEFAULT_PROFILE_DIR = Path(".local/browser-profile")
SUPPORTED_BROWSERS = {
    "chromium": None,
    "chrome": "chrome",
    "msedge": "msedge",
}

RESERVED_PATHS = {
    "about",
    "compose",
    "download",
    "explore",
    "hashtag",
    "home",
    "i",
    "intent",
    "jobs",
    "login",
    "logout",
    "messages",
    "notifications",
    "privacy",
    "search",
    "settings",
    "share",
    "tos",
}

HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")
MENTION_RE = re.compile(r"@([A-Za-z0-9_]{1,15})")


def normalize_handle(value: str) -> str:
    handle = value.strip().lstrip("@")
    if not HANDLE_RE.fullmatch(handle):
        raise ValueError("source must be an X handle with 1-15 letters, numbers, or underscores")
    return handle


def normalize_browser(value: str) -> str:
    browser = value.strip().lower()
    if browser not in SUPPORTED_BROWSERS:
        supported = ", ".join(sorted(SUPPORTED_BROWSERS))
        raise ValueError(f"browser must be one of: {supported}")
    return browser


def extract_handle_from_profile_url(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.netloc and parsed.netloc.lower() not in {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}:
        return None

    path = parsed.path or url
    parts = [part for part in path.split("/") if part]
    if not parts:
        return None

    handle = parts[0]
    if handle.lower() in RESERVED_PATHS:
        return None
    if not HANDLE_RE.fullmatch(handle):
        return None
    return handle


def profile_url_for(handle: str) -> str:
    return f"{X_BASE_URL}/{handle}"


def user_from_anchor(anchor: dict[str, str | None]) -> XUser | None:
    href = anchor.get("href")
    handle = extract_handle_from_profile_url(href or "")
    if not handle:
        return None

    text = (anchor.get("text") or "").strip()
    display_name = parse_display_name(text, handle)
    return XUser(
        handle=handle,
        display_name=display_name,
        profile_url=profile_url_for(handle),
        bio=None,
    )


def parse_display_name(text: str, handle: str) -> str | None:
    if not text:
        return None

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    handle_markers = {f"@{handle}".lower(), handle.lower()}
    for line in lines:
        normalized = line.strip().lower()
        if normalized in handle_markers:
            continue
        if normalized.startswith("@"):
            continue
        return line
    return None


def extract_mentioned_handle(text: str) -> str | None:
    match = MENTION_RE.search(text)
    if not match:
        return None
    return match.group(1)


def extract_user_id_from_twid(value: str) -> str | None:
    decoded = unquote(value.strip())
    if decoded.startswith("u="):
        user_id = decoded.removeprefix("u=")
    else:
        user_id = decoded
    if user_id.isdigit():
        return user_id
    return None


def collect_following(
    source: str,
    limit: int,
    profile_dir: Path = DEFAULT_PROFILE_DIR,
    headless: bool = False,
    browser: str = "chromium",
    cookies_path: Path | None = None,
    timeout_ms: int = 30_000,
) -> list[XUser]:
    if limit < 1:
        raise ValueError("limit must be at least 1")

    source_handle = normalize_handle(source)
    _, users = _collect_following_for_handle(
        source_handle=source_handle,
        limit=limit,
        profile_dir=profile_dir,
        headless=headless,
        browser=browser,
        cookies_path=cookies_path,
        timeout_ms=timeout_ms,
    )
    return users


def collect_authenticated_following(
    limit: int,
    profile_dir: Path = DEFAULT_PROFILE_DIR,
    headless: bool = False,
    browser: str = "chromium",
    cookies_path: Path | None = None,
    timeout_ms: int = 30_000,
) -> tuple[str, list[XUser]]:
    if limit < 1:
        raise ValueError("limit must be at least 1")

    return _collect_following_for_handle(
        source_handle=None,
        limit=limit,
        profile_dir=profile_dir,
        headless=headless,
        browser=browser,
        cookies_path=cookies_path,
        timeout_ms=timeout_ms,
    )


def _collect_following_for_handle(
    source_handle: str | None,
    limit: int,
    profile_dir: Path,
    headless: bool,
    browser: str,
    cookies_path: Path | None,
    timeout_ms: int,
) -> tuple[str, list[XUser]]:

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Run `pip install -e .` and `python -m playwright install chromium`."
        ) from exc

    seen: dict[str, XUser] = {}
    browser = normalize_browser(browser)
    profile_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        launch_options = {
            "user_data_dir": str(profile_dir),
            "headless": headless,
            "viewport": {"width": 1280, "height": 900},
        }
        channel = SUPPORTED_BROWSERS[browser]
        if channel:
            launch_options["channel"] = channel

        try:
            context = playwright.chromium.launch_persistent_context(**launch_options)
        except Exception as exc:
            if browser != "chromium":
                raise RuntimeError(
                    f"Could not launch {browser}. Make sure it is installed, or rerun with --browser chromium."
                ) from exc
            raise
        if cookies_path:
            cookies = load_cookies(cookies_path)
            context.add_cookies(cookies)
            print(f"loaded {len(cookies)} cookies from {cookies_path}")

        page = context.pages[0] if context.pages else context.new_page()
        try:
            target_url = f"{X_BASE_URL}/{source_handle}/following" if source_handle else f"{X_BASE_URL}/home"
            page.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)
            if not _has_x_auth_cookie(context) or _looks_like_login_wall(page):
                _wait_for_manual_login(page, context, target_url, headless, timeout_ms)

            if source_handle is None:
                source_handle = _detect_logged_in_handle(page) or _detect_handle_from_twid_redirect(page, context, timeout_ms)
                if source_handle is None:
                    raise RuntimeError("Could not detect your logged-in X handle. Rerun with --source YOUR_HANDLE.")
                print(f"detected logged-in account: @{source_handle}")
                target_url = f"{X_BASE_URL}/{source_handle}/following"
                page.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)

            _wait_for_following_surface(page, timeout_ms)

            stagnant_rounds = 0
            last_count = 0
            while len(seen) < limit and stagnant_rounds < 8:
                for user in _extract_visible_users(page):
                    key = user.handle.lower()
                    if key not in seen and key != source_handle.lower():
                        seen[key] = user
                        print(f"collected {len(seen)}/{limit}: @{user.handle}")
                        if len(seen) >= limit:
                            break

                if len(seen) == last_count:
                    stagnant_rounds += 1
                else:
                    stagnant_rounds = 0
                    last_count = len(seen)

                if len(seen) >= limit:
                    break
                page.mouse.wheel(0, 1600)
                page.wait_for_timeout(900)

            if not seen:
                print("No following accounts were collected. X may have changed markup, blocked the page, or shown a private/login wall.")
            elif stagnant_rounds >= 8:
                print("Stopped after several scrolls without new accounts.")
            return source_handle, list(seen.values())
        finally:
            context.close()


def _wait_for_following_surface(page, timeout_ms: int) -> None:
    try:
        page.wait_for_selector('a[href^="/"][role="link"], a[href^="https://x.com/"]', timeout=timeout_ms)
    except Exception:
        print("Could not confirm the following list loaded before timeout; trying visible links anyway.")


def _has_x_auth_cookie(context) -> bool:
    try:
        cookies = context.cookies([X_BASE_URL, "https://twitter.com"])
    except Exception:
        return False
    return any(cookie.get("name") == "auth_token" for cookie in cookies)


def _twid_user_id(context) -> str | None:
    try:
        cookies = context.cookies([X_BASE_URL, "https://twitter.com"])
    except Exception:
        return None

    for cookie in cookies:
        if cookie.get("name") == "twid":
            return extract_user_id_from_twid(str(cookie.get("value", "")))
    return None


def _wait_for_manual_login(page, context, target_url: str, headless: bool, timeout_ms: int) -> None:
    if headless:
        raise RuntimeError("X requires login; rerun without --headless and complete login in the browser.")

    print("X login is required for full following lists.")
    print("A browser window is open. Log in there, wait until X finishes loading, then press Enter here.")
    try:
        page.goto(f"{X_BASE_URL}/i/flow/login", wait_until="domcontentloaded", timeout=timeout_ms)
    except Exception:
        pass
    input("Press Enter after login is complete...")
    page.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)

    if not _has_x_auth_cookie(context) and _looks_like_login_wall(page):
        raise RuntimeError("X still appears logged out. Complete login in the browser and rerun the command.")


def _detect_logged_in_handle(page) -> str | None:
    handle = extract_handle_from_profile_url(page.url)
    if handle:
        return handle

    for selector in (
        '[data-testid="SideNav_AccountSwitcher_Button"]',
        '[data-testid="SideNav_NewTweet_Button"]',
    ):
        try:
            texts = page.locator(selector).all_inner_texts(timeout=2_000)
        except Exception:
            texts = []
        for text in texts:
            handle = extract_mentioned_handle(text)
            if handle:
                return handle

    try:
        hrefs = page.locator('a[data-testid="AppTabBar_Profile_Link"], a[aria-label="Profile"]').evaluate_all(
            """
            anchors => anchors.map(anchor => anchor.getAttribute("href") || "")
            """
        )
    except Exception:
        hrefs = []

    for href in hrefs:
        handle = extract_handle_from_profile_url(href)
        if handle:
            return handle
    return None


def _detect_handle_from_twid_redirect(page, context, timeout_ms: int) -> str | None:
    user_id = _twid_user_id(context)
    if not user_id:
        return None

    try:
        page.goto(f"{X_BASE_URL}/i/user/{user_id}", wait_until="domcontentloaded", timeout=timeout_ms)
        page.wait_for_timeout(2_000)
    except Exception:
        return None

    return _detect_logged_in_handle(page)


def _looks_like_login_wall(page) -> bool:
    url = page.url.lower()
    if "/login" in url or "/i/flow/login" in url:
        return True
    try:
        body_text = page.locator("body").inner_text(timeout=2_000).lower()
    except Exception:
        return False
    markers = ("sign in to x", "log in to x", "create your account", "注册", "登录")
    return any(marker in body_text for marker in markers)


def _extract_visible_users(page) -> list[XUser]:
    anchors = page.locator('a[href^="/"], a[href^="https://x.com/"], a[href^="https://twitter.com/"]').evaluate_all(
        """
        anchors => anchors.map(anchor => ({
          href: anchor.getAttribute("href"),
          text: anchor.innerText || anchor.textContent || ""
        }))
        """
    )

    users: dict[str, XUser] = {}
    for anchor in anchors:
        user = user_from_anchor(anchor)
        if user:
            users.setdefault(user.handle.lower(), user)
    return list(users.values())
