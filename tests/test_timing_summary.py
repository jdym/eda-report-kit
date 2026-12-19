"""timing_summary 的单元测试：python -m unittest discover -s tests -v"""

from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qor_tools.timing_summary import (  # noqa: E402
    collect_files,
    format_table,
    main,
    parse_report,
    write_csv,
)

SAMPLE = ROOT / "samples" / "report_timing.rpt"


class ParseReportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = SAMPLE.read_text(encoding="utf-8")
        self.paths = parse_report(self.text, source=SAMPLE.name)

    def test_path_count(self) -> None:
        self.assertEqual(len(self.paths), 3)

    def test_worst_path_fields(self) -> None:
        worst = min(self.paths, key=lambda p: p.slack)
        self.assertAlmostEqual(worst.slack, -0.61)
        self.assertEqual(worst.path_type, "max")
        self.assertEqual(worst.path_group, "clk")
        self.assertEqual(worst.clock, "clk")
        self.assertEqual(worst.startpoint, "u_core/u_a_reg[3]")
        self.assertEqual(worst.endpoint, "u_core/u_b_reg[7]")
        self.assertTrue(worst.violated)

    def test_arrival_is_not_negated(self) -> None:
        """汇总段会把 arrival 以负值重复，解析必须取第一次出现的正数。"""
        worst = min(self.paths, key=lambda p: p.slack)
        self.assertAlmostEqual(worst.arrival, 1.06)
        self.assertAlmostEqual(worst.required, 0.45)

    def test_hold_path(self) -> None:
        hold = [p for p in self.paths if p.path_type == "min"]
        self.assertEqual(len(hold), 1)
        self.assertAlmostEqual(hold[0].slack, 0.07)

    def test_empty_text(self) -> None:
        self.assertEqual(parse_report("nothing here"), [])


class OutputTest(unittest.TestCase):
    def setUp(self) -> None:
        self.paths = parse_report(SAMPLE.read_text(encoding="utf-8"), source=SAMPLE.name)
        self.paths.sort(key=lambda p: p.slack)

    def test_csv_columns_and_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "slack.csv"
            write_csv(self.paths, out)
            with out.open(encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 3)
        self.assertIn("slack", rows[0])
        self.assertIn("violated", rows[0])
        self.assertEqual(rows[0]["violated"], "True")

    def test_table_respects_top(self) -> None:
        table = format_table(self.paths, top=2)
        self.assertIn("slack", table)
        self.assertEqual(len(table.splitlines()), 4)  # 表头 + 分隔线 + 2 行

    def test_cli_exit_codes(self) -> None:
        self.assertEqual(main([str(SAMPLE), "--top", "1"]), 0)
        self.assertEqual(main([str(SAMPLE), "--fail-on-violation"]), 1)
        self.assertEqual(main([str(SAMPLE), "--min"]), 0)

    def test_collect_files_from_dir(self) -> None:
        files = collect_files([str(SAMPLE.parent)])
        self.assertTrue(any(f.name == "report_timing.rpt" for f in files))


if __name__ == "__main__":
    unittest.main()