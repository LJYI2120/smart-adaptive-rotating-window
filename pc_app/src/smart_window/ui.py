"""PySide6 desktop interface for the rotating-window prototype."""

from __future__ import annotations

import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Deque

import pyqtgraph as pg
from PySide6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QEvent,
    QObject,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
)
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFont,
    QFontDatabase,
    QPainter,
    QPen,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .app_config import AppConfig, load_config, save_config
from .controller import ControlSettings, TrackingController
from .protocol import (
    FaultCode,
    Frame,
    MessageType,
    OperatingMode,
    StatusFlag,
    parse_ack,
    parse_telemetry,
)
from .serial_link import SerialLink, available_ports, preferred_port
from .solar import calculate_solar_position
from .structure import StructureInputs, evaluate_structure

MODE_LABELS = (
    ("自动天文追光", OperatingMode.AUTO),
    ("光强寻优", OperatingMode.HARVEST),
    ("辐射制冷姿态", OperatingMode.COOLING),
    ("手动角度", OperatingMode.MANUAL),
)

APP_VERSION = "V0.3.1"
CHART_COLORS = {
    "左": "#1677FF",
    "右": "#FF7D00",
    "上": "#00D6C2",
    "下": "#B37FEB",
}

pg.setConfigOptions(antialias=True, background="#FFFFFF", foreground="#6B7785")


class StyledCheckBox(QCheckBox):
    """Square industrial checkbox with a crisp painted check mark."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(24)

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        return QSize(metrics.horizontalAdvance(self.text()) + 32, 24)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        indicator = QRectF(1.0, (self.height() - 16.0) / 2.0, 16.0, 16.0)
        border_color = QColor("#1677FF" if self.hasFocus() else "#4B5E78")
        if self.isChecked():
            painter.setPen(QPen(border_color, 1.0))
            painter.setBrush(QColor("#1677FF"))
            painter.drawRoundedRect(indicator, 3.0, 3.0)
            painter.setPen(QPen(QColor("#FFFFFF"), 1.8, Qt.PenStyle.SolidLine))
            painter.drawLine(
                QPointF(indicator.left() + 3.5, indicator.center().y()),
                QPointF(indicator.left() + 6.8, indicator.bottom() - 3.8),
            )
            painter.drawLine(
                QPointF(indicator.left() + 6.8, indicator.bottom() - 3.8),
                QPointF(indicator.right() - 3.0, indicator.top() + 4.0),
            )
        else:
            painter.setPen(QPen(border_color, 1.0))
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawRoundedRect(indicator, 3.0, 3.0)
        painter.setPen(QColor("#1D2433" if self.isEnabled() else "#9AA4B2"))
        painter.setFont(self.font())
        painter.drawText(
            QRectF(indicator.right() + 8.0, 0.0, self.width() - 26.0, self.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )


class WheelSafeComboBox(QComboBox):
    """Ignore wheel changes so scrolling the page cannot alter selections."""

    def wheelEvent(self, event) -> None:
        event.ignore()


class WheelSafeDoubleSpinBox(QDoubleSpinBox):
    """Ignore wheel changes so scrolling past a field cannot edit its value."""

    def wheelEvent(self, event) -> None:
        event.ignore()


class FocusGlowFilter(QObject):
    """Add a restrained focus halo to editable controls."""

    def eventFilter(self, watched, event) -> bool:
        if event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            effect = watched.graphicsEffect()
            if isinstance(effect, QGraphicsDropShadowEffect):
                effect.setEnabled(event.type() == QEvent.Type.FocusIn)
        return False


class DashboardBackground(QWidget):
    """Light dashboard canvas with the faint engineering grid seen in reference UIs."""

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#F5F7FA"))
        painter.setPen(QPen(QColor(92, 126, 165, 20), 1.0))
        grid_size = 32
        for x_pos in range(0, self.width() + grid_size, grid_size):
            painter.drawLine(x_pos, 0, x_pos, self.height())
        for y_pos in range(0, self.height() + grid_size, grid_size):
            painter.drawLine(0, y_pos, self.width(), y_pos)


class BrandMark(QWidget):
    """Compact window-and-sun mark for the application header."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(42, 42)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#B8D5FF"), 1.0))
        painter.setBrush(QColor("#EAF3FF"))
        painter.drawRoundedRect(QRectF(1, 1, 40, 40), 8, 8)
        painter.setPen(QPen(QColor("#1677FF"), 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(10, 9, 22, 24), 2, 2)
        painter.drawLine(10, 17, 32, 17)
        painter.drawLine(21, 17, 21, 33)
        painter.setPen(QPen(QColor("#FF9A2E"), 2.0))
        painter.drawEllipse(QRectF(27, 4, 6, 6))
        for start, end in (
            (QPointF(30, 1), QPointF(30, -1)),
            (QPointF(36, 7), QPointF(38, 7)),
            (QPointF(35, 2), QPointF(37, 0)),
        ):
            painter.drawLine(start, end)


class LineIcon(QWidget):
    """Small code-drawn icon matching the reference dashboard's line style."""

    def __init__(self, kind: str, color: str = "#1677FF", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind
        self._color = QColor(color)
        self.setFixedSize(20, 20)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self._color, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._kind == "angle":
            painter.drawEllipse(QRectF(3, 3, 14, 14))
            painter.drawLine(QPointF(10, 10), QPointF(15, 6))
            painter.drawEllipse(QRectF(8.5, 8.5, 3, 3))
        elif self._kind == "target":
            painter.drawEllipse(QRectF(4, 4, 12, 12))
            painter.drawEllipse(QRectF(8, 8, 4, 4))
            painter.drawLine(2, 10, 6, 10)
            painter.drawLine(14, 10, 18, 10)
            painter.drawLine(10, 2, 10, 6)
            painter.drawLine(10, 14, 10, 18)
        elif self._kind == "sun":
            painter.drawEllipse(QRectF(6, 6, 8, 8))
            for start, end in (
                (QPointF(10, 1), QPointF(10, 4)),
                (QPointF(10, 16), QPointF(10, 19)),
                (QPointF(1, 10), QPointF(4, 10)),
                (QPointF(16, 10), QPointF(19, 10)),
                (QPointF(3.5, 3.5), QPointF(5.5, 5.5)),
                (QPointF(14.5, 14.5), QPointF(16.5, 16.5)),
                (QPointF(14.5, 5.5), QPointF(16.5, 3.5)),
                (QPointF(3.5, 16.5), QPointF(5.5, 14.5)),
            ):
                painter.drawLine(start, end)
        elif self._kind == "chart":
            points = [
                QPointF(2, 15),
                QPointF(6, 11),
                QPointF(10, 13),
                QPointF(14, 7),
                QPointF(18, 4),
            ]
            for first, second in zip(points, points[1:], strict=False):
                painter.drawLine(first, second)
            painter.drawEllipse(QRectF(16.5, 2.5, 3, 3))
        else:
            painter.setBrush(self._color)
            painter.drawEllipse(QRectF(5, 5, 10, 10))


class IconTile(QWidget):
    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon = LineIcon(kind, "#1677FF", self)
        self._icon.move(4, 4)
        self.setFixedSize(28, 28)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#B8D5FF"), 1.0))
        painter.setBrush(QColor("#EAF3FF"))
        painter.drawRoundedRect(QRectF(0.5, 0.5, 27, 27), 6, 6)


class SeriesLegend(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(246, 28)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(QFont("Microsoft YaHei", 9))
        x_pos = 0.0
        for label in ("左", "右", "上", "下"):
            painter.setPen(QPen(QColor(CHART_COLORS[label]), 2.0))
            painter.drawLine(QPointF(x_pos, 14), QPointF(x_pos + 18, 14))
            painter.setPen(QColor("#667487"))
            painter.drawText(
                QRectF(x_pos + 24, 0, 30, 28),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            x_pos += 60


class MetricCard(QFrame):
    def __init__(
        self,
        title: str,
        value: str = "--",
        *,
        icon: str = "",
        accent: str = "#1677FF",
    ) -> None:
        super().__init__()
        self.setObjectName("metricCard")
        self.setProperty("state", "neutral")
        self.setMinimumHeight(104)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)
        accent_line = QFrame()
        accent_line.setObjectName("metricAccent")
        accent_line.setFixedHeight(3)
        accent_line.setStyleSheet(f"background: {accent}; border: none;")
        outer_layout.addWidget(accent_line)
        content = QWidget()
        content.setObjectName("metricContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(16, 11, 16, 11)
        layout.setSpacing(7)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("metricTitle")
        self.icon_label = LineIcon(icon, accent)
        self.icon_label.setObjectName("metricIcon")
        title_row.addWidget(self.title_label)
        title_row.addStretch(1)
        title_row.addWidget(self.icon_label)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("metricValue")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(title_row)
        layout.addWidget(self.value_label)
        layout.addStretch(1)
        outer_layout.addWidget(content, 1)

    def set_value(self, value: str, state: str | None = None) -> None:
        self.value_label.setText(value)
        if state is not None:
            self.setProperty("state", state)
            self.style().unpolish(self)
            self.style().polish(self)


class SquareFramePreview(QWidget):
    """Draw the nested square frame using the current design dimensions."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("framePreview")
        self._opening_mm = 90.5
        self._inner_frame_mm = 247.0
        self._outer_frame_mm = 320.0
        self.setMinimumHeight(145)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(340, 170)

    def set_dimensions(
        self,
        opening_mm: float,
        inner_frame_mm: float,
        outer_frame_mm: float,
    ) -> None:
        self._opening_mm = max(1.0, opening_mm)
        self._inner_frame_mm = max(self._opening_mm, inner_frame_mm)
        self._outer_frame_mm = max(self._inner_frame_mm, outer_frame_mm)
        self.update()

    def _centered_square(self, side: float, center_x: float, center_y: float) -> QRectF:
        half = side / 2.0
        return QRectF(center_x - half, center_y - half, side, side)

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#F8FAFC"))

        margin = 28.0
        available = min(self.width() - 2.0 * margin, self.height() - 2.0 * margin)
        scale = available / self._outer_frame_mm
        center_x = self.width() / 2.0
        center_y = self.height() / 2.0

        outer = self._centered_square(self._outer_frame_mm * scale, center_x, center_y)
        inner = self._centered_square(self._inner_frame_mm * scale, center_x, center_y)
        opening = self._centered_square(self._opening_mm * scale, center_x, center_y)

        painter.setPen(QPen(QColor("#7B8A9D"), 2.0))
        painter.setBrush(QColor("#DCE4ED"))
        painter.drawRect(outer)

        painter.setPen(QPen(QColor("#8FA0B4"), 1.5))
        painter.setBrush(QColor("#EAF0F6"))
        painter.drawRect(inner)

        painter.setPen(QPen(QColor("#1677FF"), 1.5))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawRect(opening)

        painter.setPen(QColor("#536171"))
        painter.setFont(QFont("Microsoft YaHei", 8, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(center_x - 80, outer.top() - 23, 160, 20),
            Qt.AlignmentFlag.AlignCenter,
            f"外框 {self._outer_frame_mm:.1f} mm",
        )
        painter.drawText(
            QRectF(outer.left() + 6, outer.top() + 5, 116, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"内框 {self._inner_frame_mm:.1f}",
        )
        painter.drawText(
            opening.adjusted(2, 2, -2, -2),
            Qt.AlignmentFlag.AlignCenter,
            f"{self._opening_mm:.1f}",
        )


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig | None = None) -> None:
        super().__init__()
        self.config = config or load_config()
        self.serial_link = SerialLink(self.config.baud_rate)
        self.controller = TrackingController(self._controller_settings())
        self.running = False
        self.device_ready = False
        self.last_telemetry = None
        self._last_control = QElapsedTimer()
        self._last_control.start()
        self._samples: Deque[tuple[float, int, int, int, int]] = deque(maxlen=240)
        self._plot_targets: dict[str, list[float]] = {}
        self._plot_render: dict[str, list[float]] = {}
        self._plot_x = [index / 50.0 for index in range(51)]
        self._plot_y_max = 100.0

        self.setWindowTitle("智能旋转窗控制台")
        self.setMinimumSize(1220, 820)
        self.resize(1480, 940)

        self._build_ui()
        self._bind_config()
        self._connect_signals()
        self._create_timers()
        self.refresh_ports()
        self._log("软件已启动，选择串口后连接设备。")

    def _controller_settings(self) -> ControlSettings:
        return ControlSettings(
            window_azimuth_deg=self.config.window_azimuth_deg,
            cooling_target_deg=self.config.cooling_target_deg,
            light_kp=self.config.light_kp,
            light_ki=self.config.light_ki,
            light_kd=self.config.light_kd,
            light_integral_limit_deg=self.config.light_integral_limit_deg,
            light_correction_limit_deg=self.config.light_correction_limit_deg,
            deadband_deg=self.config.deadband_deg,
            max_slew_deg_per_s=self.config.max_slew_deg_per_s,
        )

    def _apply_shadow(
        self,
        widget: QWidget,
        *,
        blur: float = 18.0,
        offset_y: float = 4.0,
        alpha: int = 38,
    ) -> None:
        effect = QGraphicsDropShadowEffect(widget)
        effect.setBlurRadius(blur)
        effect.setOffset(0.0, offset_y)
        effect.setColor(QColor(0, 0, 0, alpha))
        widget.setGraphicsEffect(effect)

    def _build_ui(self) -> None:
        central = DashboardBackground()
        central.setObjectName("centralRoot")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(16)
        header.addWidget(BrandMark(), 0, Qt.AlignmentFlag.AlignVCenter)
        title_column = QVBoxLayout()
        title_column.setSpacing(4)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        title = QLabel("智能环境自适应旋转窗控制系统")
        title.setObjectName("windowTitle")
        version = QLabel(APP_VERSION)
        version.setObjectName("versionTag")
        subtitle = QLabel("太阳方位 · 光强闭环 · 串口执行")
        subtitle.setObjectName("subtitle")
        title_row.addWidget(title)
        title_row.addWidget(version)
        title_row.addStretch(1)
        title_column.addLayout(title_row)
        title_column.addWidget(subtitle)
        header.addLayout(title_column)
        header.addStretch(1)

        self.about_button = QPushButton("关于")
        self.about_button.setObjectName("linkButton")
        self.about_button.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(self.about_button, 0, Qt.AlignmentFlag.AlignTop)

        status_column = QVBoxLayout()
        status_column.setSpacing(4)
        self.connection_badge = QLabel("●  未连接")
        self.connection_badge.setObjectName("connectionBadge")
        self.connection_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.connection_badge.setMinimumWidth(88)
        self.connection_opacity = QGraphicsOpacityEffect(self.connection_badge)
        self.connection_opacity.setOpacity(1.0)
        self.connection_badge.setGraphicsEffect(self.connection_opacity)
        self.connection_label = QLabel("USB 串口 115200 8N1")
        self.connection_label.setObjectName("connectionHint")
        self.connection_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        status_column.addWidget(self.connection_badge, 0, Qt.AlignmentFlag.AlignRight)
        status_column.addWidget(self.connection_label)
        header.addLayout(status_column)
        root.addLayout(header)

        self.connection_bar = self._build_connection_group()
        root.addWidget(self.connection_bar)
        root.addLayout(self._build_metrics())

        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setObjectName("mainSplitter")
        self.main_splitter.setChildrenCollapsible(False)
        splitter = self.main_splitter
        splitter.addWidget(self._build_control_panel())
        splitter.addWidget(self._build_plot_panel())
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 4)
        splitter.setSizes([390, 1060])
        root.addWidget(splitter, 1)
        root.addWidget(self._build_log_panel())

        self.focus_filter = FocusGlowFilter(self)
        for input_widget in (
            *self.findChildren(QComboBox),
            *self.findChildren(QDoubleSpinBox),
        ):
            effect = QGraphicsDropShadowEffect(input_widget)
            effect.setBlurRadius(10.0)
            effect.setOffset(0.0, 0.0)
            effect.setColor(QColor(22, 119, 255, 86))
            effect.setEnabled(False)
            input_widget.setGraphicsEffect(effect)
            input_widget.installEventFilter(self.focus_filter)

    def _build_connection_group(self) -> QFrame:
        group = QFrame()
        group.setObjectName("connectionBar")
        self._apply_shadow(group, blur=18.0, offset_y=4.0, alpha=32)
        layout = QHBoxLayout(group)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)

        label = QLabel("设备连接")
        label.setObjectName("connectionBarTitle")
        layout.addWidget(label)
        self.port_combo = WheelSafeComboBox()
        self.port_combo.setMinimumWidth(280)
        self.port_combo.setMinimumHeight(32)
        layout.addWidget(self.port_combo)

        self.refresh_button = QPushButton("刷新")
        self.refresh_button.setObjectName("secondaryButton")
        self.auto_connect_button = QPushButton("自动连接")
        self.auto_connect_button.setObjectName("secondaryButton")
        self.connect_button = QPushButton("连接设备")
        self.connect_button.setObjectName("primaryButton")
        layout.addWidget(self.refresh_button)
        layout.addWidget(self.auto_connect_button)
        layout.addWidget(self.connect_button)
        layout.addStretch(1)

        parameter_hint = QLabel("USB · 115200 8N1")
        parameter_hint.setObjectName("connectionBarHint")
        layout.addWidget(parameter_hint)
        return group

    def _build_metrics(self) -> QGridLayout:
        layout = QGridLayout()
        layout.setHorizontalSpacing(16)
        layout.setContentsMargins(0, 0, 0, 0)
        self.angle_card = MetricCard("当前角度", "-- °", icon="angle", accent="#1677FF")
        self.target_card = MetricCard("目标角度", "-- °", icon="target", accent="#00B7D6")
        self.solar_card = MetricCard("太阳方位 / 高度", "--", icon="sun", accent="#FF7D00")
        self.status_card = MetricCard("运行状态", "待连接", icon="status", accent="#00B42A")
        for index, card in enumerate(
            (
                self.angle_card,
                self.target_card,
                self.solar_card,
                self.status_card,
            )
        ):
            layout.addWidget(card, 0, index)
            layout.setColumnStretch(index, 1)
            self._apply_shadow(card, blur=16.0, offset_y=3.0, alpha=28)
        return layout

    def _build_control_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("controlDeck")
        panel.setMinimumWidth(380)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(8)
        self._apply_shadow(panel, blur=16.0, offset_y=4.0, alpha=24)
        tabs = QTabWidget()
        tabs.setObjectName("controlTabs")
        tabs.setDocumentMode(True)
        self.control_tabs = tabs

        run_tab = QWidget()
        run_layout = QVBoxLayout(run_tab)
        run_layout.setContentsMargins(0, 10, 0, 0)
        run_layout.setSpacing(14)
        mode_group = QGroupBox("运行控制")
        mode_layout = QVBoxLayout(mode_group)
        mode_layout.setContentsMargins(14, 18, 14, 14)
        mode_layout.setSpacing(10)
        self.mode_combo = WheelSafeComboBox()
        for label, mode in MODE_LABELS:
            self.mode_combo.addItem(label, int(mode))
        mode_layout.addWidget(self.mode_combo)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("启动追踪")
        self.start_button.setObjectName("primaryButton")
        self.stop_button = QPushButton("停止运动")
        self.stop_button.setObjectName("secondaryButton")
        self.emergency_button = QPushButton("立即停止")
        self.emergency_button.setObjectName("dangerButton")
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)
        buttons.addWidget(self.emergency_button)
        mode_layout.addLayout(buttons)

        self.clear_fault_button = QPushButton("清除故障")
        self.clear_fault_button.setObjectName("warningButton")
        mode_layout.addWidget(self.clear_fault_button)
        run_layout.addWidget(mode_group)

        location_group = QGroupBox("太阳位置参数")
        form = QFormLayout(location_group)
        form.setContentsMargins(14, 18, 14, 14)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self.latitude_spin = self._double_spin(-90.0, 90.0, 4)
        self.longitude_spin = self._double_spin(-180.0, 180.0, 4)
        self.timezone_spin = self._double_spin(-14.0, 14.0, 1)
        self.window_azimuth_spin = self._double_spin(0.0, 360.0, 1)
        form.addRow("纬度 (°)", self.latitude_spin)
        form.addRow("经度 (°)", self.longitude_spin)
        form.addRow("UTC 时区", self.timezone_spin)
        form.addRow("窗口朝向 (°)", self.window_azimuth_spin)
        self.urumqi_button = QPushButton("使用乌鲁木齐坐标")
        form.addRow(self.urumqi_button)
        run_layout.addWidget(location_group)

        target_group = QGroupBox("目标与增益")
        target_form = QFormLayout(target_group)
        target_form.setVerticalSpacing(7)
        self.manual_target_spin = self._double_spin(-90.0, 90.0, 1)
        self.cooling_target_spin = self._double_spin(-90.0, 90.0, 1)
        self.light_gain_spin = self._double_spin(0.0, 50.0, 2)
        self.deadband_spin = self._double_spin(0.0, 10.0, 1)
        self.slew_spin = self._double_spin(0.5, 60.0, 1)
        target_form.addRow("手动角度 (°)", self.manual_target_spin)
        target_form.addRow("制冷姿态 (°)", self.cooling_target_spin)
        target_form.addRow("光差 P 增益", self.light_gain_spin)
        target_form.addRow("角度死区 (°)", self.deadband_spin)
        target_form.addRow("最大速度 (°/s)", self.slew_spin)

        parameter_tab = QWidget()
        parameter_layout = QVBoxLayout(parameter_tab)
        parameter_layout.setContentsMargins(0, 10, 0, 0)
        parameter_layout.addWidget(target_group)
        parameter_layout.addStretch(1)

        self.auto_heartbeat_check = StyledCheckBox("保持通信心跳")
        self.auto_heartbeat_check.setChecked(True)
        run_layout.addWidget(self.auto_heartbeat_check)
        run_layout.addStretch(1)
        tabs.addTab(run_tab, "运行设置")
        tabs.addTab(parameter_tab, "目标参数")

        structure_content = QWidget()
        structure_layout = QVBoxLayout(structure_content)
        structure_layout.setContentsMargins(0, 10, 8, 8)
        structure_layout.setSpacing(14)
        structure_scroll = QScrollArea()
        structure_scroll.setObjectName("structureScroll")
        structure_scroll.setWidgetResizable(True)
        structure_scroll.setFrameShape(QFrame.Shape.NoFrame)
        structure_scroll.setWidget(structure_content)

        self.frame_preview = SquareFramePreview()
        structure_layout.addWidget(self.frame_preview)

        dimensions_group = QGroupBox("模型关键尺寸（mm）")
        dimensions_form = QFormLayout(dimensions_group)
        dimensions_form.setContentsMargins(14, 18, 14, 14)
        dimensions_form.setHorizontalSpacing(14)
        dimensions_form.setVerticalSpacing(10)
        self.inner_opening_spin = self._double_spin(20.0, 2000.0, 1)
        self.inner_frame_spin = self._double_spin(20.0, 2000.0, 1)
        self.outer_frame_spin = self._double_spin(20.0, 2000.0, 1)
        dimensions_form.addRow("内框内边", self.inner_opening_spin)
        dimensions_form.addRow("内框外边", self.inner_frame_spin)
        dimensions_form.addRow("外框外边", self.outer_frame_spin)
        structure_layout.addWidget(dimensions_group)

        drive_group = QGroupBox("质量与驱动校核")
        drive_form = QFormLayout(drive_group)
        drive_form.setContentsMargins(14, 18, 14, 14)
        drive_form.setHorizontalSpacing(14)
        drive_form.setVerticalSpacing(10)
        self.mass_spin = self._double_spin(0.1, 20.0, 2)
        self.center_offset_spin = self._double_spin(0.1, 200.0, 1)
        self.gear_ratio_spin = self._double_spin(1.0, 50.0, 1)
        self.motor_torque_spin = self._double_spin(0.05, 10.0, 2)
        self.motor_torque_spin.setSingleStep(0.05)
        drive_form.addRow("整体质量 (kg)", self.mass_spin)
        drive_form.addRow("质心偏心 (mm)", self.center_offset_spin)
        drive_form.addRow("减速比", self.gear_ratio_spin)
        drive_form.addRow("电机保持力矩 (N·m)", self.motor_torque_spin)
        structure_layout.addWidget(drive_group)

        estimate_group = QGroupBox("设计估算")
        estimate_layout = QVBoxLayout(estimate_group)
        estimate_layout.setContentsMargins(14, 18, 14, 14)
        estimate_layout.setSpacing(8)
        self.structure_margin_label = QLabel("余量 --")
        self.structure_margin_label.setObjectName("structureMargin")
        self.structure_detail_label = QLabel()
        self.structure_detail_label.setWordWrap(True)
        self.structure_advice_label = QLabel()
        self.structure_advice_label.setWordWrap(True)
        self.structure_advice_label.setObjectName("secondaryText")
        estimate_layout.addWidget(self.structure_margin_label)
        estimate_layout.addWidget(self.structure_detail_label)
        estimate_layout.addWidget(self.structure_advice_label)
        structure_layout.addWidget(estimate_group)

        climate_group = QGroupBox("乌鲁木齐环境提示")
        climate_layout = QVBoxLayout(climate_group)
        climate_layout.setContentsMargins(14, 18, 14, 14)
        climate = QLabel(
            "温带大陆性干旱气候：昼夜温差和太阳辐照较强，春季多风、"
            "冬季低温且空气干燥。模型需考虑风载、低温线材、密封防尘和"
            "转轴质心平衡。"
        )
        climate.setWordWrap(True)
        climate.setObjectName("secondaryText")
        climate_layout.addWidget(climate)
        structure_layout.addWidget(climate_group)
        structure_layout.addStretch(1)
        tabs.addTab(structure_scroll, "结构校核")

        layout.addWidget(tabs, 1)
        return panel

    def _build_plot_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("plotCard")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        chart_icon = IconTile("chart")
        chart_icon.setObjectName("chartIcon")
        title_row.addWidget(chart_icon)
        title_stack = QVBoxLayout()
        title_stack.setSpacing(0)
        kicker = QLabel("REAL-TIME ESTIMATED ILLUMINANCE")
        kicker.setObjectName("chartKicker")
        title = QLabel("四向照度（估算 lux）")
        title.setObjectName("sectionTitle")
        self.plot_title = title
        title_stack.addWidget(kicker)
        title_stack.addWidget(title)
        title_row.addLayout(title_stack)
        title_row.addSpacing(22)
        title_row.addWidget(SeriesLegend(), 0, Qt.AlignmentFlag.AlignVCenter)
        self.average_label = QLabel("平均照度 -- lux")
        self.average_label.setObjectName("averageValue")
        title_row.addStretch(1)
        title_row.addWidget(self.average_label)
        layout.addLayout(title_row)

        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setObjectName("lightPlot")
        self.plot_widget.setBackground("#FFFFFF")
        self.plot_widget.setMinimumHeight(360)
        self.plot_widget.setMouseEnabled(x=False, y=False)
        self.plot_widget.hideButtons()
        self.plot_widget.setMenuEnabled(False)
        self.plot_widget.showGrid(x=True, y=True, alpha=0.11)
        self.plot_widget.setLabel("left", "估算照度（lux）", color="#6B7785")
        self.plot_widget.setLabel("bottom", "时间（s）", color="#6B7785")
        self.plot_widget.setXRange(0.0, 1.0, padding=0.0)
        self.plot_widget.setYRange(0.0, self._plot_y_max, padding=0.0)
        view_box = self.plot_widget.getViewBox()
        view_box.setLimits(xMin=0.0, xMax=1.0, yMin=0.0)
        view_box.setMouseEnabled(x=False, y=False)
        for axis_name in ("left", "bottom"):
            axis = self.plot_widget.getAxis(axis_name)
            axis.setPen(pg.mkPen("#E5E9F0", width=1))
            axis.setTextPen(pg.mkPen("#6B7785"))
            axis.setStyle(
                tickFont=QFont("Segoe UI", 9),
                tickLength=-5,
                tickTextOffset=6,
            )
        self.curves = {}
        for key in ("左", "右", "上", "下"):
            self.curves[key] = self.plot_widget.plot(
                pen=pg.mkPen(CHART_COLORS[key], width=2),
                name=key,
            )
        layout.addWidget(self.plot_widget, 1)
        self._apply_shadow(panel, blur=16.0, offset_y=4.0, alpha=24)
        return panel

    def _build_log_panel(self) -> QWidget:
        group = QFrame()
        group.setObjectName("logCard")
        group.setMinimumHeight(184)
        self._apply_shadow(group, blur=16.0, offset_y=3.0, alpha=24)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(8)
        header = QHBoxLayout()
        title = QLabel("运行日志")
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.clear_log_button = QPushButton("清空日志")
        self.clear_log_button.setObjectName("textButton")
        self.export_log_button = QPushButton("导出日志")
        self.export_log_button.setObjectName("textButton")
        header.addWidget(self.clear_log_button)
        header.addWidget(self.export_log_button)
        layout.addLayout(header)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(600)
        self.log_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.log_view.setMinimumHeight(120)
        self.log_view.setMaximumHeight(170)
        layout.addWidget(self.log_view)
        return group

    def _double_spin(
        self,
        minimum: float,
        maximum: float,
        decimals: int,
    ) -> QDoubleSpinBox:
        spin = WheelSafeDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setSingleStep(0.1 if decimals <= 2 else 0.0001)
        spin.setAccelerated(True)
        spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        spin.setMinimumWidth(120)
        spin.setMinimumHeight(32)
        return spin

    def _bind_config(self) -> None:
        self.latitude_spin.setValue(self.config.latitude_deg)
        self.longitude_spin.setValue(self.config.longitude_deg)
        self.timezone_spin.setValue(self.config.utc_offset_hours)
        self.window_azimuth_spin.setValue(self.config.window_azimuth_deg)
        self.cooling_target_spin.setValue(self.config.cooling_target_deg)
        self.light_gain_spin.setValue(self.config.light_kp)
        self.deadband_spin.setValue(self.config.deadband_deg)
        self.slew_spin.setValue(self.config.max_slew_deg_per_s)
        self.manual_target_spin.setValue(self.config.manual_target_deg)
        self.inner_opening_spin.setValue(self.config.inner_opening_mm)
        self.inner_frame_spin.setValue(self.config.inner_frame_outer_mm)
        self.outer_frame_spin.setValue(self.config.outer_frame_mm)
        self.mass_spin.setValue(self.config.window_mass_kg)
        self.center_offset_spin.setValue(self.config.center_offset_mm)
        self.gear_ratio_spin.setValue(self.config.gear_ratio)
        self.motor_torque_spin.setValue(self.config.motor_torque_nm)
        index = self.mode_combo.findData(int(self.config.mode))
        if index >= 0:
            self.mode_combo.setCurrentIndex(index)
        self._update_frame_preview()
        self._update_structure_estimate()

    def _connect_signals(self) -> None:
        self.about_button.clicked.connect(self.show_about)
        self.refresh_button.clicked.connect(self.refresh_ports)
        self.auto_connect_button.clicked.connect(self.auto_connect)
        self.connect_button.clicked.connect(self.toggle_connection)
        self.start_button.clicked.connect(self.start_control)
        self.stop_button.clicked.connect(self.stop_control)
        self.emergency_button.clicked.connect(self.stop_control)
        self.clear_fault_button.clicked.connect(self.clear_fault)
        self.manual_target_spin.valueChanged.connect(self._manual_target_changed)
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        self.urumqi_button.clicked.connect(self._apply_urumqi_preset)
        self.clear_log_button.clicked.connect(self.clear_log)
        self.export_log_button.clicked.connect(self.export_log)
        for spin in (
            self.inner_opening_spin,
            self.inner_frame_spin,
            self.outer_frame_spin,
            self.mass_spin,
            self.center_offset_spin,
            self.gear_ratio_spin,
            self.motor_torque_spin,
        ):
            spin.valueChanged.connect(self._update_structure_estimate)
        for spin in (
            self.inner_opening_spin,
            self.inner_frame_spin,
            self.outer_frame_spin,
        ):
            spin.valueChanged.connect(self._update_frame_preview)

    def _create_timers(self) -> None:
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(20)
        self.poll_timer.timeout.connect(self.poll_serial)

        self.heartbeat_timer = QTimer(self)
        self.heartbeat_timer.setInterval(250)
        self.heartbeat_timer.timeout.connect(self.send_heartbeat)

        self.control_timer = QTimer(self)
        self.control_timer.setInterval(500)
        self.control_timer.timeout.connect(self.update_control_target)

        self.plot_timer = QTimer(self)
        self.plot_timer.setInterval(16)
        self.plot_timer.timeout.connect(self._advance_plot_animation)
        self.plot_timer.start()

    def refresh_ports(self) -> None:
        ports = available_ports()
        selected = self.port_combo.currentData()
        self.port_combo.clear()
        for port in ports:
            self.port_combo.addItem(f"{port.device} · {port.description}", port.device)
            self.port_combo.setItemData(
                self.port_combo.count() - 1,
                port.hardware_id,
                Qt.ItemDataRole.ToolTipRole,
            )
        preferred = preferred_port(ports)
        if preferred:
            index = self.port_combo.findData(preferred)
            if index >= 0:
                self.port_combo.setCurrentIndex(index)
        elif selected:
            index = self.port_combo.findData(selected)
            if index >= 0:
                self.port_combo.setCurrentIndex(index)
        self._log(f"检测到 {len(ports)} 个串口。")

    def auto_connect(self) -> None:
        self.refresh_ports()
        port = self.port_combo.currentData()
        if port:
            self._connect_port(str(port))
        else:
            QMessageBox.warning(self, "未找到串口", "请检查 USB 数据线和 CH340 驱动。")

    def toggle_connection(self) -> None:
        if self.serial_link.connected:
            self._disconnect_port()
            return
        port = self.port_combo.currentData()
        if not port:
            QMessageBox.warning(self, "未选择串口", "请选择一个 USB 串口。")
            return
        self._connect_port(str(port))

    def _connect_port(self, port: str) -> None:
        try:
            self.serial_link.connect(port)
            self.serial_link.hello()
        except Exception as exc:
            self._log(f"串口连接失败：{exc}")
            QMessageBox.critical(self, "连接失败", str(exc))
            return

        self.device_ready = False
        self._set_connection_status("已连接", True)
        self.connection_badge.setToolTip(f"串口 {port} 已打开，等待设备握手")
        self.connection_label.setText(f"{port} · 115200 8N1")
        self.connect_button.setText("断开")
        self.status_card.set_value("等待握手", "warning")
        self.config.port = port
        self.poll_timer.start()
        self.heartbeat_timer.start()
        self.control_timer.start()
        self._log(f"已打开 {port}，等待设备握手。")

    def _disconnect_port(self) -> None:
        if self.running:
            self.stop_control()
        self.poll_timer.stop()
        self.heartbeat_timer.stop()
        self.control_timer.stop()
        self.serial_link.disconnect()
        self.device_ready = False
        self._set_connection_status("未连接", False)
        self.connection_badge.setToolTip("串口尚未连接")
        self.connection_label.setText("USB 串口 115200 8N1")
        self.connect_button.setText("连接设备")
        self.status_card.set_value("待连接", "neutral")
        self._log("串口已断开。")

    def _set_connection_status(self, text: str, connected: bool) -> None:
        self.connection_badge.setText(f"●  {text}")
        self.connection_badge.setProperty("connected", connected)
        self.connection_badge.style().unpolish(self.connection_badge)
        self.connection_badge.style().polish(self.connection_badge)
        self._badge_animation = QPropertyAnimation(
            self.connection_opacity,
            b"opacity",
            self,
        )
        self._badge_animation.setDuration(150)
        self._badge_animation.setStartValue(0.55)
        self._badge_animation.setEndValue(1.0)
        self._badge_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._badge_animation.start()

    def show_about(self) -> None:
        dialog = QMessageBox(self)
        dialog.setWindowTitle("关于")
        dialog.setIcon(QMessageBox.Icon.Information)
        dialog.setText(
            "智能环境自适应旋转窗控制系统 V1.0\n\n"
            "Copyright © 2026 刘俊逸（软著申报用）"
        )
        dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
        dialog.exec()

    def clear_log(self) -> None:
        self.log_view.clear()

    def export_log(self) -> None:
        default_name = datetime.now().strftime("smart-window-log-%Y%m%d-%H%M%S.txt")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出运行日志",
            str(Path.home() / "Desktop" / default_name),
            "文本文件 (*.txt)",
        )
        if not path:
            return
        output = Path(path)
        if not output.suffix:
            output = output.with_suffix(".txt")
        output.write_text(self.log_view.toPlainText(), encoding="utf-8")
        self._log(f"运行日志已导出：{output}")

    def _current_config(self) -> AppConfig:
        self.config.latitude_deg = self.latitude_spin.value()
        self.config.longitude_deg = self.longitude_spin.value()
        self.config.utc_offset_hours = self.timezone_spin.value()
        self.config.window_azimuth_deg = self.window_azimuth_spin.value()
        self.config.cooling_target_deg = self.cooling_target_spin.value()
        self.config.light_kp = self.light_gain_spin.value()
        self.config.deadband_deg = self.deadband_spin.value()
        self.config.max_slew_deg_per_s = self.slew_spin.value()
        self.config.manual_target_deg = self.manual_target_spin.value()
        self.config.inner_opening_mm = self.inner_opening_spin.value()
        self.config.inner_frame_outer_mm = self.inner_frame_spin.value()
        self.config.outer_frame_mm = self.outer_frame_spin.value()
        self.config.window_mass_kg = self.mass_spin.value()
        self.config.center_offset_mm = self.center_offset_spin.value()
        self.config.gear_ratio = self.gear_ratio_spin.value()
        self.config.motor_torque_nm = self.motor_torque_spin.value()
        self.config.mode = OperatingMode(self.mode_combo.currentData())
        self.config.validate()
        self.controller.settings = self._controller_settings()
        return self.config

    def _apply_urumqi_preset(self) -> None:
        self.latitude_spin.setValue(43.8256)
        self.longitude_spin.setValue(87.6168)
        self.timezone_spin.setValue(8.0)
        self._log("已应用乌鲁木齐坐标：43.8256°N，87.6168°E。")

    def _update_structure_estimate(self) -> None:
        try:
            result = evaluate_structure(
                StructureInputs(
                    window_mass_kg=self.mass_spin.value(),
                    center_offset_mm=self.center_offset_spin.value(),
                    gear_ratio=self.gear_ratio_spin.value(),
                    motor_torque_nm=self.motor_torque_spin.value(),
                )
            )
        except ValueError:
            self.structure_margin_label.setText("余量：参数无效")
            return

        self.structure_margin_label.setText(
            f"减速后安全余量 {result.safety_margin:.2f}×"
        )
        self.structure_detail_label.setText(
            f"重力力矩 {result.gravity_torque_nm:.3f} N·m\n"
            f"考虑摩擦需求 {result.required_torque_nm:.3f} N·m\n"
            f"减速后可用 {result.available_torque_nm:.3f} N·m\n"
            f"直驱余量 {result.direct_drive_margin:.2f}×"
        )
        self.structure_advice_label.setText(result.recommendation)

    def _update_frame_preview(self) -> None:
        self.frame_preview.set_dimensions(
            self.inner_opening_spin.value(),
            self.inner_frame_spin.value(),
            self.outer_frame_spin.value(),
        )

    def send_heartbeat(self) -> None:
        if self.serial_link.connected and self.auto_heartbeat_check.isChecked():
            try:
                self.serial_link.heartbeat()
            except Exception as exc:
                self._log(f"心跳发送失败：{exc}")
                self._disconnect_port()

    def start_control(self) -> None:
        if not self.serial_link.connected:
            QMessageBox.warning(self, "未连接", "请先连接控制设备。")
            return
        if not self.device_ready:
            QMessageBox.warning(self, "等待握手", "尚未收到设备握手响应。")
            return
        try:
            config = self._current_config()
            self.serial_link.set_mode(config.mode)
            if self.last_telemetry is not None:
                self.controller.reset(self.last_telemetry.angle_deg)
            self.serial_link.set_target(
                self.last_telemetry.angle_deg if self.last_telemetry else 0.0
            )
            self.serial_link.start()
            self.running = True
            self._last_control.restart()
            self.status_card.set_value("启动中", "warning")
            self._log("已发送启动命令，设备将先执行限位归零。")
        except Exception as exc:
            self._log(f"启动失败：{exc}")

    def stop_control(self) -> None:
        self.running = False
        if self.serial_link.connected:
            try:
                self.serial_link.stop()
            except Exception as exc:
                self._log(f"停止命令发送失败：{exc}")
        self.status_card.set_value("已停止", "neutral")
        self._log("已发送停止命令。")

    def clear_fault(self) -> None:
        if not self.serial_link.connected:
            return
        try:
            self.serial_link.clear_fault()
            self._log("已发送故障复位命令。")
        except Exception as exc:
            self._log(f"故障复位失败：{exc}")

    def _manual_target_changed(self, value: float) -> None:
        if (
            self.serial_link.connected
            and self.device_ready
            and self.mode_combo.currentData() == int(OperatingMode.MANUAL)
        ):
            try:
                self.serial_link.set_target(value)
            except Exception as exc:
                self._log(f"手动角度发送失败：{exc}")

    def _mode_changed(self) -> None:
        if self.serial_link.connected and self.device_ready:
            try:
                self.serial_link.set_mode(OperatingMode(self.mode_combo.currentData()))
            except Exception as exc:
                self._log(f"模式发送失败：{exc}")

    def update_control_target(self) -> None:
        if not self.running or not self.serial_link.connected:
            return
        try:
            config = self._current_config()
            now = datetime.now()
            solar = calculate_solar_position(
                now,
                config.latitude_deg,
                config.longitude_deg,
                config.utc_offset_hours,
            )
            self.solar_card.set_value(
                f"{solar.azimuth_deg:.1f}° / {solar.elevation_deg:.1f}°"
            )
            if self.last_telemetry is None:
                return
            elapsed_s = max(0.05, self._last_control.restart() / 1000.0)
            decision = self.controller.update(
                config.mode,
                self.last_telemetry,
                solar,
                config.manual_target_deg,
                elapsed_s,
            )
            self.serial_link.set_target(decision.target_angle_deg)
            self.target_card.set_value(f"{decision.target_angle_deg:.1f} °")
        except Exception as exc:
            self._log(f"追光计算失败：{exc}")
            self.stop_control()

    def poll_serial(self) -> None:
        try:
            frames = self.serial_link.poll()
        except Exception as exc:
            self._log(f"串口读取失败：{exc}")
            self._disconnect_port()
            return
        for frame in frames:
            self._handle_frame(frame)

    def _handle_frame(self, frame: Frame) -> None:
        if frame.message_type == MessageType.HELLO_ACK:
            if frame.payload[:4] == b"SWC1":
                self.device_ready = True
                version = ".".join(str(value) for value in frame.payload[4:7])
                self._log(f"设备握手成功，固件 {version}。")
            return

        if frame.message_type == MessageType.TELEMETRY:
            try:
                telemetry = parse_telemetry(frame)
            except ValueError as exc:
                self._log(f"遥测解析失败：{exc}")
                return
            self._handle_telemetry_frame(telemetry)
            return

        if frame.message_type == MessageType.ACK:
            acknowledgement = parse_ack(frame)
            if int(acknowledgement.result) != 0:
                self._log(
                    f"设备拒绝命令 0x{acknowledgement.command:02X}，"
                    f"结果 {int(acknowledgement.result)}。"
                )
            return

        if frame.message_type == MessageType.FAULT and len(frame.payload) >= 2:
            code = frame.payload[0]
            try:
                name = FaultCode(code).name
            except ValueError:
                name = f"UNKNOWN_{code}"
                self.status_card.set_value(f"故障 {name}", "error")
            self._log(f"设备故障：{name}，详情 0x{frame.payload[1]:02X}。")

    def _handle_telemetry_frame(self, telemetry) -> None:
        self.last_telemetry = telemetry
        self.angle_card.set_value(f"{telemetry.angle_deg:.1f} °")
        self.average_label.setText(f"平均照度 {telemetry.average_light:.0f} lux")

        status_labels = {
            StatusFlag.ENABLED: "已使能",
            StatusFlag.HOMING: "归零中",
            StatusFlag.MOVING: "运动中",
            StatusFlag.LIMIT_MIN: "下限位",
            StatusFlag.LIMIT_MAX: "上限位",
            StatusFlag.EMERGENCY_STOP: "急停",
            StatusFlag.COMM_TIMEOUT: "通信超时",
            StatusFlag.SENSOR_FAULT: "传感器故障",
            StatusFlag.MOTOR_FAULT: "电机故障",
            StatusFlag.HOMED: "已归零",
        }
        status_names = [
            label
            for flag, label in status_labels.items()
            if telemetry.has_status(flag)
        ]
        has_error = (
            telemetry.has_status(StatusFlag.EMERGENCY_STOP)
            or telemetry.has_status(StatusFlag.MOTOR_FAULT)
            or telemetry.has_status(StatusFlag.COMM_TIMEOUT)
        )
        has_warning = (
            telemetry.has_status(StatusFlag.SENSOR_FAULT)
            or telemetry.has_status(StatusFlag.LIMIT_MIN)
            or telemetry.has_status(StatusFlag.LIMIT_MAX)
        )
        self.status_card.set_value(
            ", ".join(status_names) or "待机",
            "error" if has_error else "warning" if has_warning else "normal",
        )

        if has_error:
            self.running = False

        timestamp = time.time()
        self._samples.append(
            (
                timestamp,
                telemetry.light_left,
                telemetry.light_right,
                telemetry.light_up,
                telemetry.light_down,
            )
        )
        self._update_plot_targets()

    def _update_plot_targets(self) -> None:
        if not self._samples:
            return
        newest = self._samples[-1][0]
        window_start = newest - 1.0
        recent = [sample for sample in self._samples if sample[0] >= window_start]
        if not recent:
            return

        sample_times = [max(0.0, min(1.0, sample[0] - window_start)) for sample in recent]

        for value_index, key in enumerate(("左", "右", "上", "下"), start=1):
            values = [float(sample[value_index]) for sample in recent]
            anchor_times = [0.0, *sample_times, 1.0]
            anchor_values = [values[0], *values, values[-1]]
            estimated_lux: list[float] = []
            segment = 0
            for x_value in self._plot_x:
                while (
                    segment + 1 < len(anchor_times) - 1
                    and x_value > anchor_times[segment + 1]
                ):
                    segment += 1
                left_time = anchor_times[segment]
                right_time = anchor_times[segment + 1]
                fraction = 0.0
                if right_time > left_time:
                    fraction = (x_value - left_time) / (right_time - left_time)
                raw_value = anchor_values[segment] + (
                    anchor_values[segment + 1] - anchor_values[segment]
                ) * max(0.0, min(1.0, fraction))
                estimated_lux.append(max(0.0, raw_value))
            self._plot_targets[key] = estimated_lux

    def _advance_plot_animation(self) -> None:
        if not self._plot_targets:
            return
        first_frame = not self._plot_render
        for key, target in self._plot_targets.items():
            current = self._plot_render.get(key)
            if current is None:
                current = list(target)
            else:
                current = [
                    previous + (destination - previous) * 0.22
                    for previous, destination in zip(current, target, strict=True)
                ]
            self._plot_render[key] = current
            self.curves[key].setData(self._plot_x, current)
        maximum_target = max(
            max(values)
            for values in self._plot_targets.values()
        )
        desired_y_max = max(1.0, maximum_target * 1.15)
        if first_frame:
            self._plot_y_max = desired_y_max
        else:
            self._plot_y_max += (desired_y_max - self._plot_y_max) * 0.12
        self.plot_widget.setYRange(0.0, self._plot_y_max, padding=0.0)

    def _log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        upper = message.upper()
        error_words = ("ERROR", "失败", "故障", "异常")
        warning_words = ("WARN", "告警", "警告", "等待握手", "未找到", "未连接")
        if any(word in upper for word in error_words):
            level = "ERROR"
            level_color = QColor("#F5222D")
            level_background = QColor("#FFF0F0")
            body_color = QColor("#F5222D")
        elif any(word in upper for word in warning_words):
            level = "WARN"
            level_color = QColor("#FF7D00")
            level_background = QColor("#FFF4E8")
            body_color = QColor("#FF7D00")
        else:
            level = "INFO"
            level_color = QColor("#1677FF")
            level_background = QColor("#EAF3FF")
            body_color = QColor("#1D2433")

        cursor = self.log_view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if not self.log_view.document().isEmpty():
            cursor.insertBlock()
        timestamp_format = QTextCharFormat()
        timestamp_format.setForeground(QColor("#6B7785"))
        timestamp_format.setFont(QFont("Consolas", 9))
        cursor.insertText(f"{stamp}  ", timestamp_format)
        level_format = QTextCharFormat()
        level_format.setForeground(level_color)
        level_format.setBackground(level_background)
        level_format.setFont(QFont("Consolas", 8, QFont.Weight.DemiBold))
        cursor.insertText(f" {level:<5} ", level_format)
        body_format = QTextCharFormat()
        body_format.setForeground(body_color)
        body_format.setFont(QFont("Microsoft YaHei", 9))
        cursor.insertText(message, body_format)
        self.log_view.setTextCursor(cursor)
        self.log_view.ensureCursorVisible()

    def closeEvent(self, event: QCloseEvent) -> None:
        try:
            self._current_config()
            save_config(self.config)
        except Exception:
            pass
        if self.serial_link.connected:
            try:
                self.serial_link.stop()
            except Exception:
                pass
            self.serial_link.disconnect()
        event.accept()


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font_dir = Path("C:/Windows/Fonts")
    for font_name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "segoeuib.ttf"):
        font_path = font_dir / font_name
        if font_path.exists():
            QFontDatabase.addApplicationFont(str(font_path))
    families = set(QFontDatabase.families())
    preferred_fonts = (
        "Microsoft YaHei",
        "Microsoft YaHei UI",
        "Segoe UI",
        "Noto Sans SC",
    )
    font_family = next(
        (family for family in preferred_fonts if family in families),
        app.font().family(),
    )
    app.setFont(QFont(font_family, 10))
    pg.setConfigOptions(antialias=True, background="#FFFFFF", foreground="#6B7785")
    app.setStyleSheet(
        """
        QMainWindow, QWidget#centralRoot {
            background: #F5F7FA;
            color: #1D2433;
            font-family: "Microsoft YaHei", "Segoe UI";
            font-size: 10pt;
        }
        QWidget {
            color: #1D2433;
            font-family: "Microsoft YaHei", "Segoe UI";
        }
        QMessageBox {
            background: #FFFFFF;
        }
        QLabel {
            background: transparent;
        }
        QFrame#connectionBar, QFrame#plotCard, QFrame#logCard, QFrame#controlDeck {
            background: #FFFFFF;
            border: 1px solid #E5E9F0;
            border-radius: 6px;
        }
        QGroupBox {
            background: #F8FAFD;
            border: 1px solid #E5ECF4;
            border-radius: 6px;
            margin-top: 17px;
            padding-top: 10px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 11px;
            padding: 0 5px;
            color: #6B7785;
            background: #F8FAFD;
            font-size: 9pt;
            font-weight: 500;
        }
        QPushButton {
            min-height: 18px;
            max-height: 18px;
            padding: 6px 14px;
            background: #EEF2F7;
            border: 1px solid #D8DFE8;
            border-radius: 4px;
            color: #354255;
            font-weight: 500;
        }
        QPushButton:hover {
            background: #E4EAF2;
            border-color: #BFCAD8;
        }
        QPushButton:pressed {
            background: #DCE4EE;
        }
        QPushButton#primaryButton {
            background: #1677FF;
            border-color: #1677FF;
            color: #FFFFFF;
            font-weight: 700;
        }
        QPushButton#primaryButton:hover {
            background: #2F86FF;
            border-color: #2F86FF;
        }
        QPushButton#primaryButton:pressed {
            background: #0E67E5;
        }
        QPushButton#secondaryButton {
            background: #EEF2F7;
            border-color: #D8DFE8;
            color: #354255;
        }
        QPushButton#secondaryButton:hover {
            background: #E4EAF2;
        }
        QPushButton#warningButton {
            background: #FF7D00;
            border-color: #FF7D00;
            color: #FFFFFF;
            font-weight: 700;
        }
        QPushButton#warningButton:hover {
            background: #FF9226;
            border-color: #FF9226;
        }
        QPushButton#dangerButton {
            background: #F5222D;
            border-color: #F5222D;
            color: #FFFFFF;
            font-weight: 700;
        }
        QPushButton#dangerButton:hover {
            background: #FF3B46;
            border-color: #FF3B46;
        }
        QPushButton#dangerButton:pressed {
            background: #D91B26;
        }
        QPushButton#linkButton, QPushButton#textButton {
            min-height: 12px;
            max-height: 18px;
            padding: 3px 7px;
            background: transparent;
            border: 1px solid transparent;
            color: #6B7785;
            font-weight: 500;
        }
        QPushButton#linkButton:hover, QPushButton#textButton:hover {
            color: #1677FF;
            background: #EAF3FF;
            border-color: #CFE0FA;
        }
        QPushButton#linkButton:pressed, QPushButton#textButton:pressed {
            background: #DDEBFA;
        }
        QPushButton:disabled {
            background: #F1F3F6;
            border-color: #E1E5EB;
            color: #A0A9B5;
            opacity: 0.58;
        }
        QComboBox, QDoubleSpinBox, QPlainTextEdit {
            background: #FBFCFE;
            border: 1px solid #D8DFE8;
            border-radius: 4px;
            padding: 6px 9px;
            color: #1D2433;
            selection-background-color: #1677FF;
            selection-color: #FFFFFF;
        }
        QComboBox, QDoubleSpinBox {
            min-height: 20px;
            max-height: 20px;
        }
        QComboBox:hover, QDoubleSpinBox:hover, QPlainTextEdit:hover {
            border-color: #AEBBCB;
        }
        QComboBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {
            border: 1px solid #1677FF;
        }
        QComboBox::drop-down {
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 26px;
            background: #F4F7FA;
            border-left: 1px solid #D8DFE8;
            border-top-right-radius: 4px;
            border-bottom-right-radius: 4px;
        }
        QComboBox::down-arrow {
            width: 8px;
            height: 8px;
        }
        QComboBox QAbstractItemView {
            background: #FFFFFF;
            border: 1px solid #D8DFE8;
            color: #1D2433;
            selection-background-color: #DCEBFF;
            outline: 0;
        }
        QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
            subcontrol-origin: border;
            width: 22px;
            background: #F4F7FA;
            border-left: 1px solid #D8DFE8;
        }
        QDoubleSpinBox::up-button {
            subcontrol-position: top right;
            border-bottom: 1px solid #D8DFE8;
            border-top-right-radius: 4px;
        }
        QDoubleSpinBox::down-button {
            subcontrol-position: bottom right;
            border-bottom-right-radius: 4px;
        }
        QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
            background: #E6EEF8;
        }
        QDoubleSpinBox::up-arrow, QDoubleSpinBox::down-arrow {
            width: 7px;
            height: 7px;
        }
        QPlainTextEdit#logView {
            padding: 8px 10px;
            border-color: #E2E7EE;
        }
        QLabel#connectionBarTitle {
            color: #445162;
            font-size: 9pt;
            font-weight: 600;
        }
        QLabel#connectionBarHint, QLabel#connectionHint {
            color: #7A8796;
            font-family: "Segoe UI", "Microsoft YaHei";
            font-size: 8.5pt;
        }
        QLabel#windowTitle {
            color: #1D2433;
            font-size: 19pt;
            font-weight: 700;
        }
        QLabel#versionTag {
            background: #EAF3FF;
            border: 1px solid #B9D7FF;
            border-radius: 4px;
            padding: 2px 7px;
            color: #1677FF;
            font-family: "Segoe UI";
            font-size: 8.5pt;
            font-weight: 600;
        }
        QLabel#subtitle, QLabel#secondaryText, QLabel#metricTitle {
            color: #6B7785;
            font-size: 9pt;
        }
        QLabel#sectionTitle {
            color: #1D2433;
            font-size: 12pt;
            font-weight: 700;
        }
        QLabel#averageValue {
            color: #536171;
            font-family: "Segoe UI", "Microsoft YaHei";
            font-weight: 600;
        }
        QLabel#chartKicker {
            color: #1677FF;
            font-family: "Segoe UI", "Microsoft YaHei";
            font-size: 7.5pt;
            font-weight: 700;
        }
        QLabel#chartIcon {
            min-width: 28px;
            max-width: 28px;
            min-height: 28px;
            max-height: 28px;
            background: #EAF3FF;
            border: 1px solid #C6DDFF;
            border-radius: 6px;
            color: #1677FF;
            font-family: "Segoe UI Symbol";
            font-size: 16pt;
            font-weight: 700;
        }
        QLabel#connectionBadge {
            background: #EEF1F5;
            color: #6B7785;
            border: 1px solid #D6DDE7;
            border-radius: 14px;
            padding: 4px 13px;
            font-weight: 600;
        }
        QLabel#connectionBadge[connected="true"] {
            background: #EAF8EE;
            color: #008E22;
            border-color: #00B42A;
        }
        QFrame#metricCard {
            background: #FFFFFF;
            border: 1px solid #E5E9F0;
            border-radius: 6px;
        }
        QFrame#metricCard QWidget#metricContent {
            background: transparent;
        }
        QLabel#metricIcon {
            color: #8A96A6;
            font-family: "Segoe UI Symbol";
            font-size: 11pt;
        }
        QLabel#metricValue {
            color: #1D2433;
            font-family: "Segoe UI", "Microsoft YaHei";
            font-size: 25pt;
            font-weight: 700;
        }
        QFrame#metricCard[state="normal"] QLabel#metricValue {
            color: #00B42A;
        }
        QFrame#metricCard[state="warning"] QLabel#metricValue {
            color: #FF7D00;
        }
        QFrame#metricCard[state="error"] QLabel#metricValue {
            color: #F5222D;
        }
        QSplitter::handle {
            background: transparent;
            width: 14px;
        }
        QTabWidget::pane {
            border: none;
            background: transparent;
            top: -1px;
        }
        QTabBar {
            qproperty-drawBase: 0;
            background: transparent;
        }
        QTabBar::tab {
            background: transparent;
            color: #6B7785;
            border: none;
            border-bottom: 2px solid transparent;
            padding: 8px 13px;
            margin-right: 4px;
            font-weight: 500;
        }
        QTabBar::tab:selected {
            background: transparent;
            color: #1D2433;
            border-bottom: 2px solid #1677FF;
        }
        QTabBar::tab:hover:!selected {
            color: #344255;
        }
        QScrollArea {
            background: transparent;
            border: none;
        }
        QScrollArea > QWidget > QWidget {
            background: transparent;
        }
        QWidget#framePreview {
            background: #F8FAFC;
            border: 1px solid #E5ECF4;
            border-radius: 6px;
        }
        QScrollBar:vertical {
            width: 8px;
            margin: 2px;
            background: transparent;
        }
        QScrollBar::handle:vertical {
            min-height: 28px;
            background: #C5CFDB;
            border-radius: 3px;
        }
        QScrollBar::handle:vertical:hover {
            background: #AEBBCB;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0;
        }
        QLabel#structureMargin {
            color: #00B42A;
            font-size: 14pt;
            font-weight: 700;
        }
        QToolTip {
            background: #FFFFFF;
            border: 1px solid #D8DFE8;
            color: #1D2433;
            padding: 5px;
        }
        """
    )
