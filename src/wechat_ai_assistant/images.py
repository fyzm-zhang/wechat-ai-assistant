"""Unsplash 高清实拍配图搜索与下载模块。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, List, Optional

from .llm import ImageSuggestion


UNSPLASH_SEARCH_URL = "https://api.unsplash.com/search/photos"


@dataclass(frozen=True)
class DownloadedImage:
    """已下载配图的元信息（含 Unsplash 摄影师署名）。"""

    query_en: str
    caption_zh: str
    placement: str
    local_path: Path
    source_url: str
    photographer: str
    photographer_url: str


def sanitize_filename(name: str, fallback: str = "image") -> str:
    """将关键词清洗为安全的跨平台文件名。"""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
    return slug[:60] if slug else fallback


class UnsplashClient:
    """Unsplash API 客户端。"""

    def __init__(
        self,
        access_key: str,
        timeout: int = 30,
        session: Optional[Any] = None,
    ) -> None:
        if not access_key:
            raise ValueError(
                "未检测到有效的 UNSPLASH_ACCESS_KEY，请在 .env 中配置或使用 --no-images 跳过配图。"
            )
        self.access_key = access_key
        self.timeout = timeout
        if session is not None:
            self.session = session
        else:
            try:
                import requests
            except ImportError as exc:
                raise RuntimeError("缺少依赖 requests，请先运行：pip install -r requirements.txt") from exc
            self.session = requests.Session()

    def download_for_suggestions(
        self,
        suggestions: List[ImageSuggestion],
        save_dir: Path,
        orientation: str = "landscape",
    ) -> List[DownloadedImage]:
        """根据配图建议批量下载高清图片，并记录摄影师署名信息。"""
        save_dir.mkdir(parents=True, exist_ok=True)
        results: List[DownloadedImage] = []
        used_photo_ids = set()

        for idx, item in enumerate(suggestions, start=1):
            try:
                photo = self._search_photo(
                    item.query_en,
                    orientation=orientation,
                    exclude_ids=used_photo_ids,
                )
            except Exception:
                continue
            if photo is None:
                continue

            photo_id = photo.get("id")
            if photo_id:
                used_photo_ids.add(photo_id)

            img_url = photo.get("urls", {}).get("regular") or photo.get("urls", {}).get("full")
            if not img_url:
                continue

            try:
                img_resp = self.session.get(img_url, timeout=self.timeout)
                img_resp.raise_for_status()
            except Exception:
                continue

            filename = f"{idx:02d}_{sanitize_filename(item.query_en)}.jpg"
            local_path = save_dir / filename
            local_path.write_bytes(img_resp.content)

            user_info = photo.get("user") or {}
            photographer = str(user_info.get("name") or "Unknown")
            photographer_url = str((user_info.get("links") or {}).get("html") or "")
            source_url = str((photo.get("links") or {}).get("html") or img_url)

            results.append(
                DownloadedImage(
                    query_en=item.query_en,
                    caption_zh=item.caption_zh,
                    placement=item.placement,
                    local_path=local_path,
                    source_url=source_url,
                    photographer=photographer,
                    photographer_url=photographer_url,
                )
            )

        return results

    def _search_photo(
        self,
        query: str,
        orientation: str,
        exclude_ids: set,
    ) -> Optional[dict]:
        """搜索单张未重复的高清照片。"""
        headers = {"Authorization": f"Client-ID {self.access_key}"}
        params = {
            "query": query,
            "per_page": 5,
            "orientation": orientation,
        }
        resp = self.session.get(
            UNSPLASH_SEARCH_URL,
            headers=headers,
            params=params,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        for candidate in data.get("results", []):
            if candidate.get("id") not in exclude_ids:
                return candidate
        return None
