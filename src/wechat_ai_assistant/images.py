"""高清实拍配图搜索与下载模块：支持 Unsplash 与 Pexels 多图源及自动兜底。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, List, Optional, Sequence, Set

from .config import AppConfig
from .llm import ImageSuggestion


UNSPLASH_SEARCH_URL = "https://api.unsplash.com/search/photos"
PEXELS_SEARCH_URL = "https://api.pexels.com/v1/search"
IMAGE_PROVIDERS = ("auto", "unsplash", "pexels")


@dataclass(frozen=True)
class DownloadedImage:
    """已下载配图的元信息（含摄影师署名与图源标识）。"""

    query_en: str
    caption_zh: str
    placement: str
    local_path: Path
    source_url: str
    photographer: str
    photographer_url: str
    provider: str = "unsplash"


def sanitize_filename(name: str, fallback: str = "image") -> str:
    """将关键词清洗为安全的跨平台文件名。"""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
    return slug[:60] if slug else fallback


def _create_requests_session(session: Optional[Any]) -> Any:
    if session is not None:
        return session
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("缺少依赖 requests，请先运行：pip install -r requirements.txt") from exc
    return requests.Session()


class UnsplashClient:
    """Unsplash API 客户端。"""

    provider_name = "unsplash"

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
        self._session = session

    def _get_session(self) -> Any:
        if self._session is None:
            self._session = _create_requests_session(None)
        return self._session

    def download_one(
        self,
        item: ImageSuggestion,
        save_dir: Path,
        index: int,
        orientation: str = "landscape",
        exclude_ids: Optional[Set[str]] = None,
    ) -> Optional[DownloadedImage]:
        """搜索并下载单张不重复的 Unsplash 图片；失败时返回 None。"""
        used = exclude_ids if exclude_ids is not None else set()
        try:
            photo = self._search_photo(item.query_en, orientation=orientation, exclude_ids=used)
        except Exception:
            return None
        if photo is None:
            return None

        photo_id = photo.get("id")
        if photo_id:
            used.add(f"unsplash:{photo_id}")
            used.add(str(photo_id))

        img_url = photo.get("urls", {}).get("regular") or photo.get("urls", {}).get("full")
        if not img_url:
            return None

        try:
            img_resp = self._get_session().get(img_url, timeout=self.timeout)
            img_resp.raise_for_status()
        except Exception:
            return None

        save_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{index:02d}_{sanitize_filename(item.query_en)}.jpg"
        local_path = save_dir / filename
        local_path.write_bytes(img_resp.content)

        user_info = photo.get("user") or {}
        photographer = str(user_info.get("name") or "Unknown")
        photographer_url = str((user_info.get("links") or {}).get("html") or "")
        source_url = str((photo.get("links") or {}).get("html") or img_url)

        return DownloadedImage(
            query_en=item.query_en,
            caption_zh=item.caption_zh,
            placement=item.placement,
            local_path=local_path,
            source_url=source_url,
            photographer=photographer,
            photographer_url=photographer_url,
            provider=self.provider_name,
        )

    def download_for_suggestions(
        self,
        suggestions: List[ImageSuggestion],
        save_dir: Path,
        orientation: str = "landscape",
    ) -> List[DownloadedImage]:
        """根据配图建议批量下载高清图片，并记录摄影师署名信息。"""
        save_dir.mkdir(parents=True, exist_ok=True)
        results: List[DownloadedImage] = []
        used_photo_ids: Set[str] = set()

        for idx, item in enumerate(suggestions, start=1):
            downloaded = self.download_one(
                item=item,
                save_dir=save_dir,
                index=idx,
                orientation=orientation,
                exclude_ids=used_photo_ids,
            )
            if downloaded is not None:
                results.append(downloaded)
        return results

    def _search_photo(
        self,
        query: str,
        orientation: str,
        exclude_ids: Set[str],
    ) -> Optional[dict]:
        """搜索单张未重复的高清照片。"""
        headers = {"Authorization": f"Client-ID {self.access_key}"}
        params = {
            "query": query,
            "per_page": 5,
            "orientation": orientation,
        }
        resp = self._get_session().get(
            UNSPLASH_SEARCH_URL,
            headers=headers,
            params=params,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        for candidate in data.get("results", []):
            cid = str(candidate.get("id") or "")
            if cid and cid not in exclude_ids and f"unsplash:{cid}" not in exclude_ids:
                return candidate
        return None


class PexelsClient:
    """Pexels API 客户端（可独立使用或作为 Unsplash 兜底图源）。"""

    provider_name = "pexels"

    def __init__(
        self,
        api_key: str,
        timeout: int = 30,
        session: Optional[Any] = None,
    ) -> None:
        if not api_key:
            raise ValueError(
                "未检测到有效的 PEXELS_API_KEY，请在 .env 中配置或使用 --no-images 跳过配图。"
            )
        self.api_key = api_key
        self.timeout = timeout
        self._session = session

    def _get_session(self) -> Any:
        if self._session is None:
            self._session = _create_requests_session(None)
        return self._session

    def download_one(
        self,
        item: ImageSuggestion,
        save_dir: Path,
        index: int,
        orientation: str = "landscape",
        exclude_ids: Optional[Set[str]] = None,
    ) -> Optional[DownloadedImage]:
        """搜索并下载单张不重复的 Pexels 图片；失败时返回 None。"""
        used = exclude_ids if exclude_ids is not None else set()
        try:
            photo = self._search_photo(item.query_en, orientation=orientation, exclude_ids=used)
        except Exception:
            return None
        if photo is None:
            return None

        photo_id = photo.get("id")
        if photo_id is not None:
            used.add(f"pexels:{photo_id}")

        src = photo.get("src") or {}
        img_url = src.get("large2x") or src.get("large") or src.get("original")
        if not img_url:
            return None

        try:
            img_resp = self._get_session().get(img_url, timeout=self.timeout)
            img_resp.raise_for_status()
        except Exception:
            return None

        save_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{index:02d}_{sanitize_filename(item.query_en)}.jpg"
        local_path = save_dir / filename
        local_path.write_bytes(img_resp.content)

        photographer = str(photo.get("photographer") or "Unknown")
        photographer_url = str(photo.get("photographer_url") or "")
        source_url = str(photo.get("url") or img_url)

        return DownloadedImage(
            query_en=item.query_en,
            caption_zh=item.caption_zh,
            placement=item.placement,
            local_path=local_path,
            source_url=source_url,
            photographer=photographer,
            photographer_url=photographer_url,
            provider=self.provider_name,
        )

    def download_for_suggestions(
        self,
        suggestions: List[ImageSuggestion],
        save_dir: Path,
        orientation: str = "landscape",
    ) -> List[DownloadedImage]:
        """根据配图建议批量下载 Pexels 高清图片。"""
        save_dir.mkdir(parents=True, exist_ok=True)
        results: List[DownloadedImage] = []
        used_photo_ids: Set[str] = set()

        for idx, item in enumerate(suggestions, start=1):
            downloaded = self.download_one(
                item=item,
                save_dir=save_dir,
                index=idx,
                orientation=orientation,
                exclude_ids=used_photo_ids,
            )
            if downloaded is not None:
                results.append(downloaded)
        return results

    def _search_photo(
        self,
        query: str,
        orientation: str,
        exclude_ids: Set[str],
    ) -> Optional[dict]:
        """搜索单张未重复的 Pexels 照片。"""
        pexels_orientation = "square" if orientation == "squarish" else orientation
        headers = {"Authorization": self.api_key}
        params = {
            "query": query,
            "per_page": 5,
            "orientation": pexels_orientation,
        }
        resp = self._get_session().get(
            PEXELS_SEARCH_URL,
            headers=headers,
            params=params,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        for candidate in data.get("photos", []):
            cid = candidate.get("id")
            if cid is not None and f"pexels:{cid}" not in exclude_ids:
                return candidate
        return None


class MultiProviderImageClient:
    """多图源自动兜底客户端：按优先级依次尝试，主图源无图或失败时自动切换备用图源。"""

    def __init__(self, clients: Sequence[Any]) -> None:
        self.clients = list(clients)

    def download_for_suggestions(
        self,
        suggestions: List[ImageSuggestion],
        save_dir: Path,
        orientation: str = "landscape",
    ) -> List[DownloadedImage]:
        save_dir.mkdir(parents=True, exist_ok=True)
        results: List[DownloadedImage] = []
        used_photo_ids: Set[str] = set()

        for idx, item in enumerate(suggestions, start=1):
            for client in self.clients:
                downloaded = client.download_one(
                    item=item,
                    save_dir=save_dir,
                    index=idx,
                    orientation=orientation,
                    exclude_ids=used_photo_ids,
                )
                if downloaded is not None:
                    results.append(downloaded)
                    break
        return results


def create_image_client(
    config: AppConfig,
    provider: str = "auto",
) -> Optional[Any]:
    """根据配置与指定图源构造配图客户端；未配置对应密钥时返回 None。"""
    normalized = (provider or "auto").lower()
    if normalized == "unsplash":
        if not config.unsplash_access_key:
            return None
        return UnsplashClient(access_key=config.unsplash_access_key, timeout=config.request_timeout)

    if normalized == "pexels":
        if not config.pexels_api_key:
            return None
        return PexelsClient(api_key=config.pexels_api_key, timeout=config.request_timeout)

    # auto 模式：按 Unsplash -> Pexels 顺序组建兜底链
    clients: List[Any] = []
    if config.unsplash_access_key:
        clients.append(
            UnsplashClient(access_key=config.unsplash_access_key, timeout=config.request_timeout)
        )
    if config.pexels_api_key:
        clients.append(
            PexelsClient(api_key=config.pexels_api_key, timeout=config.request_timeout)
        )
    if not clients:
        return None
    if len(clients) == 1:
        return clients[0]
    return MultiProviderImageClient(clients)
