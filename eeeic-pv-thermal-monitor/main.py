from __future__ import annotations

import argparse
import json
import sys
import tkinter as tk
from pathlib import Path

from monitor import __version__
from monitor.app import MonitorApp
from monitor.logger import default_records_dir
from monitor.model import sample_from_serial
from monitor.serial_source import available_ports
from monitor.simulation import DemoGenerator


def run_smoke_test() -> int:
    generator = DemoGenerator(seed=7)
    samples = [generator.next_sample(index * 2.0, "三系统复合") for index in range(8)]
    if not all(sample.temp_reduction_k > 0 for sample in samples):
        raise RuntimeError("Simulation temperature reduction is not positive")
    if not all(sample.test_power_w > sample.base_power_w for sample in samples):
        raise RuntimeError("Simulation power gain is not positive")
    parsed = sample_from_serial(
        {
            "irradiance": 900,
            "t_ambient": 30,
            "t_base": 62,
            "t_test": 52,
            "v_base": 31,
            "i_base": 5,
            "v_test": 31,
            "i_test": 5.25,
        },
        experiment="三系统复合",
        elapsed_s=3,
    )
    result = {
        "version": __version__,
        "demo_samples": len(samples),
        "last_demo_sample": samples[-1].to_dict(),
        "serial_parse": parsed.to_dict(),
        "ports": available_ports(),
        "records_dir": str(default_records_dir()),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PV passive thermal-management monitor")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Validate simulation and serial parsing without opening the GUI",
    )
    args = parser.parse_args(argv)
    if args.smoke_test:
        return run_smoke_test()

    root = tk.Tk()
    app = MonitorApp(root)
    app.update_clock()
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
