from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from smart_window.app_config import AppConfig
from smart_window.ui import MainWindow


def test_main_window_constructs_offscreen() -> None:
    application = QtWidgets.QApplication.instance()
    if application is None:
        application = QtWidgets.QApplication([])
    window = MainWindow(AppConfig())
    assert window.windowTitle() == "智能旋转窗控制台"
    assert not window.running
    assert window.about_button.text() == "关于"
    assert window.clear_log_button.text() == "清空日志"
    assert window.export_log_button.text() == "导出日志"
    assert window.control_tabs.count() == 3
    window.close()
