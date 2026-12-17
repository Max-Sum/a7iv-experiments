# PAL 1080p 100p 12-bit 读出（HQ 读出） | PAL 1080p 100p 12-bit ADC readout (HQ readout)

[中文](#中文) · [English](#english)

## 中文

把 PAL 1080p 100p 的传感器读出切到寄存器矩阵第 8 列（3×3 模式 `0xb20` 所用的 12-bit 类型 ADC 列），简称 HQ 读出。实拍暗场时间噪声下降 18%，列固定图案噪声下降 65%，同亮度场景 SNR 提升 15% 至 30%。

### 实测对比

三脚架同参数实测（ISO 100，固定快门与光圈），原厂为 C0777 与 C0778，HQ 读出为 C0779 与 C0780：

| 指标 | 原厂 | HQ 读出 |
|---|---:|---:|
| 黑电平（8-bit Y） | 16.2 | 16.3 |
| 暗场时间噪声 | 0.740 | 0.610 |
| 列固定图案噪声 | 0.023 | 0.008 |
| RTMD 读出时间 `e518` | 6503 µs | 8925 µs |

在相同输出亮度下，场景时间噪声降低 17% 至 23%，SNR 提高 15% 至 30%，中间调亮 5% 至 10%。手持成片 C0771 与 C0772 实测 100.00p 零丢帧。与 10-bit 编码叠加后的 2×2 实测见 [pal-100p-10bit](../pal-100p-10bit)。

### 构建产物

`ae0c8pal_v1` 将驱动模式 `0xae0` 迁至第 8 列，并沿用 `0xae1` 的 PAL 时序行（HMAX 489，VMAX 1472，100.03p），共改动 6 个表位点和 52 字节存储记录。

- 设计 JSON 在 [designs/ae0c8pal_v1.spec.json](designs/ae0c8pal_v1.spec.json)，头文件在 [headers/expected_sites_ae0c8pal_v1.h.spec.json](headers/expected_sites_ae0c8pal_v1.h.spec.json)。
- 已编译库在 `libs/`（level 5 写入、level 6 撤销、level 8 读取），哈希清单在 [windows/pins.json](windows/pins.json)。
- 运行 `python tools/helper/build.py experiments/pal-100p-readout/headers/expected_sites_ae0c8pal_v1.h --stub` 即可逐字节重建。

### 上机运行

相机设为 PAL、动态影像模式、XAVC S HD、100p、100M、代理关闭。直接使用 [pal-100p-10bit](../pal-100p-10bit) 的预设 C（单独开启 HQ 读出）或预设 D（HQ 读出加 10-bit），预设 A 或冷启动恢复原厂。

### 分析与证据

- [analysis/](analysis) 包含 C0771 和 C0772 的 RTMD 解析脚本与报告。
- [windows/build_drv100p_read.py](windows/build_drv100p_read.py) 构建只读的 level 7 诊断库 `drv100p_read_v1`，用于读出高速模式的存储记录。
- [tools/clip/dark_window.py](../../tools/clip/dark_window.py) 用于复现暗场噪声测量。

### 下一步

- 查明中间调亮度提升 5% 至 10% 的具体增益或黑电平偏移来源。

## English

Route PAL 1080p 100p readout through sensor register-matrix column 8 (the 12-bit-type ADC column used by 3×3 mode `0xb20`), called HQ readout here. Tripod tests cut dark temporal noise by 18%, cut column fixed-pattern noise by 65%, and raise equal-luma scene SNR by 15 to 30%.

### Measured comparison

Tripod A/B at ISO 100 with locked shutter and iris, comparing stock (C0777, C0778) against HQ readout (C0779, C0780):

| Measure | Stock | HQ readout |
|---|---:|---:|
| Black level (8-bit Y) | 16.2 | 16.3 |
| Dark temporal noise | 0.740 | 0.610 |
| Column fixed-pattern noise | 0.023 | 0.008 |
| RTMD readout time `e518` | 6503 µs | 8925 µs |

At equal output luma, scene temporal noise drops 17 to 23%, SNR rises 15 to 30%, and mid-tones come out 5 to 10% brighter. Handheld clips C0771 and C0772 hold 100.00p with zero dropped frames. For the combined 10-bit 2×2 test, see [pal-100p-10bit](../pal-100p-10bit).

### Builds

`ae0c8pal_v1` moves drive mode `0xae0` to column 8 with the PAL timing row of `0xae1` (HMAX 489, VMAX 1472, 100.03p), patching 6 table sites and 52 bytes of the stored record.

- Design JSON lives at [designs/ae0c8pal_v1.spec.json](designs/ae0c8pal_v1.spec.json), and the header lives at [headers/expected_sites_ae0c8pal_v1.h.spec.json](headers/expected_sites_ae0c8pal_v1.h.spec.json).
- Built libraries live in `libs/` (level 5 apply, level 6 undo, level 8 read), pinned in [windows/pins.json](windows/pins.json).
- Rebuild byte for byte with `python tools/helper/build.py experiments/pal-100p-readout/headers/expected_sites_ae0c8pal_v1.h --stub`.

### Run it

Set the camera to PAL, movie mode, XAVC S HD, 100p, 100M, and proxy off. Use preset C (HQ readout alone) or preset D (HQ readout plus 10-bit) from [pal-100p-10bit](../pal-100p-10bit). Revert with preset A or a cold boot.

### Evidence and tools

- [analysis/](analysis) holds the RTMD parsers and reports for C0771 and C0772.
- [windows/build_drv100p_read.py](windows/build_drv100p_read.py) builds the read-only level 7 diagnostic helper `drv100p_read_v1`.
- [tools/clip/dark_window.py](../../tools/clip/dark_window.py) reproduces the dark-noise measurements.

### Next steps

- Identify the gain or black-level offset behind the 5 to 10% mid-tone lift.
