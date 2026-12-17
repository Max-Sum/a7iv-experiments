# IMX510 HMAX 极限与模式探测 | IMX510 HMAX floor and mode probe

[中文](#中文) · [English](#english)

## 中文

### 目标

通过纯 CP RAM 补丁，实测 Sony A7 IV（IMX510，固件 6.02）在不同驱动模式、ADC 位深和读出宽度下的最小干净行周期（`HMAX`），并扫描 `reg 0x0001` 模式目录。

### 实测结果

完整数据表见 [DATA_SUMMARY.md](DATA_SUMMARY.md)，交互曲线见 [hmax_curves.html](hmax_curves.html)、[cmos_wcurve_chart.html](cmos_wcurve_chart.html) 与 [cmos_design_chart.html](cmos_design_chart.html)。

- 实测。12-bit 1×1 与 3×3 模式（`0x0880`、`0x08c0`、`0x0b20`、`0x0bc0`）最小干净 `HMAX` 为 483（6.7083 µs）。
- 实测。11-bit S35、2×2 与 3×3 模式（`0x0821`、`0x0b21`、`0x5002`、`0x5020`）最小干净 `HMAX` 为 351（4.8750 µs）。
- 实测。11-bit 全宽 7008 px（`0x0880` 配 `r01=3` 或 `17`）在 `HMAX 440`（6.1111 µs）下全宽干净，继续压低 `HMAX` 后干净宽度线性下降至 `HMAX 352` 时的 5482 px。
- 实测。10-bit 全宽 7008 px（`0x0880` 配 `r01=4`、`rec+0x40=3`）最小干净 `HMAX` 为 401（5.5694 µs），10-bit S35（`0x0821` 配 `r01=22`）为 350（4.8611 µs）。

### 工具与脚本

- [tools/cpmem.c](tools/cpmem.c) 与 [tools/hp.sh](tools/hp.sh) 部署在相机端 `/tmp_wbshd/`，用于读写 CP RAM 和测量 VD 频率。
- [tools/probe_hmax.py](tools/probe_hmax.py)、[tools/sweep.py](tools/sweep.py) 和 [tools/sonylv.py](tools/sonylv.py) 通过 SSH 与 PTP/IP 抓取取景 JPEG 并执行二分探测。
- [tools/probe_r01.py](tools/probe_r01.py)、[tools/probe_r17_r20.py](tools/probe_r17_r20.py)、[tools/probe_slvsec.py](tools/probe_slvsec.py) 和 `tools/probe_10b*.py` 用于扫描 `reg 0x0001`、SLVS-EC 误码和 10-bit 时序。
- [tools/run_all.py](tools/run_all.py)、[tools/run_width.py](tools/run_width.py)、[tools/run_7008_11b.py](tools/run_7008_11b.py) 和 [tools/run_2x2_12b.py](tools/run_2x2_12b.py) 为批量探测入口。

### 构建与运行

所有写入仅修改 CP RAM，不刷写闪存。脚本在 `finally` 块中恢复原厂驱动记录，断电冷启动也可完全恢复。

相机需设为 NTSC 制式、视频档并开启 SSH。先用仓库 `.venv` 中的 `ziglang` 交叉编译 `cpmem`：

```sh
.venv/bin/python -m ziglang cc -target aarch64-linux-gnu -O2 \
	experiments/hmax-probe/tools/cpmem.c \
	-Lfirmware -lsencore -Wl,--allow-shlib-undefined \
	-o experiments/hmax-probe/tools/cpmem

CAM_HOST=service@<camera-ip> .venv/bin/python experiments/hmax-probe/tools/probe_hmax.py --help
```

原始抓拍 JPEG 与每轮 JSON 输出保存在本地 `captures/` 目录，该目录已由 `.gitignore` 忽略。

## English

### Goal

Measure the minimum clean line period (`HMAX`) and map the `reg 0x0001` mode table on the Sony A7 IV (IMX510, firmware 6.02) across drive modes, ADC bit depths, and readout widths using CP RAM-only patches.

### Measured results

See [DATA_SUMMARY.md](DATA_SUMMARY.md) for full tables and [hmax_curves.html](hmax_curves.html), [cmos_wcurve_chart.html](cmos_wcurve_chart.html), and [cmos_design_chart.html](cmos_design_chart.html) for interactive plots.

- Measured. 12-bit 1×1 and 3×3 modes (`0x0880`, `0x08c0`, `0x0b20`, `0x0bc0`) reach a minimum clean `HMAX` of 483 (6.7083 µs).
- Measured. 11-bit S35, 2×2, and 3×3 modes (`0x0821`, `0x0b21`, `0x5002`, `0x5020`) reach a minimum clean `HMAX` of 351 (4.8750 µs).
- Measured. 11-bit full-width 7008 px (`0x0880` with `r01=3` or `17`) stays clean across all 7008 px at `HMAX 440` (6.1111 µs), then drops linearly to 5482 px at `HMAX 352`.
- Measured. 10-bit full-width 7008 px (`0x0880` with `r01=4`, `rec+0x40=3`) reaches `HMAX 401` (5.5694 µs), and 10-bit S35 (`0x0821` with `r01=22`) reaches `HMAX 350` (4.8611 µs).

### Tools and scripts

- [tools/cpmem.c](tools/cpmem.c) and [tools/hp.sh](tools/hp.sh) run on the camera under `/tmp_wbshd/` to read and write CP RAM and sample VD frequency.
- [tools/probe_hmax.py](tools/probe_hmax.py), [tools/sweep.py](tools/sweep.py), and [tools/sonylv.py](tools/sonylv.py) capture live-view JPEGs over SSH and PTP/IP and binary-search `HMAX`.
- [tools/probe_r01.py](tools/probe_r01.py), [tools/probe_r17_r20.py](tools/probe_r17_r20.py), [tools/probe_slvsec.py](tools/probe_slvsec.py), and `tools/probe_10b*.py` probe `reg 0x0001`, SLVS-EC counters, and 10-bit timing.
- [tools/run_all.py](tools/run_all.py), [tools/run_width.py](tools/run_width.py), [tools/run_7008_11b.py](tools/run_7008_11b.py), and [tools/run_2x2_12b.py](tools/run_2x2_12b.py) drive batch sweeps.

### Build and run

All writes touch CP RAM only. Each script restores the stock drive record in `finally:`, and a cold boot restores stock state.

Set the camera to NTSC and movie mode with SSH enabled. Cross-compile `cpmem` using `ziglang` from the repository `.venv`:

```sh
.venv/bin/python -m ziglang cc -target aarch64-linux-gnu -O2 \
	experiments/hmax-probe/tools/cpmem.c \
	-Lfirmware -lsencore -Wl,--allow-shlib-undefined \
	-o experiments/hmax-probe/tools/cpmem

CAM_HOST=service@<camera-ip> .venv/bin/python experiments/hmax-probe/tools/probe_hmax.py --help
```

Raw captured JPEGs and per-run JSON logs write to the gitignored `captures/` folder.
