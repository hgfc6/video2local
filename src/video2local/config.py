from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile

DEFAULT_PLATFORM_NAME = "douyin"
DEFAULT_SOURCE_TYPES = ("favorites", "author_videos")
DEFAULT_KUKUTOOL_BASE_URL = "https://dy.kukutool.com"


def load_output_directory(data_dir: Path) -> Path | None:
    try:
        payload = json.loads((data_dir / "output-directory.json").read_text(encoding="utf-8"))
        value = payload.get("output_directory") if isinstance(payload, dict) else None
        if not isinstance(value, str) or not value:
            return None
        path = Path(value)
        return path if path.is_absolute() and path.is_dir() else None
    except (OSError, ValueError, UnicodeError):
        return None


def save_output_directory(data_dir: Path, output_directory: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=data_dir, suffix=".tmp", delete=False) as file:
            temporary_path = Path(file.name)
            json.dump({"output_directory": str(output_directory)}, file, ensure_ascii=False)
        os.replace(temporary_path, data_dir / "output-directory.json")
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


@dataclass(frozen=True)
class AppPaths:
    root: Path
    data_dir: Path
    chrome_profile_dir: Path
    downloads_dir: Path

    @classmethod
    def from_root(cls, root: Path) -> "AppPaths":
        data_dir = root / ".video2local"
        return cls(
            root=root,
            data_dir=data_dir,
            chrome_profile_dir=data_dir / "chrome-profile",
            downloads_dir=root / "downloads",
        )


@dataclass(frozen=True)
class ShareResolverSettings:
    enable_kukutool_fallback: bool = False
    kukutool_base_url: str = DEFAULT_KUKUTOOL_BASE_URL
    enabled_sources: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        normalized = tuple(dict.fromkeys(item for item in self.enabled_sources if item))
        if not normalized:
            normalized = ("native",)
        if self.enable_kukutool_fallback and not self.enabled_sources:
            normalized = ("native", "kukutool")
        object.__setattr__(self, "enabled_sources", normalized)


@dataclass(frozen=True)
class AppSettings:
    platform_name: str
    supported_source_types: tuple[str, ...]
    paths: AppPaths
    share_resolvers: ShareResolverSettings

    @classmethod
    def for_root(
        cls,
        root: Path,
        *,
        platform_name: str,
        supported_source_types: tuple[str, ...],
        share_resolvers: ShareResolverSettings | None = None,
    ) -> "AppSettings":
        return cls(
            platform_name=platform_name,
            supported_source_types=supported_source_types,
            paths=AppPaths.from_root(root),
            share_resolvers=share_resolvers or ShareResolverSettings(),
        )

    @classmethod
    def default_for_root(cls, root: Path) -> "AppSettings":
        return cls.for_root(
            root,
            platform_name=DEFAULT_PLATFORM_NAME,
            supported_source_types=DEFAULT_SOURCE_TYPES,
        )
