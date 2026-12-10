from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any


CSV_FIELDS = [
    "timestamp",
    "elapsed_s",
    "data_type",
    "experiment",
    "irradiance_w_m2",
    "ambient_temp_c",
    "base_temp_c",
    "test_temp_c",
    "temp_reduction_k",
    "pcm_temp_c",
    "gel_temp_c",
    "relative_humidity_pct",
    "wind_speed_m_s",
    "base_voltage_v",
    "base_current_a",
    "base_power_w",
    "test_voltage_v",
    "test_current_a",
    "test_power_w",
    "power_gain_pct",
    "efficiency_pct",
    "water_remaining_g",
    "note",
]


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _first(payload: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in payload and payload[key] not in ("", None):
            return payload[key]
    return default


@dataclass(slots=True)
class Sample:
    timestamp: str
    elapsed_s: float
    data_type: str
    experiment: str
    irradiance_w_m2: float
    ambient_temp_c: float
    base_temp_c: float
    test_temp_c: float
    pcm_temp_c: float
    gel_temp_c: float
    relative_humidity_pct: float
    wind_speed_m_s: float
    base_voltage_v: float
    base_current_a: float
    base_power_w: float
    test_voltage_v: float
    test_current_a: float
    test_power_w: float
    efficiency_pct: float
    water_remaining_g: float
    note: str = ""

    @property
    def temp_reduction_k(self) -> float:
        return self.base_temp_c - self.test_temp_c

    @property
    def power_gain_pct(self) -> float:
        if self.base_power_w <= 0:
            return 0.0
        return (self.test_power_w - self.base_power_w) / self.base_power_w * 100.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["temp_reduction_k"] = self.temp_reduction_k
        data["power_gain_pct"] = self.power_gain_pct
        return data

    def csv_row(self) -> list[str]:
        data = self.to_dict()
        return [str(data[field]) for field in CSV_FIELDS]


def sample_from_serial(
    payload: dict[str, Any],
    *,
    experiment: str,
    elapsed_s: float,
) -> Sample:
    """Normalize a hardware JSON packet from the documented serial protocol."""
    base_voltage = _num(_first(payload, "base_voltage_v", "v_base", default=0.0))
    base_current = _num(_first(payload, "base_current_a", "i_base", default=0.0))
    test_voltage = _num(_first(payload, "test_voltage_v", "v_test", default=0.0))
    test_current = _num(_first(payload, "test_current_a", "i_test", default=0.0))
    base_power = _num(
        _first(
            payload,
            "base_power_w",
            "p_base",
            default=base_voltage * base_current,
        )
    )
    test_power = _num(
        _first(
            payload,
            "test_power_w",
            "p_test",
            default=test_voltage * test_current,
        )
    )
    if base_power <= 0 and base_voltage > 0 and base_current > 0:
        base_power = base_voltage * base_current
    if test_power <= 0 and test_voltage > 0 and test_current > 0:
        test_power = test_voltage * test_current

    timestamp = str(_first(payload, "timestamp", default="")) or datetime.now().isoformat(
        timespec="seconds"
    )
    return Sample(
        timestamp=timestamp,
        elapsed_s=_num(
            _first(payload, "elapsed_s", "elapsed", default=elapsed_s), elapsed_s
        ),
        data_type="HARDWARE",
        experiment=str(_first(payload, "experiment", default=experiment)),
        irradiance_w_m2=_num(
            _first(payload, "irradiance_w_m2", "irradiance", "g", default=0.0)
        ),
        ambient_temp_c=_num(
            _first(payload, "ambient_temp_c", "t_ambient", "t_amb", default=0.0)
        ),
        base_temp_c=_num(_first(payload, "base_temp_c", "t_base", default=0.0)),
        test_temp_c=_num(_first(payload, "test_temp_c", "t_test", default=0.0)),
        pcm_temp_c=_num(_first(payload, "pcm_temp_c", "t_pcm", default=0.0)),
        gel_temp_c=_num(_first(payload, "gel_temp_c", "t_gel", default=0.0)),
        relative_humidity_pct=_num(
            _first(payload, "relative_humidity_pct", "rh", "humidity", default=0.0)
        ),
        wind_speed_m_s=_num(
            _first(payload, "wind_speed_m_s", "wind", "wind_speed", default=0.0)
        ),
        base_voltage_v=base_voltage,
        base_current_a=base_current,
        base_power_w=base_power,
        test_voltage_v=test_voltage,
        test_current_a=test_current,
        test_power_w=test_power,
        efficiency_pct=_num(
            _first(payload, "efficiency_pct", "efficiency", default=0.0)
        ),
        water_remaining_g=_num(
            _first(payload, "water_remaining_g", "water_g", default=0.0)
        ),
        note=str(_first(payload, "note", default="")),
    )
