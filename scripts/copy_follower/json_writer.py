from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from .models import XUser


def build_payload(source: str, users: Iterable[XUser]) -> dict[str, object]:
    deduped: dict[str, XUser] = {}
    for user in users:
        key = user.handle.lower()
        if key not in deduped:
            deduped[key] = user

    ordered_users = sorted(deduped.values(), key=lambda item: item.handle.lower())
    return {
        "source": source,
        "relation": "following",
        "collected_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "count": len(ordered_users),
        "users": [user.to_json() for user in ordered_users],
    }


def write_payload_atomic(path: Path, payload: dict[str, object]) -> None:
    if path.parent.exists() and not path.parent.is_dir():
        raise NotADirectoryError(
            f"output parent exists but is not a directory: {path.parent}. "
            "Choose another --out path, or rename/remove that file."
        )

    path.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            json.dump(payload, tmp_file, ensure_ascii=False, indent=2)
            tmp_file.write("\n")
        tmp_path.replace(path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def write_users_json(path: Path, source: str, users: Iterable[XUser]) -> dict[str, object]:
    payload = build_payload(source, users)
    write_payload_atomic(path, payload)
    return payload
