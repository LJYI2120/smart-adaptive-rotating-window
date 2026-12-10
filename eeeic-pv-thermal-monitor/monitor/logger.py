from __future__ import annotations

import csv
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .model import CSV_FIELDS, Sample


def safe_filename(value: str, fallback: str = "experiment") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", value).strip(" ._")
    return cleaned[:80] or fallback


@dataclass(slots=True)
class RunMetadata:
    experiment: str
    operator: str
    sample_name: str
    data_mode: str
    started_at: str
    application_version: str


@dataclass(slots=True)
class RunSummary:
    metadata: RunMetadata
    ended_at: str
    sample_count: int
    duration_s: float
    average_base_temp_c: float
    average_test_temp_c: float
    average_temp_reduction_k: float
    max_temp_reduction_k: float
    average_power_gain_pct: float
    final_water_remaining_g: float
    alarms: list[str] = field(default_factory=list)


class ExperimentLogger:
    def __init__(self, records_root: Path):
        self.records_root = records_root
        self.records_root.mkdir(parents=True, exist_ok=True)
        self.csv_path: Path | None = None
        self.summary_path: Path | None = None
        self.metadata: RunMetadata | None = None
        self._handle = None
        self._writer: csv.writer | None = None
        self._rows: list[Sample] = []
        self._alarms: list[str] = []

    @property
    def sample_count(self) -> int:
        return len(self._rows)

    def start(self, metadata: RunMetadata) -> Path:
        self.close()
        self.metadata = metadata
        self._rows.clear()
        self._alarms.clear()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = safe_filename(metadata.sample_name, "PV-experiment")
        self.csv_path = self.records_root / f"{timestamp}_{name}.csv"
        self.summary_path = self.records_root / f"{timestamp}_{name}.summary.json"
        self._handle = self.csv_path.open("w", newline="", encoding="utf-8-sig")
        self._writer = csv.writer(self._handle)
        self._writer.writerow(CSV_FIELDS)
        self._handle.flush()
        return self.csv_path

    def append(self, sample: Sample) -> None:
        if self._writer is None or self._handle is None:
            raise RuntimeError("ExperimentLogger has not been started")
        self._rows.append(sample)
        self._writer.writerow(sample.csv_row())
        self._handle.flush()

    def add_alarm(self, message: str) -> None:
        if message not in self._alarms:
            self._alarms.append(message)

    def close(self) -> RunSummary | None:
        if not self._rows or not self.metadata or self.csv_path is None:
            self._close_handle()
            return None
        self._close_handle()
        temperatures = [row.temp_reduction_k for row in self._rows]
        summary = RunSummary(
            metadata=self.metadata,
            ended_at=datetime.now().isoformat(timespec="seconds"),
            sample_count=len(self._rows),
            duration_s=self._rows[-1].elapsed_s - self._rows[0].elapsed_s,
            average_base_temp_c=sum(row.base_temp_c for row in self._rows) / len(self._rows),
            average_test_temp_c=sum(row.test_temp_c for row in self._rows) / len(self._rows),
            average_temp_reduction_k=sum(temperatures) / len(temperatures),
            max_temp_reduction_k=max(temperatures),
            average_power_gain_pct=sum(row.power_gain_pct for row in self._rows)
            / len(self._rows),
            final_water_remaining_g=self._rows[-1].water_remaining_g,
            alarms=self._alarms,
        )
        if self.summary_path:
            self.summary_path.write_text(
                json.dumps(asdict(summary), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        self._rows.clear()
        return summary

    def _close_handle(self) -> None:
        if self._handle is not None:
            self._handle.flush()
            self._handle.close()
        self._handle = None
        self._writer = None


def default_records_dir() -> Path:
    import sys

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "records"
    return Path(__file__).resolve().parents[1] / "records"
