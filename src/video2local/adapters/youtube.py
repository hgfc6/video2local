import re
from html import unescape
from urllib.parse import parse_qs, urlparse

from video2local.adapters.base import SourceDescriptor
from video2local.adapters.bilibili import BilibiliAdapter
from video2local.domain import SourceType, VideoVariant


class YouTubeAdapter(BilibiliAdapter):
    platform_name = "youtube"

    def detect_source(self, page_url: str) -> SourceDescriptor | None:
        parsed = urlparse(page_url)
        if (parsed.hostname or "").lower() not in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            return None
        if parsed.path == "/playlist" and parse_qs(parsed.query).get("list"):
            return SourceDescriptor("youtube", SourceType.FAVORITES, page_url)
        if re.fullmatch(r"/(?:@[^/]+|channel/[^/]+|c/[^/]+|user/[^/]+)/videos/?", parsed.path):
            return SourceDescriptor("youtube", SourceType.AUTHOR_VIDEOS, page_url)
        return None

    def collect_candidate_urls(self, html: str) -> list[str]:
        html = unescape(html.replace("\\/", "/"))
        urls = []
        for tag in re.findall(r"<a\b[^>]*>", html, re.IGNORECASE):
            if not re.search(r'\bid=["\']video-title(?:-link)?["\']', tag, re.IGNORECASE):
                continue
            match = re.search(r'\bhref=["\']([^"\']+)', tag, re.IGNORECASE)
            if not match:
                continue
            parsed = urlparse(match.group(1))
            video_id = parse_qs(parsed.query).get("v", [None])[0]
            if parsed.path.startswith("/shorts/"):
                video_id = parsed.path.split("/")[2]
            if video_id and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
                url = f"https://www.youtube.com/watch?v={video_id}"
                if url not in urls:
                    urls.append(url)
        return urls

    def extract_share_url(self, raw_text: str) -> str:
        for url in re.findall(r"https?://[^\s]+", raw_text):
            url = url.rstrip("，。！？!?,;:)'\"")
            host = (urlparse(url).hostname or "").lower()
            if host in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}:
                return url
        raise RuntimeError("未在分享文案中找到 YouTube 链接")

    def parse_variants(self, payload: dict) -> list[VideoVariant]:
        variants = super().parse_variants(payload)
        if variants or any(self._has_audio(item) for item in payload.get("formats", []) if isinstance(item, dict)):
            return variants
        # Some uploads contain no audio stream at all.
        candidates = []
        for item in payload.get("formats", []):
            if not isinstance(item, dict) or not self._has_video(item) or not item.get("format_id"):
                continue
            selector = str(item["format_id"])
            candidates.append(VideoVariant(
                variant_id=f"youtube:{selector}", quality_label=self._quality_label(item),
                codec_label=self._codec_label(str(item.get("vcodec") or "")),
                bit_rate=self._bit_rate(item), file_size=self._file_size(item),
                width=self._int_or_none(item.get("width")), height=self._int_or_none(item.get("height")),
                download_url=str(payload.get("webpage_url") or ""), format_selector=selector,
            ))
        candidates.sort(key=self._variant_priority, reverse=True)
        if candidates:
            from dataclasses import replace
            candidates[0] = replace(candidates[0], is_recommended=True)
        return candidates
