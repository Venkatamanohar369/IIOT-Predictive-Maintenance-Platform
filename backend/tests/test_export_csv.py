"""Tests for deterministic healthy-to-fault CSV telemetry export."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from backend.scripts.export_sample_csv import export_telemetry_csv
from simulator.models import FaultType


class TestExportSampleCsv(unittest.TestCase):
    def test_exports_warmup_and_fault_rows_with_health_drop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.csv"
            count = export_telemetry_csv(
                output_path=out,
                node_id="line-1/motor-2",
                fault_type=FaultType.MISALIGNMENT,
                severity=0.9,
                warmup_ticks=6,
                fault_ticks=14,
                seed=2026,
            )
            self.assertEqual(count, 20)
            self.assertTrue(out.is_file())

            with out.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))

            self.assertEqual(len(rows), 20)
            self.assertEqual(rows[0]["fault_mode"], "healthy")
            self.assertEqual(rows[6]["fault_mode"], "misalignment")
            self.assertGreater(float(rows[5]["health_score"]), 70.0)
            self.assertLess(float(rows[-1]["health_score"]), 70.0)

    def test_unknown_node_id_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bad.csv"
            with self.assertRaises(ValueError):
                export_telemetry_csv(output_path=out, node_id="line-99/motor-1")


if __name__ == "__main__":
    unittest.main()
