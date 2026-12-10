from __future__ import annotations

import json
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any

from .model import Sample, sample_from_serial


def available_ports() -> list[str]:
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return [item.device for item in list_ports.comports()]


@dataclass(slots=True)
class SerialError:
    message: str


class SerialSource:
    """Threaded line-oriented JSON serial reader."""

    def __init__(self, port: str, baudrate: int = 115200, timeout_s: float = 1.0):
        self.port = port
        self.baudrate = baudrate
        self.timeout_s = timeout_s
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._queue: queue.Queue[Sample | SerialError] = queue.Queue()
        self._started_at = time.monotonic()
        self._experiment = ""

    def start(self, experiment: str) -> None:
        self._experiment = experiment
        self._started_at = time.monotonic()
        self._thread = threading.Thread(target=self._worker, name="serial-reader", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def poll(self) -> list[Sample | SerialError]:
        items: list[Sample | SerialError] = []
        while True:
            try:
                items.append(self._queue.get_nowait())
            except queue.Empty:
                return items

    def _worker(self) -> None:
        try:
            import serial
        except ImportError:
            self._queue.put(SerialError("缺少pyserial，请先安装requirements.txt"))
            return
        try:
            with serial.Serial(
                self.port,
                self.baudrate,
                timeout=self.timeout_s,
            ) as connection:
                connection.reset_input_buffer()
                while not self._stop.is_set():
                    raw = connection.readline()
                    if not raw:
                        continue
                    text = raw.decode("utf-8", errors="replace").strip("\r\n ")
                    if not text:
                        continue
                    try:
                        payload: dict[str, Any] = json.loads(text)
                        elapsed = time.monotonic() - self._started_at
                        sample = sample_from_serial(
                            payload,
                            experiment=self._experiment,
                            elapsed_s=elapsed,
                        )
                        self._queue.put(sample)
                    except Exception as exc:  # Continue reading after one bad packet.
                        self._queue.put(SerialError(f"数据帧解析失败：{exc}"))
        except Exception as exc:
            self._queue.put(SerialError(f"串口打开失败：{exc}"))
