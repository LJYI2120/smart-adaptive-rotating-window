from __future__ import annotations

import math
import random
from datetime import datetime

from .model import Sample


class DemoGenerator:
    """Deterministic photovoltaic thermal-management demonstration."""

    def __init__(
        self,
        *,
        cycle_s: float = 180.0,
        peak_irradiance: float = 950.0,
        pv_area_m2: float = 1.0,
        seed: int | None = None,
    ):
        self.cycle_s = max(30.0, cycle_s)
        self.peak_irradiance = max(100.0, peak_irradiance)
        self.pv_area_m2 = max(0.05, pv_area_m2)
        self.random = random.Random(seed)
        self.base_voltage = 31.2
        self.base_current = 7.4

    def next_sample(self, elapsed_s: float, experiment: str) -> Sample:
        phase = 2.0 * math.pi * (elapsed_s % self.cycle_s) / self.cycle_s
        daylight = 0.5 - 0.5 * math.cos(phase)
        irradiance = 180.0 + (self.peak_irradiance - 180.0) * daylight
        ambient = 27.0 + 5.0 * daylight + self.random.uniform(-0.15, 0.15)
        base_temp = (
            ambient
            + 6.0
            + 0.054 * irradiance
            + 0.7 * math.sin(phase * 1.1)
            + self.random.uniform(-0.18, 0.18)
        )

        group_factor = {
            "裸组件对照": 0.0,
            "水凝胶": 0.60,
            "低温相变": 0.48,
            "天空辐射": 0.35,
            "相变+水凝胶": 0.82,
            "三系统复合": 1.00,
        }.get(experiment, 1.0)
        available_delta = 5.0 + 0.0048 * irradiance
        transient = 0.80 + 0.20 * min(1.0, elapsed_s / 25.0)
        reduction = group_factor * available_delta * transient
        test_temp = base_temp - reduction + self.random.uniform(-0.08, 0.08)
        pcm_temp = test_temp - (1.4 if group_factor > 0 else 0.0)
        gel_temp = test_temp - (0.7 if "水凝胶" in experiment or "三系统" in experiment else 0.0)

        base_v = max(20.0, self.base_voltage - 0.090 * (base_temp - 25.0))
        test_v = max(20.0, self.base_voltage - 0.090 * (test_temp - 25.0))
        base_i = max(0.0, self.base_current * irradiance / 1000.0)
        test_i = base_i * 1.005
        efficiency = 0.205 * (1.0 - 0.0035 * (test_temp - 25.0))
        base_power = irradiance * self.pv_area_m2 * efficiency * (
            1.0 - 0.0035 * (base_temp - test_temp)
        )
        test_power = irradiance * self.pv_area_m2 * efficiency
        water_remaining = max(0.0, 420.0 - 0.032 * elapsed_s * group_factor)

        return Sample(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            elapsed_s=elapsed_s,
            data_type="DEMO",
            experiment=experiment,
            irradiance_w_m2=irradiance,
            ambient_temp_c=ambient,
            base_temp_c=base_temp,
            test_temp_c=test_temp,
            pcm_temp_c=pcm_temp,
            gel_temp_c=gel_temp,
            relative_humidity_pct=36.0 + 8.0 * (1.0 - daylight),
            wind_speed_m_s=1.2 + 0.4 * math.sin(phase * 0.7),
            base_voltage_v=base_v,
            base_current_a=base_i,
            base_power_w=base_power,
            test_voltage_v=test_v,
            test_current_a=test_i,
            test_power_w=test_power,
            efficiency_pct=efficiency * 100.0,
            water_remaining_g=water_remaining,
            note="仿真数据，仅用于界面演示",
        )
