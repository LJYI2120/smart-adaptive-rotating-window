from __future__ import annotations

import math
import os
import time
from datetime import datetime
import tkinter as tk
from tkinter import messagebox, ttk

from . import __version__
from .logger import ExperimentLogger, RunMetadata, default_records_dir
from .model import Sample
from .serial_source import SerialError, SerialSource, available_ports
from .simulation import DemoGenerator


COLORS = {
    "navy": "#17365D",
    "navy_hover": "#244E7B",
    "teal": "#167D78",
    "teal_light": "#DDF3F0",
    "orange": "#D97706",
    "blue": "#2563A6",
    "red": "#B42318",
    "green": "#16794B",
    "bg": "#F3F6F8",
    "panel": "#FFFFFF",
    "border": "#D8E0E7",
    "text": "#17212B",
    "muted": "#667085",
}


class TrendChart(tk.Canvas):
    def __init__(self, master, *, title: str, unit: str, colors: tuple[str, str]):
        super().__init__(
            master,
            background=COLORS["panel"],
            highlightthickness=0,
            height=230,
        )
        self.title = title
        self.unit = unit
        self.colors = colors
        self.x_values: list[float] = []
        self.series: tuple[list[float], list[float]] = ([], [])
        self.bind("<Configure>", lambda _event: self.redraw())

    def set_data(
        self,
        x_values: list[float],
        first: list[float],
        second: list[float],
    ):
        self.x_values = list(x_values)
        self.series = (list(first), list(second))
        self.redraw()

    def redraw(self):
        self.delete("all")
        width = max(self.winfo_width(), 500)
        height = max(self.winfo_height(), 280)
        left, right, top, bottom = 58, 24, 58, 42
        plot_w = width - left - right
        plot_h = height - top - bottom

        self.create_text(
            20,
            20,
            anchor="w",
            text=self.title,
            fill=COLORS["text"],
            font=("Microsoft YaHei UI", 12, "bold"),
        )
        self.create_line(
            width - 280,
            24,
            width - 260,
            24,
            fill=self.colors[0],
            width=3,
        )
        self.create_text(
            width - 252,
            24,
            anchor="w",
            text="裸组件",
            fill=COLORS["muted"],
            font=("Microsoft YaHei UI", 9),
        )
        self.create_line(
            width - 160,
            24,
            width - 140,
            24,
            fill=self.colors[1],
            width=3,
        )
        self.create_text(
            width - 132,
            24,
            anchor="w",
            text="复合组件",
            fill=COLORS["muted"],
            font=("Microsoft YaHei UI", 9),
        )

        for i in range(6):
            y = top + plot_h * i / 5
            self.create_line(left, y, left + plot_w, y, fill="#E8EDF1")
        for i in range(7):
            x = left + plot_w * i / 6
            self.create_line(x, top, x, top + plot_h, fill="#EFF2F5")

        all_values = self.series[0] + self.series[1]
        if not all_values:
            lower, upper = 0.0, 1.0
        else:
            minimum = min(all_values)
            maximum = max(all_values)
            span = max(maximum - minimum, 1.0)
            lower = math.floor((minimum - span * 0.12) * 2) / 2
            upper = math.ceil((maximum + span * 0.12) * 2) / 2

        for i in range(6):
            ratio = i / 5
            y = top + plot_h * ratio
            value = upper - (upper - lower) * ratio
            self.create_text(
                left - 10,
                y,
                anchor="e",
                text=f"{value:.1f}",
                fill=COLORS["muted"],
                font=("Consolas", 9),
            )
        self.create_text(
            14,
            top + plot_h / 2,
            angle=90,
            text=self.unit,
            fill=COLORS["muted"],
            font=("Microsoft YaHei UI", 9),
        )

        self.create_line(
            left,
            top + plot_h,
            left + plot_w,
            top + plot_h,
            fill=COLORS["border"],
            width=1,
        )
        self.create_line(
            left,
            top,
            left,
            top + plot_h,
            fill=COLORS["border"],
            width=1,
        )

        if len(self.x_values) < 2:
            self.create_text(
                left + plot_w / 2,
                top + plot_h / 2,
                text="等待实验数据…",
                fill=COLORS["muted"],
                font=("Microsoft YaHei UI", 12),
            )
            return

        x_min, x_max = self.x_values[0], self.x_values[-1]
        if x_max <= x_min:
            x_max = x_min + 1.0

        def point(index: int, value: float) -> tuple[float, float]:
            x = left + (self.x_values[index] - x_min) / (x_max - x_min) * plot_w
            y = top + (upper - value) / max(upper - lower, 0.001) * plot_h
            return x, y

        for series_index, values in enumerate(self.series):
            points: list[float] = []
            for idx, value in enumerate(values):
                points.extend(point(idx, value))
            if len(points) >= 4:
                self.create_line(
                    *points,
                    fill=self.colors[series_index],
                    width=2.5,
                    smooth=False,
                )
                last_x, last_y = points[-2], points[-1]
                self.create_oval(
                    last_x - 3,
                    last_y - 3,
                    last_x + 3,
                    last_y + 3,
                    fill=self.colors[series_index],
                    outline="white",
                )

        for i in range(6):
            ratio = i / 5
            x = left + plot_w * ratio
            value = x_min + (x_max - x_min) * ratio
            self.create_text(
                x,
                top + plot_h + 16,
                text=f"{value:.0f}s",
                fill=COLORS["muted"],
                font=("Consolas", 8),
            )


class KpiCard(tk.Frame):
    def __init__(self, master, title: str, value: str, suffix: str, accent: str):
        super().__init__(
            master,
            background=COLORS["panel"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        self.accent = accent
        tk.Frame(self, bg=accent, height=4).pack(fill="x")
        tk.Label(
            self,
            text=title,
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", padx=10, pady=(7, 0))
        row = tk.Frame(self, bg=COLORS["panel"])
        row.pack(fill="x", padx=10, pady=(0, 7))
        self.value = tk.Label(
            row,
            text=value,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("DIN Alternate", 21, "bold"),
        )
        self.value.pack(side="left")
        tk.Label(
            row,
            text=suffix,
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Microsoft YaHei UI", 9),
        ).pack(side="left", padx=(5, 0), pady=(8, 0))

    def set(self, value: str):
        self.value.configure(text=value)


class MonitorApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"光伏被动热管理监测平台 v{__version__}")
        self.root.geometry("1400x800+30+20")
        self.root.minsize(1150, 700)
        self.root.configure(bg=COLORS["bg"])
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.records_dir = default_records_dir()
        self.recorder = ExperimentLogger(self.records_dir)
        self.generator = DemoGenerator()
        self.serial_source: SerialSource | None = None
        self.running = False
        self.paused = False
        self.start_monotonic = 0.0
        self.paused_total = 0.0
        self.paused_at = 0.0
        self.tick_job: str | None = None
        self.sample_index = 0
        self.elapsed_values: list[float] = []
        self.base_temp_values: list[float] = []
        self.test_temp_values: list[float] = []
        self.base_power_values: list[float] = []
        self.test_power_values: list[float] = []
        self.active_alarms: set[str] = set()
        self.last_sample: Sample | None = None
        self.summary_on_stop = True

        self._configure_style()
        self._build_header()
        self._build_layout()
        self._refresh_ports()
        self._log_event("应用已启动。默认使用仿真数据，可选择串口硬件模式。")
        self._set_status("待机", COLORS["muted"])

    def _configure_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        self.root.option_add("*Font", "{Microsoft YaHei UI} 10")
        style.configure(
            "TCombobox",
            padding=6,
            fieldbackground="white",
            background="white",
            bordercolor=COLORS["border"],
            arrowcolor=COLORS["navy"],
        )
        style.configure(
            "Treeview",
            rowheight=28,
            font=("Microsoft YaHei UI", 9),
            background="white",
            fieldbackground="white",
            bordercolor=COLORS["border"],
        )
        style.configure(
            "Treeview.Heading",
            font=("Microsoft YaHei UI", 9, "bold"),
            foreground=COLORS["navy"],
            background="#EAF0F5",
        )
        style.map("Treeview", background=[("selected", "#DDF3F0")])
        style.configure(
            "TNotebook",
            background=COLORS["panel"],
            borderwidth=0,
        )
        style.configure(
            "TNotebook.Tab",
            padding=(18, 8),
            font=("Microsoft YaHei UI", 9, "bold"),
        )

    def _build_header(self):
        header = tk.Frame(self.root, bg=COLORS["navy"], height=64)
        header.pack(fill="x")
        header.pack_propagate(False)
        left = tk.Frame(header, bg=COLORS["navy"])
        left.pack(side="left", padx=22, pady=8)
        tk.Label(
            left,
            text="光伏多通道相变—蒸发—辐射被动热管理监测平台",
            bg=COLORS["navy"],
            fg="white",
            font=("Microsoft YaHei UI", 15, "bold"),
        ).pack(anchor="w")
        tk.Label(
            left,
            text="第六届高校电气电子工程创新大赛 · 赛道A · 硬件作品",
            bg=COLORS["navy"],
            fg="#BED2E5",
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", pady=(2, 0))

        right = tk.Frame(header, bg=COLORS["navy"])
        right.pack(side="right", padx=24)
        self.mode_badge = tk.Label(
            right,
            text="仿真数据",
            bg=COLORS["teal"],
            fg="white",
            font=("Microsoft YaHei UI", 9, "bold"),
            padx=12,
            pady=6,
        )
        self.mode_badge.pack(side="left", padx=8)
        self.clock_label = tk.Label(
            right,
            text="",
            bg=COLORS["navy"],
            fg="#DCE8F2",
            font=("Consolas", 10),
        )
        self.clock_label.pack(side="left", padx=8)

    def _build_layout(self):
        body = tk.Frame(self.root, bg=COLORS["bg"])
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        self.sidebar = tk.Frame(body, bg=COLORS["navy"], width=270)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.content = tk.Frame(body, bg=COLORS["bg"])
        self.content.grid(row=0, column=1, sticky="nsew", padx=14, pady=12)

        self._build_sidebar()
        self._build_content()

    def _sidebar_label(self, text: str) -> tk.Label:
        return tk.Label(
            self.sidebar,
            text=text,
            bg=COLORS["navy"],
            fg="#D8E5F1",
            font=("Microsoft YaHei UI", 9),
            anchor="w",
        )

    def _build_sidebar(self):
        pad = {"padx": 20}
        tk.Label(
            self.sidebar,
            text="实验控制",
            bg=COLORS["navy"],
            fg="white",
            font=("Microsoft YaHei UI", 14, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(14, 8), **pad)

        self._sidebar_label("数据来源").pack(fill="x", **pad)
        self.source_var = tk.StringVar(value="仿真演示")
        self._last_source = "仿真演示"
        self.source_combo = ttk.Combobox(
            self.sidebar,
            textvariable=self.source_var,
            values=("仿真演示", "串口硬件"),
            state="readonly",
        )
        self.source_combo.pack(fill="x", pady=(3, 6), **pad)
        self.source_combo.bind("<<ComboboxSelected>>", self._on_source_change)

        self._sidebar_label("实验组别").pack(fill="x", **pad)
        self.experiment_var = tk.StringVar(value="三系统复合")
        ttk.Combobox(
            self.sidebar,
            textvariable=self.experiment_var,
            values=(
                "裸组件对照",
                "水凝胶",
                "低温相变",
                "天空辐射",
                "相变+水凝胶",
                "三系统复合",
            ),
            state="readonly",
        ).pack(fill="x", pady=(3, 6), **pad)

        self._sidebar_label("样品编号").pack(fill="x", **pad)
        self.sample_var = tk.StringVar(
            value=f"PV-{datetime.now().strftime('%Y%m%d-%H%M')}"
        )
        tk.Entry(
            self.sidebar,
            textvariable=self.sample_var,
            relief="flat",
            bg="#F7FAFC",
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
        ).pack(fill="x", ipady=7, pady=(3, 7), **pad)

        self._sidebar_label("操作人员").pack(fill="x", **pad)
        self.operator_var = tk.StringVar(value="参赛团队")
        tk.Entry(
            self.sidebar,
            textvariable=self.operator_var,
            relief="flat",
            bg="#F7FAFC",
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
        ).pack(fill="x", ipady=7, pady=(3, 8), **pad)

        self._sidebar_label("串口").pack(fill="x", **pad)
        port_row = tk.Frame(self.sidebar, bg=COLORS["navy"])
        port_row.pack(fill="x", pady=(3, 6), **pad)
        self.port_var = tk.StringVar(value="")
        self.port_combo = ttk.Combobox(
            port_row,
            textvariable=self.port_var,
            state="disabled",
            width=13,
        )
        self.port_combo.pack(side="left", fill="x", expand=True)
        tk.Button(
            port_row,
            text="扫描",
            command=self._refresh_ports,
            bg=COLORS["navy_hover"],
            fg="white",
            activebackground="#356A99",
            activeforeground="white",
            relief="flat",
            cursor="hand2",
            padx=9,
        ).pack(side="left", padx=(6, 0))

        self._sidebar_label("采样间隔（秒）").pack(fill="x", **pad)
        self.interval_var = tk.StringVar(value="1.0")
        interval = ttk.Combobox(
            self.sidebar,
            textvariable=self.interval_var,
            values=("0.2", "0.5", "1.0", "2.0", "5.0"),
            state="readonly",
        )
        interval.pack(fill="x", pady=(3, 10), **pad)

        self.start_button = tk.Button(
            self.sidebar,
            text="开始实验",
            command=self.start_run,
            bg="#21A179",
            fg="white",
            activebackground="#19835F",
            activeforeground="white",
            relief="flat",
            cursor="hand2",
            font=("Microsoft YaHei UI", 11, "bold"),
        )
        self.start_button.pack(fill="x", ipady=7, pady=(0, 6), **pad)

        action_row = tk.Frame(self.sidebar, bg=COLORS["navy"])
        action_row.pack(fill="x", padx=20)
        self.pause_button = tk.Button(
            action_row,
            text="暂停",
            command=self.toggle_pause,
            state="disabled",
            bg=COLORS["navy_hover"],
            fg="white",
            activebackground="#356A99",
            activeforeground="white",
            relief="flat",
            cursor="hand2",
        )
        self.pause_button.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 4))
        self.stop_button = tk.Button(
            action_row,
            text="停止并记录",
            command=self.stop_run,
            state="disabled",
            bg="#B85346",
            fg="white",
            activebackground="#98443A",
            activeforeground="white",
            relief="flat",
            cursor="hand2",
        )
        self.stop_button.pack(side="left", fill="x", expand=True, ipady=7, padx=(4, 0))

        tk.Frame(self.sidebar, bg="#315374", height=1).pack(fill="x", padx=20, pady=10)
        self.run_state = tk.Label(
            self.sidebar,
            text="● 待机",
            bg=COLORS["navy"],
            fg="#A8BFD3",
            font=("Microsoft YaHei UI", 10, "bold"),
            anchor="w",
        )
        self.run_state.pack(fill="x", padx=20)
        self.run_detail = tk.Label(
            self.sidebar,
            text="尚未开始记录",
            bg=COLORS["navy"],
            fg="#8FA9C0",
            font=("Microsoft YaHei UI", 8),
            anchor="w",
            justify="left",
        )
        self.run_detail.pack(fill="x", padx=20, pady=(2, 7))
        utility_row = tk.Frame(self.sidebar, bg=COLORS["navy"])
        utility_row.pack(fill="x", padx=20, pady=(0, 6))
        tk.Button(
            utility_row,
            text="记录目录",
            command=self.open_records_dir,
            bg=COLORS["navy"],
            fg="#D8E5F1",
            activebackground=COLORS["navy_hover"],
            activeforeground="white",
            relief="flat",
            cursor="hand2",
            anchor="center",
        ).pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 3))
        tk.Button(
            utility_row,
            text="协议说明",
            command=self.show_protocol,
            bg=COLORS["navy"],
            fg="#D8E5F1",
            activebackground=COLORS["navy_hover"],
            activeforeground="white",
            relief="flat",
            cursor="hand2",
            anchor="center",
        ).pack(side="left", fill="x", expand=True, ipady=4, padx=(3, 0))

    def _build_content(self):
        title_row = tk.Frame(self.content, bg=COLORS["bg"])
        title_row.pack(fill="x", pady=(0, 10))
        tk.Label(
            title_row,
            text="实时监测",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("Microsoft YaHei UI", 15, "bold"),
        ).pack(side="left")
        self.status_label = tk.Label(
            title_row,
            text="待机",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("Microsoft YaHei UI", 10, "bold"),
        )
        self.status_label.pack(side="right")

        kpi_grid = tk.Frame(self.content, bg=COLORS["bg"])
        kpi_grid.pack(fill="x")
        for col in range(3):
            kpi_grid.grid_columnconfigure(col, weight=1, uniform="kpi")
        self.kpi_base = KpiCard(kpi_grid, "裸组件温度", "--", "°C", COLORS["orange"])
        self.kpi_test = KpiCard(kpi_grid, "复合组件温度", "--", "°C", COLORS["teal"])
        self.kpi_delta = KpiCard(kpi_grid, "实时温降", "--", "K", COLORS["blue"])
        self.kpi_gain = KpiCard(kpi_grid, "发电增益", "--", "%", COLORS["green"])
        self.kpi_irradiance = KpiCard(kpi_grid, "辐照度", "--", "W/m²", "#C99B22")
        self.kpi_water = KpiCard(kpi_grid, "剩余水量", "--", "g", "#7C4D9E")
        cards = (
            self.kpi_base,
            self.kpi_test,
            self.kpi_delta,
            self.kpi_gain,
            self.kpi_irradiance,
            self.kpi_water,
        )
        for idx, card in enumerate(cards):
            card.grid(
                row=idx // 3,
                column=idx % 3,
                sticky="nsew",
                padx=(0 if idx % 3 == 0 else 5, 0 if idx % 3 == 2 else 5),
                pady=(0 if idx < 3 else 6, 0),
            )

        chart_panel = tk.Frame(
            self.content,
            bg=COLORS["panel"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        chart_panel.pack(fill="both", expand=True, pady=(10, 8))
        notebook = ttk.Notebook(chart_panel)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self.temp_chart = TrendChart(
            notebook,
            title="组件温度趋势",
            unit="温度 / °C",
            colors=(COLORS["orange"], COLORS["teal"]),
        )
        self.power_chart = TrendChart(
            notebook,
            title="输出功率趋势",
            unit="功率 / W",
            colors=("#A66A00", "#2563A6"),
        )
        notebook.add(self.temp_chart, text="温度对比")
        notebook.add(self.power_chart, text="发电功率")

        bottom = tk.Frame(self.content, bg=COLORS["bg"])
        bottom.pack(fill="both", expand=False)
        bottom.grid_columnconfigure(0, weight=3)
        bottom.grid_columnconfigure(1, weight=2)

        table_panel = tk.Frame(
            bottom,
            bg=COLORS["panel"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        table_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tk.Label(
            table_panel,
            text="最近采样",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Microsoft YaHei UI", 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=12, pady=(9, 5))
        columns = ("time", "group", "irr", "base", "test", "delta", "gain")
        headings = ("时间", "实验组", "辐照", "裸组件", "复合组件", "温降", "增益")
        self.table = ttk.Treeview(
            table_panel,
            columns=columns,
            show="headings",
            height=4,
        )
        widths = (68, 88, 64, 68, 72, 58, 58)
        for column, heading, width in zip(columns, headings, widths):
            self.table.heading(column, text=heading)
            self.table.column(column, width=width, anchor="center")
        self.table.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        event_panel = tk.Frame(
            bottom,
            bg=COLORS["panel"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        event_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tk.Label(
            event_panel,
            text="运行记录与报警",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Microsoft YaHei UI", 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=12, pady=(9, 5))
        self.event_text = tk.Text(
            event_panel,
            height=4,
            wrap="word",
            relief="flat",
            bg="#F8FAFB",
            fg=COLORS["text"],
            font=("Microsoft YaHei UI", 9),
            padx=10,
            pady=8,
            state="disabled",
        )
        self.event_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _refresh_ports(self):
        ports = available_ports()
        self.port_combo.configure(values=ports)
        if ports and not self.port_var.get():
            self.port_var.set(ports[0])
        if self.source_var.get() == "串口硬件":
            self._log_event(
                f"扫描到串口：{', '.join(ports) if ports else '未发现可用串口'}"
            )

    def _on_source_change(self, _event=None):
        if self.running:
            self.source_var.set(self._last_source)
            messagebox.showwarning("运行中", "请先停止当前实验，再切换数据来源。")
            return
        self._last_source = self.source_var.get()
        hardware = self.source_var.get() == "串口硬件"
        self.port_combo.configure(state="readonly" if hardware else "disabled")
        self.mode_badge.configure(
            text="串口硬件" if hardware else "仿真数据",
            bg=COLORS["blue"] if hardware else COLORS["teal"],
        )

    def _current_elapsed(self) -> float:
        if not self.running:
            return 0.0
        if self.paused:
            return max(0.0, self.paused_at - self.start_monotonic - self.paused_total)
        return max(0.0, time.monotonic() - self.start_monotonic - self.paused_total)

    def start_run(self):
        if self.running:
            return
        experiment = self.experiment_var.get().strip()
        sample_name = self.sample_var.get().strip()
        if not sample_name:
            messagebox.showerror("信息不完整", "请填写样品编号。")
            return
        source_mode = self.source_var.get()
        if source_mode == "串口硬件" and not self.port_var.get():
            messagebox.showerror("串口未选择", "请选择串口，或切换到仿真演示模式。")
            return
        try:
            interval = max(0.2, float(self.interval_var.get()))
        except ValueError:
            interval = 1.0
            self.interval_var.set("1.0")

        self.elapsed_values.clear()
        self.base_temp_values.clear()
        self.test_temp_values.clear()
        self.base_power_values.clear()
        self.test_power_values.clear()
        self.table.delete(*self.table.get_children())
        self.sample_index = 0
        self.active_alarms.clear()
        self.last_sample = None
        self.paused = False
        self.paused_total = 0.0
        self.paused_at = 0.0
        self.start_monotonic = time.monotonic()
        self.running = True

        metadata = RunMetadata(
            experiment=experiment,
            operator=self.operator_var.get().strip() or "未填写",
            sample_name=sample_name,
            data_mode=source_mode,
            started_at=datetime.now().isoformat(timespec="seconds"),
            application_version=__version__,
        )
        try:
            path = self.recorder.start(metadata)
        except Exception as exc:
            self.running = False
            messagebox.showerror("记录文件创建失败", str(exc))
            return

        if source_mode == "串口硬件":
            self.serial_source = SerialSource(
                self.port_var.get(),
                baudrate=115200,
                timeout_s=1.0,
            )
            self.serial_source.start(experiment)
        else:
            self.serial_source = None
            self.generator = DemoGenerator(seed=int(time.time()))

        self.start_button.configure(state="disabled")
        self.pause_button.configure(state="normal", text="暂停")
        self.stop_button.configure(state="normal")
        self.source_combo.configure(state="disabled")
        self._set_status("运行中", COLORS["green"])
        self.run_state.configure(text="● 运行中", fg="#72DBAD")
        self.run_detail.configure(text=f"记录：{path.name[:30]}")
        self._log_event(
            f"开始实验：{experiment}；来源：{source_mode}；样品：{sample_name}。"
        )
        self._schedule_tick(max(0.2, interval))

    def _schedule_tick(self, interval: float):
        if self.tick_job:
            try:
                self.root.after_cancel(self.tick_job)
            except tk.TclError:
                pass
        self.tick_job = self.root.after(int(interval * 1000), lambda: self._tick(interval))

    def _tick(self, interval: float):
        self.tick_job = None
        if not self.running:
            return
        if not self.paused:
            if self.source_var.get() == "串口硬件":
                self._poll_serial()
            else:
                elapsed = self._current_elapsed()
                self._ingest(self.generator.next_sample(elapsed, self.experiment_var.get()))
        self._schedule_tick(interval)

    def _poll_serial(self):
        if not self.serial_source:
            return
        items = self.serial_source.poll()
        if not items:
            return
        errors = [item for item in items if isinstance(item, SerialError)]
        samples = [item for item in items if isinstance(item, Sample)]
        for error in errors:
            self._log_event(error.message, alarm=True)
        if samples:
            self._ingest(samples[-1])

    def _ingest(self, sample: Sample):
        self.last_sample = sample
        self.sample_index += 1
        try:
            self.recorder.append(sample)
        except Exception as exc:
            self._log_event(f"数据写入失败：{exc}", alarm=True)
        self.elapsed_values.append(sample.elapsed_s)
        self.base_temp_values.append(sample.base_temp_c)
        self.test_temp_values.append(sample.test_temp_c)
        self.base_power_values.append(sample.base_power_w)
        self.test_power_values.append(sample.test_power_w)
        for series in (
            self.elapsed_values,
            self.base_temp_values,
            self.test_temp_values,
            self.base_power_values,
            self.test_power_values,
        ):
            if len(series) > 240:
                del series[: len(series) - 240]

        self.temp_chart.set_data(
            self.elapsed_values,
            self.base_temp_values,
            self.test_temp_values,
        )
        self.power_chart.set_data(
            self.elapsed_values,
            self.base_power_values,
            self.test_power_values,
        )
        self.kpi_base.set(f"{sample.base_temp_c:.1f}")
        self.kpi_test.set(f"{sample.test_temp_c:.1f}")
        self.kpi_delta.set(f"{sample.temp_reduction_k:.2f}")
        self.kpi_gain.set(f"{sample.power_gain_pct:.2f}")
        self.kpi_irradiance.set(f"{sample.irradiance_w_m2:.0f}")
        self.kpi_water.set(f"{sample.water_remaining_g:.0f}")
        self.table.insert(
            "",
            0,
            values=(
                sample.timestamp[11:19],
                sample.experiment,
                f"{sample.irradiance_w_m2:.0f}",
                f"{sample.base_temp_c:.1f}",
                f"{sample.test_temp_c:.1f}",
                f"{sample.temp_reduction_k:.2f}",
                f"{sample.power_gain_pct:.1f}%",
            ),
        )
        children = self.table.get_children()
        for item in children[18:]:
            self.table.delete(item)
        self.run_detail.configure(text=f"已记录 {self.recorder.sample_count} 组数据")
        self._evaluate_alarms(sample)

    def _evaluate_alarms(self, sample: Sample):
        checks = {
            "高温报警": sample.test_temp_c > 70.0,
            "负温降报警": sample.temp_reduction_k < 0.0,
            "负发电增益报警": sample.power_gain_pct < -5.0,
        }
        for name, active in checks.items():
            if active and name not in self.active_alarms:
                self.active_alarms.add(name)
                self._log_event(
                    f"{name}：复合温度 {sample.test_temp_c:.1f} °C，"
                    f"温降 {sample.temp_reduction_k:.2f} K，"
                    f"增益 {sample.power_gain_pct:.2f}%。",
                    alarm=True,
                )
                self.recorder.add_alarm(name)
            if not active:
                self.active_alarms.discard(name)

    def toggle_pause(self):
        if not self.running:
            return
        if not self.paused:
            self.paused = True
            self.paused_at = time.monotonic()
            self.pause_button.configure(text="继续")
            self._set_status("已暂停", COLORS["orange"])
            self.run_state.configure(text="● 已暂停", fg="#F6C96B")
            self._log_event("实验已暂停，暂停期间不写入数据。")
        else:
            self.paused_total += time.monotonic() - self.paused_at
            self.paused = False
            self.pause_button.configure(text="暂停")
            self._set_status("运行中", COLORS["green"])
            self.run_state.configure(text="● 运行中", fg="#72DBAD")
            self._log_event("实验继续运行。")

    def stop_run(self):
        if not self.running:
            return
        self.running = False
        self.paused = False
        if self.tick_job:
            try:
                self.root.after_cancel(self.tick_job)
            except tk.TclError:
                pass
            self.tick_job = None
        if self.serial_source:
            self.serial_source.stop()
            self.serial_source = None
        summary = self.recorder.close()
        self.start_button.configure(state="normal")
        self.pause_button.configure(state="disabled", text="暂停")
        self.stop_button.configure(state="disabled")
        self.source_combo.configure(state="readonly")
        self._set_status("已停止", COLORS["muted"])
        self.run_state.configure(text="● 已停止", fg="#A8BFD3")
        self.run_detail.configure(text=f"本次记录 {summary.sample_count if summary else 0} 组")
        if self.summary_on_stop and summary:
            messagebox.showinfo(
                "实验记录完成",
                f"采样数量：{summary.sample_count}\n"
                f"平均温降：{summary.average_temp_reduction_k:.2f} K\n"
                f"最大温降：{summary.max_temp_reduction_k:.2f} K\n"
                f"平均发电增益：{summary.average_power_gain_pct:.2f}%\n\n"
                f"CSV：{self.recorder.csv_path}\n"
                f"摘要：{self.recorder.summary_path}",
            )

    def _set_status(self, text: str, color: str):
        self.status_label.configure(text=f"● {text}", fg=color)

    def _log_event(self, message: str, *, alarm: bool = False):
        if not hasattr(self, "event_text"):
            return
        stamp = datetime.now().strftime("%H:%M:%S")
        prefix = "报警" if alarm else "记录"
        self.event_text.configure(state="normal")
        self.event_text.insert("end", f"[{stamp}] {prefix}  {message}\n")
        if alarm:
            self.event_text.tag_add("alarm", "end-2l", "end-1c")
            self.event_text.tag_config("alarm", foreground=COLORS["red"])
        self.event_text.see("end")
        self.event_text.configure(state="disabled")

    def open_records_dir(self):
        self.records_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(self.records_dir)  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror("无法打开目录", str(exc))

    def show_protocol(self):
        messagebox.showinfo(
            "串口协议",
            "串口设置为115200 8N1，每行发送一个JSON对象，例如：\n\n"
            '{"irradiance":850,"t_ambient":30,"t_base":62.3,'
            '"t_test":52.1,"t_pcm":42.0,"t_gel":50.6,'
            '"rh":35,"wind":1.2,"v_base":30.8,"i_base":5.2,'
            '"v_test":30.9,"i_test":5.4,"water_g":400}\n\n'
            "功率未提供时，软件自动按电压×电流计算。完整字段见README。",
        )

    def on_close(self):
        if self.running:
            if not messagebox.askyesno("退出", "实验仍在运行，是否停止并退出？"):
                return
            self.summary_on_stop = False
            self.stop_run()
        else:
            self.recorder.close()
        self.root.destroy()

    def update_clock(self):
        self.clock_label.configure(text=datetime.now().strftime("%Y-%m-%d  %H:%M:%S"))
        self.root.after(1000, self.update_clock)
