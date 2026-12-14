from pathlib import Path
from subprocess import CompletedProcess
import sys
from unittest.mock import patch
import json
from urllib.error import HTTPError

import pytest

from video2local.domain import SourceType, VideoMetadata
from video2local.downloader import DownloadRequest, YtDlpService


def test_build_command_requests_best_quality_and_output_template(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    request = DownloadRequest(
        url="https://www.douyin.com/video/735001",
        download_dir=tmp_path,
        filename_stem="晚霞%散步 [735001]",
        cookies_from_browser="chrome",
    )

    with patch("video2local.downloader.shutil.which", return_value=None):
        with patch.object(service, "_windows_path_entries", return_value=[]):
            command = service.build_command(request)

    assert command == [
        "yt-dlp",
        "--ignore-config",
        "-f",
        "bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "--print",
        "after_move:filepath",
        "-o",
        str(tmp_path / "晚霞%%散步 [735001].%(ext)s"),
        "--cookies-from-browser",
        "chrome",
        "https://www.douyin.com/video/735001",
    ]


def test_build_command_omits_browser_cookies_when_not_requested(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    request = DownloadRequest(
        url="https://www.douyin.com/video/735002",
        download_dir=tmp_path,
        filename_stem="demo [abc123]",
        cookies_from_browser=None,
    )

    with patch("video2local.downloader.shutil.which", return_value=None):
        with patch.object(service, "_windows_path_entries", return_value=[]):
            command = service.build_command(request)

    assert command == [
        "yt-dlp",
        "--ignore-config",
        "-f",
        "bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "--print",
        "after_move:filepath",
        "-o",
        str(tmp_path / "demo [abc123].%(ext)s"),
        "https://www.douyin.com/video/735002",
    ]


def test_build_command_uses_selected_format_selector_for_bilibili_variant(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    request = DownloadRequest(
        url="https://www.bilibili.com/video/BV1xx411c7mD",
        download_dir=tmp_path,
        filename_stem="测试视频-BV1xx411c7mD-1080p",
        cookies_from_browser=None,
        format_selector="80+30280",
    )

    command = service.build_command(request)

    assert command[command.index("-f") + 1] == "80+30280"
    assert command[-1] == "https://www.bilibili.com/video/BV1xx411c7mD"


def test_build_command_finds_ffmpeg_from_refreshed_windows_path(tmp_path: Path) -> None:
    ffmpeg_path = tmp_path / "tools" / "ffmpeg.exe"
    ffmpeg_path.parent.mkdir()
    ffmpeg_path.touch()
    service = YtDlpService(binary_name="yt-dlp")
    request = DownloadRequest(
        url="https://www.bilibili.com/video/BV1xx411c7mD",
        download_dir=tmp_path,
        filename_stem="测试视频-BV1xx411c7mD-1080p",
        cookies_from_browser=None,
        format_selector="80+30280",
    )

    with patch("video2local.downloader.shutil.which", side_effect=[None, str(ffmpeg_path)]):
        with patch.object(service, "_windows_path_entries", return_value=[str(ffmpeg_path.parent)]):
            command = service.build_command(request)

    assert command[command.index("--ffmpeg-location") + 1] == str(ffmpeg_path.parent)


def test_default_command_uses_current_python_module_invocation(tmp_path: Path) -> None:
    service = YtDlpService()
    request = DownloadRequest(
        url="https://www.bilibili.com/video/BV1xx411c7mD",
        download_dir=tmp_path,
        filename_stem="demo [abc123]",
        cookies_from_browser=None,
    )

    command = service.build_command(request)

    assert command[:3] == [sys.executable, "-m", "yt_dlp"]


def test_frozen_app_uses_embedded_ytdlp_instead_of_relaunching_its_executable(tmp_path: Path, monkeypatch) -> None:
    service = YtDlpService()
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    assert service._uses_embedded_ytdlp() is True


def test_background_cli_processes_are_hidden_on_windows() -> None:
    kwargs = YtDlpService._background_process_kwargs()

    assert kwargs.get("creationflags", 0) == getattr(__import__("subprocess"), "CREATE_NO_WINDOW", 0)


def test_build_command_prefers_cookie_file_over_browser_source(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    cookie_file = tmp_path / "cookies.txt"
    request = DownloadRequest(
        url="https://www.douyin.com/video/735001",
        download_dir=tmp_path,
        filename_stem="晴天 [735001]",
        cookies_from_browser="chrome",
        cookies_file=cookie_file,
    )

    command = service.build_command(request)

    assert "--cookies" in command
    assert str(cookie_file) in command
    assert "--cookies-from-browser" not in command


def test_infer_extension_returns_last_suffix_without_dot() -> None:
    service = YtDlpService(binary_name="yt-dlp")

    assert service.infer_extension("D:/downloads/晚霞散步 [735001].mp4") == "mp4"
    assert service.infer_extension("D:/downloads/archive.tar.gz") == "gz"
    assert service.infer_extension("D:/downloads/no_extension") == ""
    assert service.infer_extension("D:/downloads/.hiddenfile") == ""


def test_build_request_uses_metadata_title_and_id_for_target_name(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="douyin",
        source_type=SourceType.FAVORITES,
        video_id="735003",
        title="#海边落日",
        author_name="王五",
        page_url="https://www.douyin.com/video/735003",
        download_url="https://www.douyin.com/video/735003",
    )

    request = service.build_request(metadata=metadata, download_dir=tmp_path, cookies_from_browser="chrome")

    assert request.filename_stem == "海边落日-735003"


def test_build_request_in_flat_mode_prefixes_author_name(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    service.archive_manager.flatten_into_root = True
    metadata = VideoMetadata(
        platform="douyin",
        source_type=SourceType.FAVORITES,
        video_id="735003",
        title="#海边落日",
        author_name="王五",
        page_url="https://www.douyin.com/video/735003",
        download_url="https://www.douyin.com/video/735003",
    )

    request = service.build_request(metadata=metadata, download_dir=tmp_path, cookies_from_browser="chrome")

    assert request.filename_stem == "王五-海边落日-735003"


def test_download_returns_extension_and_output_path_from_completed_process(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="douyin",
        source_type=SourceType.FAVORITES,
        video_id="735004",
        title="晴天",
        author_name="赵六",
        page_url="https://www.douyin.com/video/735004",
        download_url="https://www.douyin.com/video/735004",
    )
    output_path = str(tmp_path / "晴天 [735004].mp4")
    completed = CompletedProcess(args=["yt-dlp"], returncode=0, stdout=f"note\n{output_path}\n", stderr="")

    with patch.object(service, "_run_download_command", return_value=completed) as command_mock:
        file_ext, local_path = service.download(metadata=metadata, target_dir=tmp_path)

    assert file_ext == "mp4"
    assert local_path == output_path
    assert command_mock.called is True


def test_download_selected_audio_video_format_requires_ffmpeg(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="bilibili",
        source_type=SourceType.SHARE_LINK,
        video_id="BV1xx411c7mD",
        title="测试视频",
        author_name="测试UP",
        page_url="https://www.bilibili.com/video/BV1xx411c7mD",
        download_url="https://www.bilibili.com/video/BV1xx411c7mD",
    )

    with patch("video2local.downloader.shutil.which", return_value=None):
        try:
            service.download(metadata=metadata, target_dir=tmp_path, format_selector="80+30280")
        except RuntimeError as exc:
            assert "ffmpeg" in str(exc)
        else:
            raise AssertionError("expected an ffmpeg requirement error")


def test_download_selected_audio_video_format_uses_refreshed_windows_path(tmp_path: Path) -> None:
    ffmpeg_path = tmp_path / "tools" / "ffmpeg.exe"
    ffmpeg_path.parent.mkdir()
    ffmpeg_path.touch()
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="bilibili",
        source_type=SourceType.SHARE_LINK,
        video_id="BV1xx411c7mD",
        title="测试视频",
        author_name="测试UP",
        page_url="https://www.bilibili.com/video/BV1xx411c7mD",
        download_url="https://www.bilibili.com/video/BV1xx411c7mD",
    )
    completed = CompletedProcess(args=["yt-dlp"], returncode=0, stdout=str(tmp_path / "output.mp4"), stderr="")

    with patch("video2local.downloader.shutil.which", side_effect=[None, str(ffmpeg_path), None, str(ffmpeg_path)]):
        with patch.object(service, "_windows_path_entries", return_value=[str(ffmpeg_path.parent)]):
            with patch.object(service, "_run_download_command", return_value=completed) as command_mock:
                service.download(metadata=metadata, target_dir=tmp_path, format_selector="80+30280")

    assert "--ffmpeg-location" in command_mock.call_args.args[0]


def test_bilibili_anonymous_download_does_not_read_regular_chrome(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(platform="bilibili", source_type=SourceType.SHARE_LINK, video_id="BV123", title="测试", author_name="作者", page_url="https://www.bilibili.com/video/BV123", download_url="https://www.bilibili.com/video/BV123")
    completed = CompletedProcess(args=["yt-dlp"], returncode=0, stdout=str(tmp_path / "output.mp4"), stderr="")
    with patch.object(service, "_run_download_command", return_value=completed) as command_mock:
        service.download(metadata, tmp_path)
    assert "--cookies-from-browser" not in command_mock.call_args.args[0]


def test_bilibili_download_shows_ytdlp_error(tmp_path: Path) -> None:
    import subprocess
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(platform="bilibili", source_type=SourceType.SHARE_LINK, video_id="BV123", title="测试", author_name="作者", page_url="https://www.bilibili.com/video/BV123", download_url="https://www.bilibili.com/video/BV123")
    with patch.object(service, "_run_download_command", side_effect=subprocess.CalledProcessError(1, ["yt-dlp"], stderr="ERROR: format unavailable")):
        with pytest.raises(RuntimeError, match="format unavailable"):
            service.download(metadata, tmp_path)


def test_download_direct_media_url_writes_mp4_file_without_yt_dlp(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="douyin",
        source_type=SourceType.FAVORITES,
        video_id="735004",
        title="晴天",
        author_name="赵六",
        page_url="https://www.douyin.com/video/735004",
        download_url="https://cdn.example.com/video.mp4?mime_type=video_mp4",
        expected_file_size=11,
    )

    class FakeResponse:
        def __init__(self) -> None:
            self._chunks = [b"video-bytes", b""]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self, size: int = -1) -> bytes:
            return self._chunks.pop(0)

    with patch("video2local.downloader.urlopen", return_value=FakeResponse()) as open_mock:
        with patch("video2local.downloader.subprocess.run") as run_mock:
            file_ext, local_path = service.download(metadata=metadata, target_dir=tmp_path)

    assert file_ext == "mp4"
    assert Path(local_path).read_bytes() == b"video-bytes"
    assert open_mock.called is True
    run_mock.assert_not_called()


def test_download_direct_cdn_media_rejects_a_size_mismatch(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="douyin",
        source_type=SourceType.FAVORITES,
        video_id="735004",
        title="晴天",
        author_name="赵六",
        page_url="https://www.douyin.com/video/735004",
        download_url="https://v99-coldx.douyinvod.com/video.mp4",
        expected_file_size=20,
    )

    class FakeResponse:
        def __init__(self) -> None:
            self._chunks = [b"too-short", b""]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self, size: int = -1) -> bytes:
            return self._chunks.pop(0)

    with patch("video2local.downloader.urlopen", return_value=FakeResponse()):
        try:
            service.download(metadata=metadata, target_dir=tmp_path)
        except RuntimeError as exc:
            assert "大小与 CDN 解析结果不一致" in str(exc)
        else:
            raise AssertionError("expected a CDN file-size validation error")

    assert not list(tmp_path.glob("*.mp4"))


def test_selected_cdn_variant_is_downloaded_directly_on_zcidclink() -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="douyin", source_type=SourceType.FAVORITES, video_id="123", title="测试",
        author_name="作者", page_url="https://www.douyin.com/video/123",
        download_url="https://v5-se.zjyd.zcidclink.com/path/video.mp4", selected_provider_id="cdn",
    )
    assert service.should_download_direct(metadata)


def test_selected_cdn_download_rejects_html_response(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="douyin", source_type=SourceType.FAVORITES, video_id="123", title="测试",
        author_name="作者", page_url="https://www.douyin.com/video/123",
        download_url="https://new-cdn.example.net/video.mp4", selected_provider_id="cdn",
    )

    class Response:
        headers = {"Content-Type": "text/html; charset=utf-8"}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    with patch("video2local.downloader.urlopen", return_value=Response()):
        with pytest.raises(RuntimeError, match="非视频内容"):
            service.download(metadata, tmp_path)
    assert not list(tmp_path.iterdir())


def test_download_direct_image_url_uses_response_content_type_without_yt_dlp(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="douyin",
        source_type=SourceType.FAVORITES,
        video_id="735004-001",
        title="图文作品",
        author_name="赵六",
        page_url="https://www.douyin.com/note/735004",
        download_url="https://cdn.example.com/image-resource",
        media_type="image",
    )

    class FakeResponse:
        headers = {"Content-Type": "image/webp; charset=binary"}

        def __init__(self) -> None:
            self._chunks = [b"image-bytes", b""]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self, size: int = -1) -> bytes:
            return self._chunks.pop(0)

    with patch("video2local.downloader.urlopen", return_value=FakeResponse()):
        with patch.object(service, "_run_download_command") as command_mock:
            file_ext, local_path = service.download(metadata=metadata, target_dir=tmp_path)

    assert file_ext == "webp"
    assert Path(local_path).read_bytes() == b"image-bytes"
    command_mock.assert_not_called()


def test_download_direct_media_streams_large_response_in_chunks(tmp_path: Path) -> None:
    service = YtDlpService(binary_name="yt-dlp")
    metadata = VideoMetadata(
        platform="douyin",
        source_type=SourceType.FAVORITES,
        video_id="7659624806903675328",
        title="大文件样本",
        author_name="汪文",
        page_url="https://www.douyin.com/video/7659624806903675328",
        download_url="https://cdn.example.com/video.mp4?mime_type=video_mp4",
    )

    class FakeResponse:
        def __init__(self) -> None:
            self._chunks = [b"abc", b"def", b""]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self, size: int = -1) -> bytes:
            if size == -1:
                raise TimeoutError("single-shot read should not be used for large files")
            return self._chunks.pop(0)

    with patch("video2local.downloader.urlopen", return_value=FakeResponse()):
        file_ext, local_path = service.download(metadata=metadata, target_dir=tmp_path)

    assert file_ext == "mp4"
    assert Path(local_path).read_bytes() == b"abcdef"


def test_probe_metadata_returns_video_metadata_from_yt_dlp_json() -> None:
    service = YtDlpService(binary_name="yt-dlp")
    payload = json.dumps(
        {
            "id": "735005",
            "title": "夜景",
            "uploader": "小明",
            "webpage_url": "https://www.douyin.com/video/735005",
        }
    )
    completed = CompletedProcess(args=["yt-dlp"], returncode=0, stdout=payload, stderr="")

    with patch("video2local.downloader.subprocess.run", return_value=completed):
        metadata = service.probe_metadata(
            url="https://www.douyin.com/video/735005",
            platform="douyin",
            source_type=SourceType.FAVORITES,
            cookies_from_browser="chrome",
        )

    assert metadata.platform == "douyin"
    assert metadata.source_type == SourceType.FAVORITES
    assert metadata.video_id == "735005"
    assert metadata.title == "夜景"
    assert metadata.author_name == "小明"
    assert metadata.page_url == "https://www.douyin.com/video/735005"
