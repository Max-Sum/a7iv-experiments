# PAL 1080p 100p 2×2 合并读出 | PAL 1080p 100p with 2×2 binned readout

[中文](#中文) · [English](#english)

## 中文

将 PAL 1080p 100p（驱动模式 `0xae0`）从原厂 3×3 跳行读出改到传感器的 2×2 合并读出（模式 `0x5004` 第 10 列或模式 `0x5002` 第 2 列）。

### 实机与仿真结果

| 设计 | 方案 | 状态 |
|---|---|---|
| `ae0bin2c_v1` | 第 10 列（`0x5004`）传感器表加原厂图像记录 `0xbfa518` | 实机可录（C0828），但左侧 480 列全黑。证明接收器 `0x18 f4` 是行延迟而非水平裁切。 |
| `ae0bin2w_v1` | 第 2 列（`0x5002`）3504×1746 加新建 3000 字节图像记录 | 实机切 100p 时花屏挂死并重启回原厂（50p 正常）。 |
| `ae0bin2w_v2` | 第 2 列 3504×1190（421 Mpx/s，降吞吐诊断版）加新图像记录 | 实机同样重启（C0831 退回原厂）。排除单纯单条带像素吞吐超限。 |
| `ae0bin2ws_v1` | 第 2 列 `v2` 传感器表加原厂图像记录 `0xbfa518` | 实机无重启录制 100p `yuv422p10le`（C0832，48 帧，偏品红，取 3528 行左侧 2338 px）。证明传感器侧工作正常，重启来自新 3000 字节图像记录。 |
| `ae0bin2wa_v1` | 仅写入新图像记录 `+0x400` 之前的 170 个字（二分上段） | 离线仿真 6/6 通过，待实机二分。 |
| `ae0bin2wb_v1` | 仅写入新图像记录 `+0x400` 起的 258 个字（二分下段） | 离线仿真 6/6 通过，待实机二分。 |

完整实机日志见 [log.md](log.md)。

### 底层依据（仿真与反汇编）

- 模式 `0x5004` 使用寄存器矩阵第 10 列（居中 2304×1536），模式 `0x5002` 使用第 2 列（全幅 3504×2336），两者均为 2×2 合并、ADC 代码 11、HMAX 356。
- 2×2 模式的接收行宽为 3528（`0x5002` 为 `6+6+3504+6+6`，`0x5004` 为 `590+22+2304+22+590`），水平裁切由 CP 图像记录完成。
- HD 100p 前端通过 `0x255988` 选取单条图像记录 `0xbfa518`（2340 缩到 1920）。

### 构建与离线测试

- [scripts/gen.py](scripts/gen.py) 生成 `ae0bin2c_v1`（25 个表位点与 44 字节存储记录）。
- [scripts/gen2.py](scripts/gen2.py) 配合 [scripts/sgc.py](scripts/sgc.py) 生成全宽 `ae0bin2w_v1`、`ae0bin2w_v2`、`ae0bin2ws_v1`、`ae0bin2wa_v1` 和 `ae0bin2wb_v1`。
- `python tools/helper/build.py experiments/pal-100p-bin2/headers/<头文件> --stub --out experiments/pal-100p-bin2/libs` 重建全部 18 个库（每个设计含 level 5、6、8）。
- [scripts/test_l5.py](scripts/test_l5.py) 和 [scripts/test_l5w.py](scripts/test_l5w.py) 在 Unicorn 中各运行 6 项检查，均已注册进 [tools/selftest.py](../../tools/selftest.py)。

### 上机运行

相机冷启动后设为 PAL、动态影像、XAVC S HD、100p、100M、代理关闭、APS-C 关闭。从工具包 CT6 目录运行 [windows/bin2.py](windows/bin2.py)（哈希清单见 [windows/bin2pins.json](windows/bin2pins.json)，只读探针见 [windows/bin2probe.py](windows/bin2probe.py)）。`python bin2.py S` 或冷启动恢复原厂。不要与 HQ 读出预设叠加，两者改同一批位点。

### 下一步

- 在实机上运行二分版本 `ae0bin2wa_v1` 与 `ae0bin2wb_v1`，定位触发重启的具体图像记录字段。
- 修复图像记录后验证全宽 2×2 100p 的色彩、e518 与摩尔纹。

## English

Route PAL 1080p 100p (drive mode `0xae0`) from stock 3×3 skipping to the sensor's 2×2 binned readout (mode `0x5004` column 10 or mode `0x5002` column 2).

### Camera and emulation results

| Design | Configuration | Status |
|---|---|---|
| `ae0bin2c_v1` | Column 10 (`0x5004`) tables with stock image record `0xbfa518` | Records on camera (C0828), with the left 480 columns black. Proves receiver `0x18 f4` delays the line rather than cropping horizontally. |
| `ae0bin2w_v1` | Column 2 (`0x5002`) 3504×1746 with a new 3000-byte image record | 50p records normally. Switching to 100p garbles the screen and reboots to stock. |
| `ae0bin2w_v2` | Column 2 3504×1190 (421 Mpx/s throughput diagnostic) with new image record | Also reboots on camera (C0831 fell back to stock). Rules out one-stripe throughput alone. |
| `ae0bin2ws_v1` | Column 2 `v2` sensor tables with stock image record `0xbfa518` | Records 100p `yuv422p10le` without rebooting (C0832, 48 frames, magenta tint, left 2338 px of the 3528 line). Proves the sensor side works and isolates the reboot to the new 3000-byte image record. |
| `ae0bin2wa_v1` | Lower bisect half of the new image record (170 words below `+0x400`) | Passes 6/6 in Unicorn. Pending camera test. |
| `ae0bin2wb_v1` | Upper bisect half of the new image record (258 words from `+0x400`) | Passes 6/6 in Unicorn. Pending camera test. |

Full session notes live in [log.md](log.md).

### Basis (emulated and read)

- Mode `0x5004` uses register-matrix column 10 (centered 2304×1536) and mode `0x5002` uses column 2 (full-width 3504×2336). Both use 2×2 binning, ADC code 11, and HMAX 356.
- Both 2×2 modes output a 3528-pixel receiver line (`6+6+3504+6+6` on `0x5002`, `590+22+2304+22+590` on `0x5004`). Horizontal cropping happens in the CP image record.
- The HD 100p front end selects image record `0xbfa518` (2340 to 1920) through selector `0x255988`.

### Builds and offline tests

- [scripts/gen.py](scripts/gen.py) generates `ae0bin2c_v1` (25 table sites and 44 stored-record bytes).
- [scripts/gen2.py](scripts/gen2.py) and [scripts/sgc.py](scripts/sgc.py) generate `ae0bin2w_v1`, `ae0bin2w_v2`, `ae0bin2ws_v1`, `ae0bin2wa_v1`, and `ae0bin2wb_v1`.
- Rebuild any of the 18 committed libraries (levels 5, 6, and 8 per design) with `python tools/helper/build.py experiments/pal-100p-bin2/headers/<header> --stub --out experiments/pal-100p-bin2/libs`.
- [scripts/test_l5.py](scripts/test_l5.py) and [scripts/test_l5w.py](scripts/test_l5w.py) run 6 Unicorn checks each and are registered in [tools/selftest.py](../../tools/selftest.py).

### Run it

Cold boot the camera and set PAL, movie mode, XAVC S HD, 100p, 100M, proxy off, and APS-C off. Run [windows/bin2.py](windows/bin2.py) from the kit's CT6 folder (pins in [windows/bin2pins.json](windows/bin2pins.json), read-only probe in [windows/bin2probe.py](windows/bin2probe.py)). Revert with `python bin2.py S` or a cold boot. Do not stack on the HQ readout presets, because both patch the same sites.

### Next steps

- Run bisect builds `ae0bin2wa_v1` and `ae0bin2wb_v1` on camera to isolate which image-record words cause the reboot.
- Verify color, `e518`, and moiré on full-width 2×2 100p once the image record loads cleanly.
