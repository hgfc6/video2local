from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QGroupBox, QScrollArea, QSplitter, QTableWidget

from video2local.ui.controller import MainController
from video2local.ui.main_window import MainWindow


class FakeEngine:
    started = False

    def launch_chrome(self) -> None:
        return None

    def stop_sync(self) -> None:
        return None

    def open_downloads_dir(self) -> None:
        return None

    def get_latest_sync_run(self):
        return None

    def start_sync(self):
        self.started = True
        class Summary:
            discovered_count = 0
            downloaded_count = 0
            skipped_count = 0
            failed_count = 0
            status = "completed"

        return Summary()


def test_main_window_builds_buttons_and_status_label() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow(MainController(engine=FakeEngine()))

    assert window.windowTitle() == "Video2Local"
    assert "浏览器页批量同步" in window.guide_label.text()
    assert window.output_dir_input.text() == ""
    assert window.output_dir_input.placeholderText() == "请选择下载输出目录"
    assert window.output_dir_button.text() == "选择目录"
    assert window.limit_input.placeholderText() == "留空至末尾"
    assert window.start_input.text() == "1"
    assert not hasattr(window, "quality_strategy_input")
    assert window.native_resolver_checkbox.isChecked() is True
    assert window.kukutool_resolver_checkbox.isChecked() is False
    assert window.cdn_resolver_checkbox.isChecked() is True
    assert window.share_input.placeholderText() == "粘贴抖音分享文案、短链或视频链接"
    assert window.parse_share_button.text() == "解析分享链接"
    assert window.download_share_button.text() == "下载所选版本"
    assert window.launch_button.text() == "启动 Chrome"
    assert window.validate_button.text() == "检查当前页面"
    assert window.sample_button.text() == "下载首个样本"
    assert window.start_button.text() == "开始同步"
    assert window.stop_button.text() == "停止同步"
    assert window.open_downloads_button.text() == "打开下载目录"
    assert window.summary_button.text() == "查看最近摘要"
    assert window.status_label.text() == "待命"
    assert window.detail_label.text() == "未开始同步"
    assert window.summary_label.text() == "暂无最近一次同步摘要"
    assert window.source_label.text() == "解析来源: -"
    group_titles = [group.title() for group in window.findChildren(QGroupBox)]
    assert "批量同步" in group_titles
    assert "单链接解析" in group_titles
    assert "结果预览" in group_titles
    assert "同步设置" in group_titles
    assert len(window.findChildren(QTableWidget)) == 1
    assert len(window.findChildren(QSplitter)) == 2
    assert window.height() <= 820
    scroll_areas = window.findChildren(QScrollArea)
    assert len(scroll_areas) == 1
    assert scroll_areas[0].widgetResizable() is True

    window.close()
    app.quit()


def test_main_window_switches_to_bilibili_workbench_and_hides_douyin_resolvers() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow(MainController(engine=FakeEngine()))

    window.handle_platform_switch("bilibili")

    assert window.controller.platform_mode == "bilibili"
    assert window.bilibili_platform_button.isChecked() is True
    assert window.resolver_widget.isHidden() is True
    assert window.bilibili_resolver_hint.isHidden() is False
    assert "Bilibili" in window.share_input.placeholderText()

    window.close()
    app.quit()


def test_main_window_keeps_sync_preview_table_scrollable() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow(MainController(engine=FakeEngine()))

    assert window.results_table.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOn
    assert window.results_table.verticalScrollBarPolicy() == Qt.ScrollBarAlwaysOn
    assert window.results_table.minimumHeight() >= 220
    assert window.results_table.wordWrap() is False

    window.close()
    app.quit()


def test_compact_window_keeps_results_and_log_separate_with_long_status() -> None:
    app = QApplication.instance() or QApplication([])
    controller = MainController(engine=FakeEngine())
    window = MainWindow(controller)
    window.resize(1100, 700)
    controller.detail_text = "很长的作品标题和错误详情" * 60
    controller.summary_text = "很长的同步摘要" * 60
    window.show()
    window.refresh_labels()
    app.processEvents()

    splitter = window.findChild(QSplitter, "resultsSplitter")
    assert splitter is not None and splitter.orientation() == Qt.Vertical
    assert window.results_table.height() >= 220
    assert window.activity_log_view.height() >= 120
    assert window.results_group.geometry().bottom() < window.activity_log_view.mapTo(splitter, window.activity_log_view.rect().topLeft()).y()
    assert window.status_label.width() >= 110
    assert window.source_label.width() >= 110
    assert window.detail_label.toolTip() == controller.detail_text
    assert window.findChild(QScrollArea, "sidebarScroll").widgetResizable()

    window.close()
    app.quit()


def test_results_can_be_copied_after_refresh_and_show_full_tooltip() -> None:
    app = QApplication.instance() or QApplication([])
    controller = MainController(engine=FakeEngine())
    window = MainWindow(controller)
    metadata = type("Metadata", (), {"author_name": "作者", "title": "很长的作品标题 <完整内容>", "video_id": "123"})()
    controller.sync_preview_items = [type("Preview", (), {
        "metadata": metadata,
        "provider_summary": "native + cdn",
        "variant_summary": "原始高码率(12 MB)",
        "selected_quality_label": "原始高码率",
    })()]
    controller.results_revision += 1
    window.refresh_results_table()
    window.results_table.setCurrentCell(0, 1)
    window.results_table.setColumnWidth(1, 110)
    window.refresh_results_table()
    window._copy_selected_results()

    assert QApplication.clipboard().text() == metadata.title
    assert "&lt;完整内容&gt;" in window.results_table.item(0, 1).toolTip()
    assert window.results_table.columnWidth(1) == 110
    assert window.activity_log_view.minimumHeight() >= 120
    resolver_layout = window.resolver_widget.layout()
    assert resolver_layout.getItemPosition(resolver_layout.indexOf(window.native_resolver_checkbox))[:2] == (0, 0)
    assert resolver_layout.getItemPosition(resolver_layout.indexOf(window.cdn_resolver_checkbox))[:2] == (1, 0)
    assert resolver_layout.getItemPosition(resolver_layout.indexOf(window.kukutool_resolver_checkbox))[:2] == (2, 0)

    window.close()
    app.quit()


def test_main_window_requires_output_directory_before_download_actions() -> None:
    app = QApplication.instance() or QApplication([])
    engine = FakeEngine()
    window = MainWindow(MainController(engine=engine))

    window.handle_start()

    assert engine.started is False
    assert window.controller.status_text == "错误: 请先选择下载输出目录"
    assert window.controller.detail_text == "请修正下载设置后重试"

    window.close()
    app.quit()


def test_main_window_uses_shared_results_table_for_share_parse() -> None:
    app = QApplication.instance() or QApplication([])

    class ShareEngine(FakeEngine):
        def parse_share_text(self, raw_text: str):
            return type("ParseResult", (), {
                "provider_id": "kukutool",
                "metadata": type("Metadata", (), {
                    "video_id": "7651428709099242127",
                    "title": "分享视频",
                    "author_name": "香菜严选",
                })(),
                "variants": [
                    type("Variant", (), {
                        "variant_id": "ultra_1",
                        "quality_label": "超高清",
                        "codec_label": "H.265",
                        "bit_rate": 9900000,
                        "file_size": 64700000,
                        "is_recommended": True,
                    })()
                ],
            })()

    controller = MainController(engine=ShareEngine())
    window = MainWindow(controller)

    controller.parse_share_text("https://v.douyin.com/5MF6Y_tP8nk/")
    controller.wait_for_sync(timeout=1.0)
    window.refresh_labels()

    headers = [window.results_table.horizontalHeaderItem(index).text() for index in range(window.results_table.columnCount())]
    assert headers == ["选择", "清晰度", "来源", "编码", "码率", "大小", "推荐"]
    assert window.results_table.rowCount() == 1
    assert window.results_table.item(0, 0).flags() & Qt.ItemIsUserCheckable
    assert window.results_table.item(0, 0).checkState() == Qt.Unchecked
    assert window.results_table.item(0, 1).text() == "超高清"
    assert window.results_table.item(0, 2).text() == "native"

    window.close()
    app.quit()


def test_main_window_downloads_checked_share_variant(tmp_path) -> None:
    app = QApplication.instance() or QApplication([])

    class ShareEngine(FakeEngine):
        downloaded_variant_id: str | None = None

        def parse_share_text(self, raw_text: str):
            return type("ParseResult", (), {
                "provider_id": "kukutool",
                "metadata": type("Metadata", (), {
                    "video_id": "7651428709099242127",
                    "title": "分享视频",
                    "author_name": "香菜严选",
                })(),
                "variants": [
                    type("Variant", (), {
                        "variant_id": "1080_1",
                        "quality_label": "1080p",
                        "codec_label": "H.264",
                        "bit_rate": 3609000,
                        "file_size": 3640000,
                        "is_recommended": False,
                    })(),
                    type("Variant", (), {
                        "variant_id": "ultra_1",
                        "quality_label": "超高清",
                        "codec_label": "H.265",
                        "bit_rate": 9900000,
                        "file_size": 64700000,
                        "is_recommended": True,
                    })(),
                ],
            })()

        def download_share_variant(self, parse_result, variant_id: str):
            self.downloaded_variant_id = variant_id
            return type("DownloadResult", (), {"local_path": "downloads/分享视频-7651428709099242127-超高清.mp4"})()

    engine = ShareEngine()
    controller = MainController(engine=engine)
    window = MainWindow(controller)

    controller.parse_share_text("https://v.douyin.com/5MF6Y_tP8nk/")
    controller.wait_for_sync(timeout=1.0)
    window.refresh_labels()
    window.results_table.item(0, 0).setCheckState(Qt.Checked)
    window.output_dir_input.setText(str(tmp_path))

    window.handle_download_share()
    controller.wait_for_sync(timeout=1.0)

    assert engine.downloaded_variant_id == "ultra_1"

    window.close()
    app.quit()


def test_main_window_uses_shared_results_table_for_sync_preview() -> None:
    app = QApplication.instance() or QApplication([])

    class PreviewEngine(FakeEngine):
        def preview_sync(self):
            return type("PreviewResult", (), {
                "source": type("Source", (), {"platform": "douyin", "source_type": type("SourceType", (), {"value": "favorites"})()})(),
                "items": [
                    type("PreviewItem", (), {
                        "metadata": type("Metadata", (), {
                            "video_id": "735001",
                            "title": "海边夜景",
                            "author_name": "作者甲",
                        })(),
                        "provider_summary": "kukutool + native",
                        "variant_summary": "超高清(64.67 MB), 2160p(5.16 MB), 1080p(3.64 MB)",
                        "selected_quality_label": "超高清",
                        "selected_file_size": 67819321,
                    })()
                ],
            })()

    controller = MainController(engine=PreviewEngine())
    window = MainWindow(controller)

    controller.preview_sync()
    controller.wait_for_sync(timeout=1.0)
    window.refresh_labels()

    headers = [window.results_table.horizontalHeaderItem(index).text() for index in range(window.results_table.columnCount())]
    assert headers == ["作者", "标题", "视频ID", "解析来源", "可用版本", "默认下载"]
    assert window.results_table.item(0, 3).text() == "kukutool + native"
    assert "2160p" in window.results_table.item(0, 4).text()
    assert window.results_table.item(0, 5).text() == "超高清"

    window.close()
    app.quit()


def test_main_window_rebuilds_shared_table_when_share_parse_follows_sync_preview() -> None:
    app = QApplication.instance() or QApplication([])

    class MixedFlowEngine(FakeEngine):
        def parse_share_text(self, raw_text: str):
            return type("ParseResult", (), {
                "provider_id": "native",
                "metadata": type("Metadata", (), {
                    "video_id": "7651428709099242127",
                    "title": "单链接视频",
                    "author_name": "单链接作者",
                })(),
                "variants": [
                    type("Variant", (), {
                        "variant_id": "1080_1",
                        "quality_label": "1080p",
                        "codec_label": "H.264",
                        "bit_rate": 3609000,
                        "file_size": 3640000,
                        "is_recommended": True,
                    })(),
                ],
            })()

    controller = MainController(engine=MixedFlowEngine())
    window = MainWindow(controller)

    controller.preview_sync()
    controller.wait_for_sync(timeout=1.0)
    window.refresh_labels()
    controller.parse_share_text("https://v.douyin.com/5MF6Y_tP8nk/")
    controller.wait_for_sync(timeout=1.0)
    window.refresh_labels()

    headers = [window.results_table.horizontalHeaderItem(index).text() for index in range(window.results_table.columnCount())]
    assert headers == ["选择", "清晰度", "来源", "编码", "码率", "大小", "推荐"]
    assert window.results_table.rowCount() == 1
    assert window.results_table.item(0, 0).flags() & Qt.ItemIsUserCheckable
    assert window.results_table.item(0, 0).text() == ""
    assert window.results_table.item(0, 1).text() == "1080p"

    window.close()
    app.quit()
