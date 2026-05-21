from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote


STICKER_DIR = Path(__file__).resolve().parents[3] / "表情包"
SUPPORTED_STICKER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


@dataclass(frozen=True)
class StickerAsset:
    name: str
    label: str
    url: str
    tags: tuple[str, ...]


@lru_cache(maxsize=1)
def list_sticker_assets() -> tuple[StickerAsset, ...]:
    if not STICKER_DIR.exists():
        return ()
    assets: list[StickerAsset] = []
    for path in sorted(STICKER_DIR.iterdir(), key=lambda item: item.name):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_STICKER_EXTENSIONS:
            continue
        label = _label_from_filename(path.stem)
        assets.append(
            StickerAsset(
                name=path.name,
                label=label,
                url=f"/stickers/{quote(path.name)}",
                tags=tuple(_tokens(label)),
            )
        )
    return tuple(assets)


def select_sticker(*, query: str = "", tone: str = "") -> StickerAsset | None:
    assets = list_sticker_assets()
    if not assets:
        return None
    needle_tokens = set(_tokens(f"{query} {tone}"))
    if not needle_tokens:
        return assets[_stable_index(tone or query or "default", len(assets))]

    scored: list[tuple[int, str, StickerAsset]] = []
    for asset in assets:
        haystack = set(asset.tags)
        label = asset.label.lower()
        score = len(needle_tokens & haystack) * 10
        score += sum(1 for token in needle_tokens if token and token in label)
        scored.append((score, asset.name, asset))

    best_score = max(item[0] for item in scored)
    if best_score <= 0:
        return assets[_stable_index(" ".join(sorted(needle_tokens)), len(assets))]
    candidates = [asset for score, _, asset in scored if score == best_score]
    return candidates[_stable_index(" ".join(sorted(needle_tokens)), len(candidates))]


def _label_from_filename(stem: str) -> str:
    cleaned = re.sub(r"^[^\d\s-]*\d{3,}[-_ ]*", "", stem)
    return cleaned.strip("-_ ") or stem


def _tokens(text: str) -> list[str]:
    compact = re.sub(r"[\s,，。！？!?;；:：/\\|]+", " ", text.lower())
    parts = [part for part in compact.split(" ") if part]
    chinese_chunks = re.findall(r"[\u4e00-\u9fff]{1,6}", compact)
    return parts + chinese_chunks


def _stable_index(seed: str, size: int) -> int:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % size
