"""Third-party platform dataset discovery.

Fetches the public ``arkadiyt/bounty-targets-data`` snapshots, which list real
programs on HackerOne, Bugcrowd, Intigriti, and YesWeHack with rewards, scope,
and status. This is a reliable, structured discovery source that needs no API
key and does not depend on scraping search engines.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

import httpx

from ..database.models import (
    Evidence,
    HOSTING_THIRD_PARTY,
    REWARD_PAID,
    REWARD_SWAG,
    REWARD_UNKNOWN,
    REWARD_VDP,
    STATUS_ACTIVE,
    STATUS_CLOSED,
    STATUS_PAUSED,
    STATUS_UNKNOWN,
)

logger = logging.getLogger("fahad0xfinder.dataset")

DATASETS: list[tuple[str, str]] = [
    ("HackerOne", "https://raw.githubusercontent.com/arkadiyt/bounty-targets-data/main/data/hackerone_data.json"),
    ("Bugcrowd", "https://raw.githubusercontent.com/arkadiyt/bounty-targets-data/main/data/bugcrowd_data.json"),
    ("Intigriti", "https://raw.githubusercontent.com/arkadiyt/bounty-targets-data/main/data/intigriti_data.json"),
    ("YesWeHack", "https://raw.githubusercontent.com/arkadiyt/bounty-targets-data/main/data/yeswehack_data.json"),
]

MAX_PER_PLATFORM = 200


@dataclass
class DatasetProgram:
    platform: str
    name: str
    url: str
    website: str = ""
    min_reward: int | None = None
    max_reward: int | None = None
    reward_type: str = REWARD_UNKNOWN
    status: str = STATUS_UNKNOWN
    scope_summary: str = ""
    evidence: list[Evidence] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "platform": self.platform,
            "name": self.name,
            "url": self.url,
            "website": self.website,
            "min_reward": self.min_reward,
            "max_reward": self.max_reward,
            "reward_type": self.reward_type,
            "status": self.status,
            "scope_summary": self.scope_summary,
        }


def _num(value) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _scope_from_targets(targets) -> str:
    types: set[str] = set()
    count = 0
    if isinstance(targets, dict):
        for key in ("in_scope", "out_of_scope"):
            lst = targets.get(key, [])
            if isinstance(lst, list):
                count += len(lst)
                for t in lst:
                    if isinstance(t, dict) and t.get("type"):
                        types.add(str(t["type"]))
    elif isinstance(targets, list):
        count = len(targets)
        for t in targets:
            if isinstance(t, dict) and t.get("type"):
                types.add(str(t["type"]))
    parts: list[str] = []
    if count:
        parts.append(f"{count} targets")
    if types:
        parts.append(", ".join(sorted(types)[:6]))
    return "; ".join(parts)


def _evidence(source: str, **fields) -> list[Evidence]:
    return [
        Evidence(field=k, value=v, source=source, evidence_text=str(v))
        for k, v in fields.items()
        if v not in (None, "", 0)
    ]


def _normalize_hackerone(item: dict, source: str) -> DatasetProgram | None:
    url = item.get("url") or ""
    if not url.startswith("http"):
        return None
    offers = bool(item.get("offers_bounties"))
    swag = bool(item.get("offers_swag"))
    if offers:
        reward_type, min_r, max_r = REWARD_PAID, None, None
    elif swag:
        reward_type, min_r, max_r = REWARD_SWAG, None, None
    else:
        reward_type, min_r, max_r = REWARD_VDP, None, None
    state = (item.get("submission_state") or "").lower()
    status = {
        "open": STATUS_ACTIVE,
        "paused": STATUS_PAUSED,
        "disabled": STATUS_CLOSED,
        "closed": STATUS_CLOSED,
    }.get(state, STATUS_UNKNOWN)
    return DatasetProgram(
        platform="HackerOne",
        name=item.get("name") or "",
        url=url,
        website=item.get("website") or "",
        min_reward=min_r,
        max_reward=max_r,
        reward_type=reward_type,
        status=status,
        scope_summary=_scope_from_targets(item.get("targets")),
        evidence=_evidence(source, name=item.get("name"), offers_bounties=offers, url=url, status=state),
    )


def _normalize_bugcrowd(item: dict, source: str) -> DatasetProgram | None:
    url = item.get("url") or ""
    if not url.startswith("http"):
        return None
    max_r = _num(item.get("max_payout"))
    reward_type = REWARD_PAID if max_r else REWARD_VDP
    return DatasetProgram(
        platform="Bugcrowd",
        name=item.get("name") or "",
        url=url,
        min_reward=None,
        max_reward=max_r,
        reward_type=reward_type,
        status=STATUS_ACTIVE,
        scope_summary=_scope_from_targets(item.get("targets")),
        evidence=_evidence(source, name=item.get("name"), max_payout=max_r, url=url),
    )


def _normalize_intigriti(item: dict, source: str) -> DatasetProgram | None:
    url = item.get("url") or ""
    if not url.startswith("http"):
        return None
    min_r = _num(item.get("min_bounty"))
    max_r = _num(item.get("max_bounty"))
    reward_type = REWARD_PAID if (max_r or 0) > 0 else REWARD_VDP
    status = STATUS_ACTIVE if (item.get("status") or "").lower() == "open" else STATUS_CLOSED
    return DatasetProgram(
        platform="Intigriti",
        name=item.get("name") or "",
        url=url,
        min_reward=min_r,
        max_reward=max_r,
        reward_type=reward_type,
        status=status,
        scope_summary=_scope_from_targets(item.get("targets")),
        evidence=_evidence(source, name=item.get("name"), min_bounty=min_r, max_bounty=max_r, url=url),
    )


def _normalize_yeswehack(item: dict, source: str) -> DatasetProgram | None:
    pid = item.get("id") or ""
    if not pid:
        return None
    url = f"https://yeswehack.com/programs/{pid}"
    min_r = _num(item.get("min_bounty"))
    max_r = _num(item.get("max_bounty"))
    reward_type = REWARD_PAID if (max_r or 0) > 0 else REWARD_VDP
    status = STATUS_CLOSED if item.get("disabled") else STATUS_ACTIVE
    return DatasetProgram(
        platform="YesWeHack",
        name=item.get("name") or "",
        url=url,
        min_reward=min_r,
        max_reward=max_r,
        reward_type=reward_type,
        status=status,
        scope_summary=_scope_from_targets(item.get("targets")),
        evidence=_evidence(source, name=item.get("name"), min_bounty=min_r, max_bounty=max_r, url=url),
    )


_NORMALIZERS = {
    "HackerOne": _normalize_hackerone,
    "Bugcrowd": _normalize_bugcrowd,
    "Intigriti": _normalize_intigriti,
    "YesWeHack": _normalize_yeswehack,
}


def fetch_bounty_targets(
    timeout: float = 20.0,
    progress: Callable[[str, dict], None] | None = None,
) -> list[DatasetProgram]:
    """Fetch and normalize all configured datasets, prioritizing paid programs."""
    out: list[DatasetProgram] = []
    with httpx.Client(
        headers={"User-Agent": "fahad0xfinder", "Accept": "application/json"},
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        for platform, url in DATASETS:
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    logger.warning("Dataset %s unavailable (HTTP %s)", platform, resp.status_code)
                    continue
                data = resp.json()
                if not isinstance(data, list):
                    continue
                normalizer = _NORMALIZERS[platform]
                programs: list[DatasetProgram] = []
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    dp = normalizer(item, url)
                    if dp and dp.url:
                        programs.append(dp)
                # Prefer paid programs, then cap per platform.
                programs.sort(key=lambda p: (p.reward_type != REWARD_PAID, -(p.max_reward or 0)))
                selected = programs[:MAX_PER_PLATFORM]
                out.extend(selected)
                if progress:
                    progress("dataset", {"platform": platform, "count": len(selected)})
            except Exception as exc:
                logger.warning("Dataset %s failed: %s", platform, exc)
    return out
