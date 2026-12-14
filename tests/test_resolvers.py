from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pytest

from video2local.browser import DouyinPublicSession, DouyinSignedSession, KukutoolSession
from video2local.config import AppSettings
from video2local.domain import SourceType, VideoVariant
from video2local.resolvers import CdnDouyinResolver, KukutoolResolver, NativeDouyinResolver, ResolverChain, SharePayloadResolution
from video2local.app_runtime import AppRuntime


@dataclass
class FakeResolver:
    provider_id: str
    result: SharePayloadResolution | None = None
    error: Exception | None = None
    called: int = 0

    def resolve(self, share_url: str) -> SharePayloadResolution:
        self.called += 1
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


def test_resolver_chain_uses_next_resolver_after_failure() -> None:
    first = FakeResolver(provider_id="native", error=RuntimeError("native failed"))
    second = FakeResolver(
        provider_id="third_party",
        result=SharePayloadResolution(
            provider_id="third_party",
            source_url="https://v.douyin.com/5MF6Y_tP8nk/",
            canonical_url="https://www.douyin.com/video/7651428709099242127",
            payload={"aweme_detail": {"aweme_id": "7651428709099242127"}},
        ),
    )
    chain = ResolverChain([first, second])

    result = chain.resolve("https://v.douyin.com/5MF6Y_tP8nk/")

    assert first.called == 1
    assert second.called == 1
    assert result.provider_id == "third_party"


def test_resolver_chain_reports_each_selected_provider_when_all_fail() -> None:
    chain = ResolverChain(
        [
            FakeResolver(provider_id="kukutool", error=RuntimeError("广告页跳转")),
            FakeResolver(provider_id="native", error=RuntimeError("详情接口不可用")),
        ]
    )

    try:
        chain.resolve("https://v.douyin.com/5MF6Y_tP8nk/")
    except RuntimeError as exc:
        assert str(exc) == "所有已选解析来源均失败: kukutool: 广告页跳转；native: 详情接口不可用"
    else:
        raise AssertionError("all resolver failures must be reported")


def test_native_douyin_resolver_prefers_signed_session_before_public_fallback(tmp_path: Path) -> None:
    settings = AppSettings.default_for_root(tmp_path)
    resolver = NativeDouyinResolver(
        settings=settings,
        signed_session=DouyinSignedSession(),
        public_session=DouyinPublicSession(),
    )
    signed_payload = {
        "aweme_detail": {
            "aweme_id": "7651428709099242127",
        }
    }

    with patch(
        "video2local.resolvers.DouyinSignedSession.fetch_share_aweme_detail",
        return_value=("https://www.douyin.com/video/7651428709099242127", signed_payload),
    ) as signed_fetch_mock:
        with patch("video2local.resolvers.DouyinPublicSession.fetch_share_aweme_detail") as public_fetch_mock:
            result = resolver.resolve("https://v.douyin.com/5MF6Y_tP8nk/")

    signed_fetch_mock.assert_called_once()
    public_fetch_mock.assert_not_called()
    assert result.provider_id == "native"
    assert result.payload == signed_payload


def test_native_douyin_resolver_falls_back_to_public_after_signed_retries(tmp_path: Path) -> None:
    settings = AppSettings.default_for_root(tmp_path)
    resolver = NativeDouyinResolver(
        settings=settings,
        signed_session=DouyinSignedSession(),
        public_session=DouyinPublicSession(),
    )
    public_payload = {
        "aweme_detail": {
            "aweme_id": "7651428709099242127",
        }
    }

    with patch(
        "video2local.resolvers.DouyinSignedSession.fetch_share_aweme_detail",
        side_effect=RuntimeError("signed unavailable"),
    ) as signed_fetch_mock:
        with patch(
            "video2local.resolvers.DouyinPublicSession.fetch_share_aweme_detail",
            return_value=("https://www.douyin.com/video/7651428709099242127", public_payload),
        ) as public_fetch_mock:
            result = resolver.resolve("https://v.douyin.com/5MF6Y_tP8nk/")

    assert signed_fetch_mock.call_count == 2
    public_fetch_mock.assert_called_once()
    assert result.provider_id == "native"
    assert result.payload == public_payload


def test_cdn_douyin_resolver_uses_default_ratio_and_records_redirected_url(tmp_path: Path) -> None:
    resolver = CdnDouyinResolver(settings=AppSettings.default_for_root(tmp_path))
    payload = {
        "aweme_detail": {
            "video": {
                "play_addr": {"uri": "v0300fg10000example"},
            }
        }
    }

    class FakeResponse:
        headers = {"Content-Length": "54704459"}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def geturl(self) -> str:
            return "https://v99-coldx.douyinvod.com/path/video.mp4"

    with patch("video2local.resolvers.urlopen", return_value=FakeResponse()) as open_mock:
        variants = resolver.resolve_variants_from_payload(payload)

    request = open_mock.call_args.args[0]
    assert request.get_method() == "HEAD"
    assert "video_id=v0300fg10000example" in request.full_url
    assert "ratio=default" in request.full_url
    assert variants == [
        VideoVariant(
            variant_id="cdn_default",
            quality_label="原始高码率",
            codec_label="unknown",
            bit_rate=None,
            file_size=54704459,
            width=None,
            height=None,
            download_url="https://v99-coldx.douyinvod.com/path/video.mp4",
            provider_id="cdn",
        )
    ]


@pytest.mark.parametrize("url,content_type,accepted", [
    ("https://v5-se.zjyd.zcidclink.com/path/video.mp4", "video/mp4", True),
    ("https://new-cdn.example.net/path/video.mp4", "video/mp4", True),
    ("https://v5-se.zjyd.zcidclink.com/path/video.mp4", "text/html", False),
    ("http://new-cdn.example.net/video.mp4", "video/mp4", False),
    ("https://127.0.0.1/video.mp4", "video/mp4", False),
    ("https://localhost/video.mp4", "video/mp4", False),
])
def test_cdn_accepts_valid_video_redirects_only(tmp_path: Path, url: str, content_type: str, accepted: bool) -> None:
    resolver = CdnDouyinResolver(settings=AppSettings.default_for_root(tmp_path))
    payload = {"aweme_detail": {"video": {"play_addr": {"uri": "video-id"}}}}

    class Response:
        headers = {"Content-Length": "123", "Content-Type": content_type}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def geturl(self):
            return url

    with patch("video2local.resolvers.urlopen", return_value=Response()):
        if accepted:
            assert resolver.resolve_variants_from_payload(payload)[0].download_url == url
        else:
            with pytest.raises(RuntimeError):
                resolver.resolve_variants_from_payload(payload)


def test_cdn_temporary_failure_retries_without_affecting_native_results(tmp_path: Path) -> None:
    runtime = AppRuntime(AppSettings.default_for_root(tmp_path))
    runtime.set_resolver_sources(("native", "cdn"))
    payload = {"aweme_detail": {"aweme_id": "123", "desc": "测试", "author": {"nickname": "作者"}, "video": {"play_addr": {"uri": "vid"}, "bit_rate": [{"gear_name": "hd", "play_addr": {"url_list": ["https://example.com/native.mp4"], "data_size": 100}}]}}}
    cdn_variant = VideoVariant("cdn_default", "原始高码率", "unknown", None, 200, None, None, "https://cdn.example.com/video.mp4", provider_id="cdn")
    temporary_error = RuntimeError("CDN 暂时不可用")
    temporary_error.__cause__ = URLError("connection reset")
    with patch.object(CdnDouyinResolver, "resolve_variants_from_payload", side_effect=[temporary_error, [cdn_variant]]) as resolve:
        with patch("video2local.app_runtime.time.sleep"):
            _, _, source, variants = runtime._resolve_douyin_variants(page_url="https://www.douyin.com/video/123", source_type=SourceType.SHARE_LINK, native_detail_loader=lambda: ("https://www.douyin.com/video/123", payload))
    assert resolve.call_count == 2
    assert source == "native + cdn"
    assert {variant.provider_id for variant in variants} == {"native", "cdn"}
    assert any("秒后重试" in message for message in runtime.activity_log)


def test_cdn_retries_access_denied_with_backoff(tmp_path: Path) -> None:
    runtime = AppRuntime(AppSettings.default_for_root(tmp_path))
    denied = RuntimeError("CDN 拒绝访问")
    denied.__cause__ = HTTPError("https://example.com", 403, "forbidden", {}, None)
    with patch.object(CdnDouyinResolver, "resolve_variants_from_payload", side_effect=denied) as resolve:
        with patch("video2local.app_runtime.time.sleep") as sleep:
            with pytest.raises(RuntimeError, match="拒绝访问"):
                runtime._resolve_cdn_variants({}, "123")
    assert resolve.call_count == 3
    assert [call.args[0] for call in sleep.call_args_list] == [2, 4]


def test_cdn_respects_retry_after_for_rate_limit(tmp_path: Path) -> None:
    runtime = AppRuntime(AppSettings.default_for_root(tmp_path))
    failure = RuntimeError("CDN HTTP 429")
    failure.__cause__ = HTTPError("https://example.com", 429, "rate limited", {"Retry-After": "10"}, None)
    variant = VideoVariant("cdn_default", "原始高码率", "unknown", None, 200, None, None, "https://cdn.example.com/video.mp4", provider_id="cdn")
    with patch.object(CdnDouyinResolver, "resolve_variants_from_payload", side_effect=[failure, [variant]]):
        with patch("video2local.app_runtime.time.sleep") as sleep:
            assert runtime._resolve_cdn_variants({}, "123") == [variant]
    sleep.assert_called_once_with(10)


def test_cdn_retries_one_not_found_response(tmp_path: Path) -> None:
    runtime = AppRuntime(AppSettings.default_for_root(tmp_path))
    failure = RuntimeError("CDN HTTP 404")
    failure.__cause__ = HTTPError("https://example.com", 404, "not found", {}, None)
    variant = VideoVariant("cdn_default", "原始高码率", "unknown", None, 200, None, None, "https://cdn.example.com/video.mp4", provider_id="cdn")
    with patch.object(CdnDouyinResolver, "resolve_variants_from_payload", side_effect=[failure, [variant]]) as resolve:
        with patch("video2local.app_runtime.time.sleep"):
            assert runtime._resolve_cdn_variants({}, "123") == [variant]
    assert resolve.call_count == 2


def test_kukutool_resolver_returns_variants_without_opening_a_native_metadata_page(tmp_path: Path) -> None:
    settings = AppSettings.default_for_root(tmp_path)
    resolver = KukutoolResolver(
        settings=settings,
        kukutool_session=KukutoolSession(),
    )
    kukutool_payload = {
        "title": "",
        "type": "video",
        "url": "https://cdn.example.com/native-1080.mp4",
        "videos": [
            {
                "url": "https://cdn.example.com/native-1080.mp4",
                "video_fullinfo": [
                    {"type": "540p", "size": 2430281, "url": "https://cdn.example.com/540.mp4"},
                    {"type": "超高清", "size": 67819321, "url": "https://cdn.example.com/ultra.mp4"},
                ],
            }
        ],
    }

    with patch(
        "video2local.resolvers.KukutoolSession.parse_share_url",
        return_value=kukutool_payload,
    ) as kukutool_parse_mock:
        with patch("video2local.resolvers.DouyinSignedSession.fetch_share_aweme_detail") as signed_fetch_mock:
            with patch("video2local.resolvers.DouyinPublicSession.fetch_share_aweme_detail") as public_fetch_mock:
                result = resolver.resolve("https://v.douyin.com/5MF6Y_tP8nk/")

    kukutool_parse_mock.assert_called_once_with(
        "https://v.douyin.com/5MF6Y_tP8nk/",
        base_url=settings.share_resolvers.kukutool_base_url,
    )
    signed_fetch_mock.assert_not_called()
    public_fetch_mock.assert_not_called()
    assert result.provider_id == "kukutool"
    assert result.canonical_url == "https://v.douyin.com/5MF6Y_tP8nk/"
    assert result.payload["aweme_detail"]["author"]["nickname"] == "unknown"
    assert result.payload["aweme_detail"]["video"]["video_fullinfo"][1]["type"] == "超高清"


def test_kukutool_variant_only_resolution_does_not_request_douyin_metadata(tmp_path: Path) -> None:
    settings = AppSettings.default_for_root(tmp_path)
    resolver = KukutoolResolver(
        settings=settings,
        kukutool_session=KukutoolSession(),
    )
    kukutool_payload = {
        "url": "https://cdn.example.com/ultra.mp4",
        "videos": [{"video_fullinfo": [{"type": "超高清", "url": "https://cdn.example.com/ultra.mp4"}]}],
    }

    with patch("video2local.resolvers.KukutoolSession.parse_share_url", return_value=kukutool_payload):
        with patch("video2local.resolvers.DouyinSignedSession.fetch_share_aweme_detail") as signed_mock:
            with patch("video2local.resolvers.DouyinPublicSession.fetch_share_aweme_detail") as public_mock:
                result = resolver.resolve_variants_only("https://v.douyin.com/5MF6Y_tP8nk/")

    signed_mock.assert_not_called()
    public_mock.assert_not_called()
    assert result.payload["aweme_detail"]["video"]["video_fullinfo"][0]["type"] == "超高清"


def test_kukutool_variant_only_many_reports_progress_for_each_url(tmp_path: Path) -> None:
    settings = AppSettings.default_for_root(tmp_path)
    resolver = KukutoolResolver(settings=settings, kukutool_session=KukutoolSession())
    urls = [
        "https://www.douyin.com/video/735001",
        "https://www.douyin.com/video/735002",
    ]
    payloads = [
        {"url": "https://cdn.example.com/first.mp4"},
        {"url": "https://cdn.example.com/second.mp4"},
    ]
    progress: list[tuple[int, int, str]] = []

    with patch("video2local.resolvers.KukutoolSession.parse_share_urls", return_value=payloads):
        result = resolver.resolve_variants_only_many(
            urls,
            progress_callback=lambda completed, total, url: progress.append((completed, total, url)),
        )

    assert list(result) == urls
    assert progress == [(1, 2, urls[0]), (2, 2, urls[1])]


def test_kukutool_resolver_uses_placeholder_metadata_without_native_enrichment(tmp_path: Path) -> None:
    settings = AppSettings.default_for_root(tmp_path)
    resolver = KukutoolResolver(
        settings=settings,
        kukutool_session=KukutoolSession(),
    )
    kukutool_payload = {
        "title": "",
        "type": "video",
        "url": "https://cdn.example.com/ultra.mp4",
        "videos": [
            {
                "url": "https://cdn.example.com/ultra.mp4",
                "video_fullinfo": [
                    {"type": "超高清", "size": 67819321, "url": "https://cdn.example.com/ultra.mp4"},
                ],
            }
        ],
    }

    with patch(
        "video2local.resolvers.KukutoolSession.parse_share_url",
        return_value=kukutool_payload,
    ):
        result = resolver.resolve("https://v.douyin.com/5MF6Y_tP8nk/")

    assert result.provider_id == "kukutool"
    assert result.canonical_url == "https://v.douyin.com/5MF6Y_tP8nk/"
    assert result.payload["aweme_detail"]["author"]["nickname"] == "unknown"
    assert result.payload["aweme_detail"]["video"]["play_addr"]["url_list"] == ["https://cdn.example.com/ultra.mp4"]
