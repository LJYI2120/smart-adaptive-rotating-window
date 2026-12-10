from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from monitor.logger import ExperimentLogger, RunMetadata
from monitor.model import CSV_FIELDS, sample_from_serial
from monitor.simulation import DemoGenerator


class SimulationTests(unittest.TestCase):
    def test_demo_is_positive_and_deterministic(self):
        first = DemoGenerator(seed=5).next_sample(60, "三系统复合")
        second = DemoGenerator(seed=5).next_sample(60, "三系统复合")
        self.assertGreater(first.temp_reduction_k, 0)
        self.assertGreater(first.test_power_w, first.base_power_w)
        self.assertAlmostEqual(first.base_temp_c, second.base_temp_c)
        self.assertAlmostEqual(first.test_temp_c, second.test_temp_c)


class ProtocolTests(unittest.TestCase):
    def test_alias_parsing_and_power_calculation(self):
        sample = sample_from_serial(
            {
                "g": 900,
                "t_amb": 28,
                "t_base": 61.2,
                "t_test": 52.1,
                "t_pcm": 41.0,
                "t_gel": 50.0,
                "rh": 34,
                "wind": 1.1,
                "v_base": 31.0,
                "i_base": 5.0,
                "v_test": 31.0,
                "i_test": 5.2,
            },
            experiment="三系统复合",
            elapsed_s=12,
        )
        self.assertEqual(sample.data_type, "HARDWARE")
        self.assertAlmostEqual(sample.base_power_w, 155.0)
        self.assertAlmostEqual(sample.test_power_w, 161.2)
        self.assertAlmostEqual(sample.temp_reduction_k, 9.1)


class LoggerTests(unittest.TestCase):
    def test_csv_and_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            logger = ExperimentLogger(Path(directory))
            metadata = RunMetadata(
                experiment="三系统复合",
                operator="测试",
                sample_name="sample-01",
                data_mode="仿真演示",
                started_at="2026-12-10T10:00:00",
                application_version="1.0.0",
            )
            path = logger.start(metadata)
            generator = DemoGenerator(seed=2)
            for index in range(4):
                logger.append(generator.next_sample(index, "三系统复合"))
            summary = logger.close()
            self.assertIsNotNone(summary)
            self.assertEqual(summary.sample_count, 4)
            self.assertTrue(path.exists())
            self.assertTrue(logger.summary_path.exists())
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(rows[0], CSV_FIELDS)
            self.assertEqual(len(rows), 5)
            payload = json.loads(logger.summary_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["sample_count"], 4)


if __name__ == "__main__":
    unittest.main()
