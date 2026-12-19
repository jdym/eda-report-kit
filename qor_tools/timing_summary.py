"""把 report_timing 的文本报告整理成一张可排序的 slack 表。

支持 Synopsys PrimeTime / Design Compiler 的默认 `report_timing` 文本格式。
零第三方依赖，Python 3.9+ 可直接运行。

典型用法::

    python timing_summary.py samples/report_timing.rpt --top 5
    python timing_summary.py reports/ --csv slack.csv --max
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

# 报告里各字段的行首形式（统一带 re.MULTILINE，按行匹配）
_RE_STARTPOINT = re.compile(r"^\s*Startpoint:\s*(\S+)", re.MULTILINE)
_RE_ENDPOINT = re.compile(r"^\s*Endpoint:\s*(\S+)", re.MULTILINE)
_RE_GROUP = re.compile(r"^\s*Path Group:\s*(\S+)", re.MULTILINE)
_RE_TYPE = re.compile(r"^\s*Path Type:\s*(\S+)", re.MULTILINE)
_RE_CLOCK = re.compile(r"clocked by\s+([^\s)]+)\s*\)")
_RE_SLACK = re.compile(r"^\s*slack\s*\((VIOLATED|MET)\)\s*(-?\d+(?:\.\d+)?)", re.MULTILINE)
_RE_ARRIVAL = re.compile(r"^\s*data arrival time\s+(-?\d+(?:\.\d+)?)\s*$", re.MULTILINE)
_RE_REQUIRED = re.compile(r"^\s*data required time\s+(-?\d+(?:\.\d+)?)\s*$", re.MULTILINE)

# 报告里 "Startpoint:" 行标志一条 path 的开始
_PATH_SPLIT = re.compile(r"(?m)^\s*Startpoint:")


@dataclass
class TimingPath:
    """一条时序路径的摘要。"""

    file: str
    path_group: str
    path_type: str
    slack: float | None
    status: str
    clock: str
    startpoint: str
    endpoint: str
    arrival: float | None
    required: float | None

    @property
    def violated(self) -> bool:
        return self.status.upper() == "VIOLATED"

    def to_row(self) -> dict[str, object]:
        data = asdict(self)
        data["violated"] = self.violated
        return data


def _first(pattern: re.Pattern[str], text: str) -> str:
    match = pattern.search(text)
    return match.group(1) if match else ""


def _first_float(pattern: re.Pattern[str], text: str) -> float | None:
    """取第一次出现的数值。

    report_timing 的末尾汇总会把 arrival 再以负值重复一遍（用于相减得 slack），
    所以这里必须取第一次出现的值，否则 arrival 会变成相反数。
    """
    match = pattern.search(text)
    return float(match.group(1)) if match else None


def _parse_block(block: str, source: str) -> TimingPath | None:
    """解析单条 path 的文本块；缺少端点信息的块直接丢弃。"""
    # 用 "Startpoint:" 分割后，块首就是 startpoint 名（标签已被切掉），
    # 兼容直接传入含标签的整段文本的情况。
    spin = _first(_RE_STARTPOINT, block)
    if not spin:
        head = block.strip().split()
        spin = head[0] if head else ""
    ep = _first(_RE_ENDPOINT, block)
    if not (spin and ep):
        return None

    slack_match = _RE_SLACK.search(block)
    slack = float(slack_match.group(2)) if slack_match else None
    status = slack_match.group(1) if slack_match else "UNKNOWN"

    return TimingPath(
        file=source,
        path_group=_first(_RE_GROUP, block) or "-",
        path_type=_first(_RE_TYPE, block) or "-",
        slack=slack,
        status=status,
        clock=_first(_RE_CLOCK, block) or "-",
        startpoint=spin,
        endpoint=ep,
        arrival=_first_float(_RE_ARRIVAL, block),
        required=_first_float(_RE_REQUIRED, block),
    )


def parse_report(text: str, source: str = "<memory>") -> list[TimingPath]:
    """从一个报告文本中解析出所有 path。"""
    blocks = _PATH_SPLIT.split(text)
    # blocks[0] 是第一个 Startpoint 之前的表头，跳过
    paths = [_parse_block(b, source) for b in blocks[1:]]
    return [p for p in paths if p is not None]


def collect_files(targets: list[str]) -> list[Path]:
    """把文件/目录参数展开成报告文件列表。"""
    exts = {".rpt", ".txt", ".timing", ".log", ""}
    files: list[Path] = []
    for raw in targets:
        path = Path(raw)
        if path.is_dir():
            for child in sorted(path.iterdir()):
                if child.is_file() and (child.suffix.lower() in exts or not child.suffix):
                    files.append(child)
        elif path.is_file():
            files.append(path)
        else:
            print(f"[warn] 跳过不存在的路径: {raw}", file=sys.stderr)
    return files


def format_table(paths: list[TimingPath], top: int) -> str:
    """对齐打印成表，slack 越小越靠前。"""
    headers = ("slack", "type", "group", "clock", "startpoint", "endpoint")
    rows = [
        (
            "n/a" if p.slack is None else f"{p.slack:.3f}",
            p.path_type,
            p.path_group,
            p.clock,
            p.startpoint,
            p.endpoint,
        )
        for p in paths[:top]
    ]
    widths = [len(h) for h in headers]
    for row in rows:
        widths = [max(w, len(cell)) for w, cell in zip(widths, row)]

    def line(cells: tuple[str, ...] | list[str]) -> str:
        return "  ".join(cell.ljust(w) for cell, w in zip(cells, widths)).rstrip()

    out = [line(headers), line(["-" * w for w in widths])]
    out.extend(line(row) for row in rows)
    return "\n".join(out)


def write_csv(paths: list[TimingPath], out_path: Path) -> None:
    columns = [f.name for f in fields(TimingPath)] + ["violated"]
    with out_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for p in paths:
            writer.writerow(p.to_row())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="汇总 report_timing 报告：提取每条 path 的 slack 并按最差排序"
    )
    parser.add_argument("targets", nargs="+", help="报告文件或目录（可多个）")
    parser.add_argument("--top", type=int, default=10, help="表格显示最差的前 N 条，默认 10")
    parser.add_argument("--csv", type=Path, help="同时导出 CSV 到指定路径")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--max", action="store_true", help="只看 setup(max) 路径")
    group.add_argument("--min", action="store_true", help="只看 hold(min) 路径")
    parser.add_argument(
        "--fail-on-violation",
        action="store_true",
        help="存在违例时以退出码 1 结束，便于接进回归脚本",
    )
    args = parser.parse_args(argv)

    files = collect_files(args.targets)
    if not files:
        print("[error] 没有找到可解析的报告文件", file=sys.stderr)
        return 2

    all_paths: list[TimingPath] = []
    for file in files:
        text = file.read_text(encoding="utf-8", errors="replace")
        all_paths.extend(parse_report(text, source=file.name))

    if not all_paths:
        print("[error] 报告里没有解析到任何 path，检查是否为 report_timing 的默认文本格式", file=sys.stderr)
        return 2

    if args.max:
        all_paths = [p for p in all_paths if p.path_type.lower() == "max"]
    elif args.min:
        all_paths = [p for p in all_paths if p.path_type.lower() == "min"]

    all_paths.sort(key=lambda p: (p.slack if p.slack is not None else float("inf")))

    violated = sum(1 for p in all_paths if p.violated)
    worst = all_paths[0].slack if all_paths else None
    print(f"报告文件 {len(files)} 个，路径 {len(all_paths)} 条，违例 {violated} 条，"
          f"最差 slack {('n/a' if worst is None else f'{worst:.3f}')}")
    print()
    print(format_table(all_paths, args.top))

    if args.csv:
        write_csv(all_paths, args.csv)
        print(f"\n已导出 CSV: {args.csv}")

    if args.fail_on_violation and violated:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())