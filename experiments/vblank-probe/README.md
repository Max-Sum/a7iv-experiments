# IMX510 垂直消隐底线探测 | IMX510 V-blanking floor probe

[中文](#中文) · [English](#english)

## 中文

### 目标

保持 `HMAX * VMAX <= stock_H * stock_V` 以锁定外部 XVS 帧率，逐步压低 `VMAX`，实测 Sony A7 IV（IMX510，固件 6.02）在不同驱动模式和帧率下的最小干净垂直消隐底线，区分帧率影响、模式影响，以及底线是固定行数还是固定时间。

### 实测结果

完整测量表见 [DATA_SUMMARY.md](DATA_SUMMARY.md)，矩阵原始汇总见 [matrix_results.json](matrix_results.json)。

- 实测。24p 至 60p 取景的垂直消隐底线是固定行数，与帧率无关。`0x0880` 与 `0x08c0` 底线同为 `VMAX 2063`，`0x0b21` 与 `0x08c1` 同为 `2650`，`0x0b20` 为 `1396`，`0x0bc0` 为 `1398`，`0x5002` 为 `2216`。
- 实测。三条 CP 时序硬规则触发重启或黑屏。`HMAX * VMAX` 超过原厂值哪怕 0.07% 即重启；`rec+0x0cc` 小于快门对应 256 MHz 计数时 `SHS` 钳位为 `c2 - 2` 输出全黑画面；`e6 + e8 >= e4` 时立即重启。
- 实测。按 200p 720p 的 5000 µs 帧周期计算，11-bit 3×3（`0x0ae0` 或 `r01=25`，`HMAX 352`）可容纳 `VMAX 1022`（余量超过 200 行），12-bit 3×3（`0x0ae1`，`HMAX 484`）上限为 `VMAX 743`（约 190p）。

### 判定标准

每个 `VMAX` 测试点同时检查三项，任一不通过即判 `FAIL` 并立即恢复原厂。

- 通过 PTP/IP 抓取取景 JPEG，检查 `mae`、`max_row`、`chroma`、`col_jump` 和 `std`。
- 用 `cpmem t 1500 0x11d05d0` 测量实际 VD 频率，确认不发生静默降半帧或钳位。
- 读取 `0x012ba690` 处的 SLVS-EC 误码计数，要求 `rx0` 与 `rx1` 增量均为 0。

### 运行与恢复

所有写入仅修改 CP RAM，不刷写闪存。脚本在 `finally` 块中自动恢复原厂驱动记录，断电冷启动也可完全恢复。脚本复用 [hmax-probe](../hmax-probe) 中的 `cpmem`、`hp.sh`、`probe_hmax.py` 和 `sweep.py`。

相机设为 NTSC 制式和视频档，并通过 `CAM_HOST` 指定相机 SSH 地址：

```sh
# 单模式探测（相机已处于目标模式，例如 XAVC S 4K 30p 对应 0x0880）
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/vblank-probe/tools/probe_vblank.py 0x0880 --step 40

# 跑完整模式与帧率矩阵（自动切换相机菜单设置）
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/vblank-probe/tools/run_matrix.py

# 只跑指定标签（可用标签：0880_30p 08c0_24p 0b21_60p 08c1_24p 0b20_60p 0bc0_24p 0ae0_120p 0ae1_120p）
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/vblank-probe/tools/run_matrix.py --only 0880_30p 08c0_24p 0b21_60p
```

原始抓拍 JPEG 与每轮 JSON 输出保存在本地 `captures/` 目录，该目录已由 `.gitignore` 忽略。

## English

### Goal

Hold `HMAX * VMAX <= stock_H * stock_V` so external XVS frame rate stays locked, step `VMAX` downward, and measure the minimum clean vertical blanking floor on the Sony A7 IV (IMX510, firmware 6.02) across drive modes and frame rates.

### Measured results

See [DATA_SUMMARY.md](DATA_SUMMARY.md) for the full tables and [matrix_results.json](matrix_results.json) for the matrix dataset.

- Measured. For 24p to 60p live view, the V-blanking floor is a fixed line count independent of frame rate. `0x0880` and `0x08c0` hold clean to `VMAX 2063`, `0x0b21` and `0x08c1` to `2650`, `0x0b20` to `1396`, `0x0bc0` to `1398`, and `0x5002` to `2216`.
- Measured. Three CP timing rules cause reboot or blackout when violated. Exceeding stock `HMAX * VMAX` by 0.07% reboots the camera. Setting `rec+0x0cc` below the shutter period in 256 MHz ticks clamps `SHS` to `c2 - 2` and outputs black frames. Reaching `e6 + e8 >= e4` reboots immediately.
- Measured. For a 5000 µs 200p 720p frame, 11-bit 3×3 (`0x0ae0` or `r01=25` at `HMAX 352`) allows `VMAX 1022` with over 200 lines of margin, while 12-bit 3×3 (`0x0ae1` at `HMAX 484`) caps at `VMAX 743` (about 190p).

### Pass criteria

Every `VMAX` test point must pass three checks. Any failure restores stock bytes immediately.

- PTP/IP live-view JPEG passes `mae`, `max_row`, `chroma`, `col_jump`, and `std` bounds.
- `cpmem t 1500 0x11d05d0` confirms actual VD frequency matches reference cadence with no silent halving or clamping.
- SLVS-EC error counters at `0x012ba690` report `drx0 == 0` and `drx1 == 0`.

### Run and undo

All patches modify CP RAM only. The script restores the stock record in `finally:`, and a cold boot restores stock state. The scripts reuse `cpmem`, `hp.sh`, `probe_hmax.py`, and `sweep.py` from [hmax-probe](../hmax-probe).

Set the camera to NTSC and movie mode, then pass SSH credentials via `CAM_HOST`:

```sh
# Single mode probe (camera already in target mode, for example XAVC S 4K 30p -> 0x0880)
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/vblank-probe/tools/probe_vblank.py 0x0880 --step 40

# Full mode and frame-rate matrix (switches camera movie settings automatically)
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/vblank-probe/tools/run_matrix.py

# Subset of matrix tags (valid tags: 0880_30p 08c0_24p 0b21_60p 08c1_24p 0b20_60p 0bc0_24p 0ae0_120p 0ae1_120p)
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/vblank-probe/tools/run_matrix.py --only 0880_30p 08c0_24p 0b21_60p
```

Raw captured JPEGs and per-run JSON logs write to the gitignored `captures/` folder.
