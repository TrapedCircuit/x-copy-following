---
name: x-following-exporter
description: Use when exporting X/Twitter following lists from a saved Following GraphQL curl or local credential file, producing read-only JSON with handles, profile URLs, bios, and locked-account status. Not for automated following.
---

# X Following Exporter

Use this skill to help a user export an X/Twitter account's following list for local review. The supported output is JSON only. Do not automate following, unfollowing, liking, posting, or bulk account actions.

## Safety Rules

- Never ask the user to paste cookies, auth tokens, or full curl commands into chat.
- Save credentials only through local commands such as `save-curl` or `save-cookies`; these files must remain local and ignored.
- Do not print cookie/curl contents. It is OK to print file paths, counts, source handles, and a small sample of non-secret handles.
- If a cookie/curl was exposed in chat, tell the user to rotate it by logging out or refreshing the session.

## Preferred Workflow

Use the direct GraphQL API workflow first:

```bash
python scripts/x_following_export.py save-curl --from-clipboard --out x_following.curl
python scripts/x_following_export.py collect-api --curl x_following.curl --limit 5000 --out following.json
```

The user should copy the `Following` request as curl from browser DevTools before running `save-curl`. The command stores it locally with `0600` permissions.

If clipboard access is unavailable:

```bash
python scripts/x_following_export.py save-curl --out x_following.curl
```

This uses hidden terminal input.

## Output

Each exported user includes:

- `handle`
- `display_name`
- `profile_url`
- `bio`
- `is_protected`: `true` for locked, `false` for unlocked, `null` if the API omitted the field

The collector paginates with the `Bottom` cursor, prints per-page progress, and stops after three pages with no new users.

## Fallbacks

If the API returns `401`, ask the user to copy a fresh `Following` curl from the currently logged-in account and rerun `save-curl`.

The older browser/cookie flow still exists as a fallback:

```bash
python scripts/x_following_export.py collect --me --cookies x_cookies.txt --limit 500 --out following.json
```

Prefer the API flow unless the user specifically asks for the browser path.
