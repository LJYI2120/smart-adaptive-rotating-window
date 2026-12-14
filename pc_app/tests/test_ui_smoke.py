from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
QtCore = pytest.importorskip("PySide6.QtCore")
QtGui = pytest.importorskip("PySide6.QtGui")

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
    assert window.plot_title.text() == "四向照度（估算 lux）"
    window.close()


def test_wheel_does_not_modify_controls() -> None:
    application = QtWidgets.QApplication.instance()
    if application is None:
        application = QtWidgets.QApplication([])
    window = MainWindow(AppConfig())

    spin_value = window.inner_frame_spin.value()
    spin_event = QtGui.QWheelEvent(
        QtCore.QPointF(4, 4),
        QtCore.QPointF(4, 4),
        QtCore.QPoint(0, 0),
        QtCore.QPoint(0, 120),
        QtCore.Qt.MouseButton.NoButton,
        QtCore.Qt.KeyboardModifier.NoModifier,
        QtCore.Qt.ScrollPhase.ScrollUpdate,
        False,
    )
    QtWidgets.QApplication.sendEvent(window.inner_frame_spin, spin_event)
    assert window.inner_frame_spin.value() == spin_value

    mode_index = window.mode_combo.currentIndex()
    mode_event = QtGui.QWheelEvent(
        QtCore.QPointF(4, 4),
        QtCore.QPointF(4, 4),
        QtCore.QPoint(0, 0),
        QtCore.QPoint(0, -120),
        QtCore.Qt.MouseButton.NoButton,
        QtCore.Qt.KeyboardModifier.NoModifier,
        QtCore.Qt.ScrollPhase.ScrollUpdate,
        False,
    )
    QtWidgets.QApplication.sendEvent(window.mode_combo, mode_event)
    assert window.mode_combo.currentIndex() == mode_index
    window.close()
