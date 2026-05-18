from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class XUser:
    handle: str
    display_name: str | None
    profile_url: str
    bio: str | None = None
    is_protected: bool | None = None

    def to_json(self) -> dict[str, str | bool | None]:
        return asdict(self)
