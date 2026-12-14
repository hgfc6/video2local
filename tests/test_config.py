from pathlib import Path

from video2local.config import AppPaths, AppSettings, load_output_directory, save_output_directory


def test_app_paths_from_root_uses_workspace_relative_directories(tmp_path: Path) -> None:
    paths = AppPaths.from_root(tmp_path)

    assert paths.root == tmp_path
    assert paths.data_dir == tmp_path / ".video2local"
    assert paths.chrome_profile_dir == tmp_path / ".video2local" / "chrome-profile"
    assert paths.downloads_dir == tmp_path / "downloads"


def test_default_settings_enable_douyin_favorites_and_author_pages(tmp_path: Path) -> None:
    settings = AppSettings.default_for_root(tmp_path)

    assert settings.platform_name == "douyin"
    assert settings.supported_source_types == ("favorites", "author_videos")
    assert settings.paths == AppPaths.from_root(tmp_path)
    assert settings.share_resolvers.enable_kukutool_fallback is False
    assert settings.share_resolvers.kukutool_base_url == "https://dy.kukutool.com"
    assert settings.share_resolvers.enabled_sources == ("native",)


def test_output_directory_settings_ignore_missing_and_invalid_paths(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "作品下载"
    output_dir.mkdir()
    save_output_directory(data_dir, output_dir)
    assert load_output_directory(data_dir) == output_dir
    output_dir.rmdir()
    assert load_output_directory(data_dir) is None
    (data_dir / "output-directory.json").write_text("{bad json", encoding="utf-8")
    assert load_output_directory(data_dir) is None


def test_output_directory_restores_on_restart_and_can_change(tmp_path: Path) -> None:
    from video2local.app_runtime import AppRuntime
    from video2local.ui.controller import MainController

    settings = AppSettings.default_for_root(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    controller = MainController(engine=AppRuntime(settings))
    assert controller.output_dir_text == ""
    controller.set_output_dir(str(first))

    restored = MainController(engine=AppRuntime(settings))
    assert restored.output_dir_text == str(first)
    assert restored.engine.output_root_selected
    assert restored.engine.archive_manager.download_root == first
    restored.set_output_dir(str(second))
    assert MainController(engine=AppRuntime(settings)).output_dir_text == str(second)

    second.rmdir()
    invalid = MainController(engine=AppRuntime(settings))
    assert invalid.output_dir_text == ""
    assert not invalid.engine.output_root_selected


def test_output_directory_save_failure_does_not_silently_change_selection(tmp_path: Path) -> None:
    from unittest.mock import patch
    import pytest
    from video2local.app_runtime import AppRuntime
    from video2local.ui.controller import MainController

    controller = MainController(engine=AppRuntime(AppSettings.default_for_root(tmp_path)))
    with patch("video2local.app_runtime.save_output_directory", side_effect=OSError("access denied")):
        with pytest.raises(ValueError, match="无法保存输出目录设置"):
            controller.set_output_dir(str(tmp_path))
    assert controller.output_dir_text == ""
    assert not controller.engine.output_root_selected
