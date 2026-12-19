# eda-report-kit

> 把 `report_timing` 的文本报告压成一张按 slack 排序的表 + CSV，替代手工 grep 和 Excel 拼表。

![ci](https://github.com/jdym/eda-report-kit/actions/workflows/ci.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.9%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)
![deps](https://img.shields.io/badge/dependencies-none-brightgreen)

## 它解决什么问题

回归里 50 个 case，每个都开一遍 `report_timing` 找 worst slack、确认有没有 hold 违例，半小时起步，而且漏看的概率不低。
这个脚本把一批报告一次性解析成表，最差的排最前，违例条数直接打印，还能导出 CSV 交给 pandas 或 Excel 做趋势对比。

## 快速开始

```bash
git clone https://github.com/jdym/eda-report-kit.git
cd eda-report-kit
python qor_tools/timing_summary.py samples/report_timing.rpt --top 5
```

实际输出（本仓库示例报告的真实运行结果）：

```
报告文件 1 个，路径 3 条，违例 1 条，最差 slack -0.610

slack   type  group  clock  startpoint         endpoint
------  ----  -----  -----  -----------------  -----------------
-0.610  max   clk    clk    u_core/u_a_reg[3]  u_core/u_b_reg[7]
0.070   min   clk    clk    u_core/u_e_reg[0]  u_core/u_f_reg[4]
0.250   max   clk    clk    u_core/u_c_reg[1]  u_core/u_d_reg[2]
```

## 用法

| 参数 | 说明 | 默认 |
| --- | --- | --- |
| `targets` | 报告文件或目录，可传多个 | 必填 |
| `--top N` | 表格显示最差的前 N 条 | 10 |
| `--max` / `--min` | 只看 setup(max) / hold(min) | 全部 |
| `--csv PATH` | 导出 CSV | 不导出 |
| `--fail-on-violation` | 有违例时退出码 1 | 关 |

接到回归脚本里：

```bash
python qor_tools/timing_summary.py run_*/timing.rpt --max --fail-on-violation --csv qor.csv
if [ $? -ne 0 ]; then echo "有 setup 违例"; fi
```

CSV 列：`file, path_group, path_type, slack, status, clock, startpoint, endpoint, arrival, required, violated`。

## 目录结构

```
eda-report-kit/
├── qor_tools/
│   ├── __init__.py
│   └── timing_summary.py   # 解析 + 报表 + CSV
├── samples/
│   └── report_timing.rpt   # 虚构示例（含 1 条 setup 违例、1 条 hold 路径）
├── tests/
│   └── test_timing_summary.py
└── .github/workflows/ci.yml
```

## 测试

```bash
python -m unittest discover -s tests -v
```

9 个用例，覆盖：路径条数、最差路径字段、arrival 不被汇总段的负值污染、hold 路径识别、CSV 列、表格行数、CLI 退出码、目录展开。

## 已知限制

- 只支持 `report_timing` 的**默认文本格式**；改过 `-format`、或用 `-significant_digits` 以外格式的报告可能解析不到
- 一个文件里有多个 `scenario` 时按出现顺序处理，不合并同名路径
- `-derate` 之后的逐段增量不做归一化，只取 slack 与 arrival/required 原始值
- 不支持 PrimeTime 的 `report_timing -slack_lesser_than` 之外的自定义列

## 数据说明

`samples/` 下的报告是**虚构示例**（模块名 `demo_top` / `u_core` 均为占位），不含任何真实项目、工艺节点、单位库或公司信息。

## License

MIT