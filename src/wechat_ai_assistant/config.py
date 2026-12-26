"""配置加载与校验模块。"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv as _dotenv_load
except ImportError:
    _dotenv_load = None


def _load_env_file(env_file: Optional[Path] = None) -> None:
    """加载 .env 文件；未安装 python-dotenv 时使用轻量内置解析器兜底。"""
    if _dotenv_load is not None:
        if env_file is not None:
            _dotenv_load(dotenv_path=env_file, override=False)
        else:
            _dotenv_load(override=False)
        return

    target = env_file if env_file is not None else Path(".env")
    if not target.exists():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class AppConfig:
    """应用运行配置。"""

    openai_api_key: Optional[str]
    openai_base_url: Optional[str]
    openai_model: str = "gpt-4o-mini"
    unsplash_access_key: Optional[str] = None
    pexels_api_key: Optional[str] = None
    output_dir: Path = Path("./output")
    request_timeout: int = 60

    @classmethod
    def from_env(
        cls,
        env_file: Optional[Path] = None,
        output_dir_override: Optional[Path] = None,
        model_override: Optional[str] = None,
    ) -> "AppConfig":
        """从 .env 文件及系统环境变量加载配置。"""
        _load_env_file(env_file)

        api_key = _clean_env(os.getenv("OPENAI_API_KEY"))
        base_url = _clean_env(os.getenv("OPENAI_BASE_URL"))
        model = model_override or _clean_env(os.getenv("OPENAI_MODEL")) or "gpt-4o-mini"
        unsplash_key = _clean_env(os.getenv("UNSPLASH_ACCESS_KEY"))
        pexels_key = _clean_env(os.getenv("PEXELS_API_KEY"))

        raw_output_dir = _clean_env(os.getenv("OUTPUT_DIR")) or "./output"
        output_dir = output_dir_override if output_dir_override is not None else Path(raw_output_dir)

        raw_timeout = _clean_env(os.getenv("REQUEST_TIMEOUT"))
        timeout = 60
        if raw_timeout:
            try:
                parsed = int(raw_timeout)
                if parsed > 0:
                    timeout = parsed
            except ValueError:
                pass

        return cls(
            openai_api_key=api_key,
            openai_base_url=base_url,
            openai_model=model,
            unsplash_access_key=unsplash_key,
            pexels_api_key=pexels_key,
            output_dir=output_dir,
            request_timeout=timeout,
        )


def _clean_env(value: Optional[str]) -> Optional[str]:
    """清理空白和示例占位符。"""
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    if stripped.startswith("your_") and stripped.endswith("_here"):
        return None
    return stripped
