# PAL 1080p 100p AVC 4:2:2 10-bit | PAL 1080p 100p in AVC 4:2:2 10-bit

[中文](#中文) · [English](#english)

## 中文

把 PAL XAVC S HD 100p 100M 从原厂 4:2:0 8-bit 提高到 AVC High 4:2:2 10-bit，并与 [pal-100p-readout](../pal-100p-readout) 的 12-bit ADC HQ 读出叠加。

### 实测表现

- `hd100pal422_v2` 把 100p 100M 录成 `yuv422p10le`（AVC High 4:2:2 level 5.1，97.3 Mb/s）。C0808 共 576 帧无错解码，帧间隔 10 ms，音画时长 5.760 s（注：该短片首尾近黑且中间偏虚，仅验证格式与封装，不代表持续运动表现）。
- 叠加 HQ 读出后，ISO 100 暗场时间噪声再降 26%（从 2.116 降至 1.566 个 10-bit 码值，C0808 对比 C0810）。
- ISO 100 2×2 灰阶卡对比（C0812 至 C0815，每格 `n=1` 段无重复，无误差范围）显示，同时开启 HQ 读出与 10-bit 编码（预设 D）后，暗部色块噪声比原厂（预设 A）降低 35% 至 37%，亮部降低 11%，所测 4 档亮度帧差 SNR 均有提升（高 ISO 未测）：

| Y 值 | A 原厂 | B 10-bit | C HQ 读出 | D HQ 读出 + 10-bit |
|---:|---:|---:|---:|---:|
| 96 | 10.04 | 13.14 | 12.01 | 16.77 |
| 160 | 24.37 | 28.98 | 27.31 | 33.96 |
| 256 | 44.06 | 49.74 | 47.47 | 54.10 |
| 400 | 78.10 | 84.66 | 79.20 | 88.33 |

60M 码率保持原厂 8-bit 编码不变。首版 `hd100pal422_v1`（改描述符 #66）保留作为对照记录，正式使用 `v2`（改描述符 #11 与 profile 51）。

### 构建产物

- 头文件在 [headers/](headers)，已编译库在 `libs/`（由 `tools/materialize.py --build` 本地生成），哈希清单在 [windows/hd100pins_v2.json](windows/hd100pins_v2.json)。
- [build.py](build.py) 生成头文件、编译库并跑完 7 项 Unicorn 仿真检查。在本目录执行 `python build.py v2` 即可重建 `v2`。

### 上机运行

相机设为 PAL、动态影像模式、XAVC S HD、100p、100M、代理关闭。四个预设位于 [windows/presets](windows/presets)，每次都在单一 USB 会话中同步配置传感器与编码器，支持任意顺序切换：

| 预设 | 读出 | 编码 | Windows 快捷方式 |
|---|---|---|---|
| A | 原厂 | 4:2:0 8-bit | `03-Stock.cmd` |
| B | 原厂 | 4:2:2 10-bit | `01-10bit.cmd` |
| C | HQ 读出 | 4:2:0 8-bit | `04-HQ-8bit-control.cmd` |
| D | HQ 读出 | 4:2:2 10-bit | `02-HQ-10bit.cmd` |

预设 A 撤销全部改动，`05-Check.cmd` 为只读状态检查。

```sh
python tools/deploy.py experiments/pal-100p-10bit/windows/presets/preset.py experiments/pal-100p-10bit/windows/presets/hd100pins_v2.json experiments/pal-100p-readout/windows/pins.json --kit <kit>
```

在工具包的 CT6 目录先运行 `python preset.py test --kit .`，再运行 `python preset.py D --kit .`。完整 2×2 对比拍摄流程见 [protocol-zh.md](windows/presets/protocol-zh.md)。

### 成片验证与分析

```sh
python experiments/pal-100p-10bit/verify.py C0808.MP4
python tools/clip/dark_window.py C0808.MP4 C0810.MP4
python experiments/pal-100p-10bit/windows/presets/analyze.py *.MP4
```

灰阶卡测量脚本和原始结果位于 [chart/](chart)，按日会话记录见 [log.zh.md](log.zh.md)。

### 下一步

- 按 A B C D D C B A 对称顺序跑一轮重复 2×2 实拍，补全误差范围。
- 实拍 30 至 60 秒高动态复杂运动场景，验证长时间 10-bit 录制余量。

## English

Upgrade PAL XAVC S HD 100p 100M from stock 4:2:0 8-bit to AVC High 4:2:2 10-bit, paired with the 12-bit ADC HQ readout from [pal-100p-readout](../pal-100p-readout).

### Measured results

- `hd100pal422_v2` records 100p 100M as `yuv422p10le` (AVC High 4:2:2 level 5.1, 97.3 Mb/s). Clip C0808 decoded all 576 frames with zero errors, 10 ms frame spacing, and synced 5.760 s audio and video (dark start/end and soft mid-clip focus; verifies format and container only, not sustained motion).
- Adding HQ readout cuts ISO 100 dark-frame temporal noise another 26%, from 2.116 down to 1.566 10-bit codes (C0808 vs C0810).
- In the ISO 100 2×2 gray-chart test (C0812 to C0815, `n=1` clip per cell, no error bars), HQ readout plus 10-bit (preset D) cuts shadow noise by 35 to 37% and highlight noise by 11% against stock (preset A), lifting frame-difference SNR across the four measured tones (higher ISOs untested):

| Y level | A stock | B 10-bit | C HQ readout | D HQ readout + 10-bit |
|---:|---:|---:|---:|---:|
| 96 | 10.04 | 13.14 | 12.01 | 16.77 |
| 160 | 24.37 | 28.98 | 27.31 | 33.96 |
| 256 | 44.06 | 49.74 | 47.47 | 54.10 |
| 400 | 78.10 | 84.66 | 79.20 | 88.33 |

The 60M bitrate keeps stock 8-bit encoding. The initial `v1` prototype (descriptor #66) stays archived for reference; use `v2` (descriptor #11 and profile 51).

### Builds

- Headers live in [headers/](headers), locally built libraries go to `libs/` (via `tools/materialize.py --build`), and SHA-256 pins live in [windows/hd100pins_v2.json](windows/hd100pins_v2.json).
- [build.py](build.py) writes the header, builds the libraries, and runs 7 Unicorn checks. Run `python build.py v2` from this folder to rebuild `v2`.

### Run it

Set the camera to PAL, movie mode, XAVC S HD, 100p, 100M, and proxy off. Four presets in [windows/presets](windows/presets) configure both sensor and encoder in one USB session so you can switch in any order:

| Preset | Readout | Encoding | Windows shortcut |
|---|---|---|---|
| A | stock | 4:2:0 8-bit | `03-Stock.cmd` |
| B | stock | 4:2:2 10-bit | `01-10bit.cmd` |
| C | HQ readout | 4:2:0 8-bit | `04-HQ-8bit-control.cmd` |
| D | HQ readout | 4:2:2 10-bit | `02-HQ-10bit.cmd` |

Preset A reverts both designs. `05-Check.cmd` runs a read-only check.

```sh
python tools/deploy.py experiments/pal-100p-10bit/windows/presets/preset.py experiments/pal-100p-10bit/windows/presets/hd100pins_v2.json experiments/pal-100p-readout/windows/pins.json --kit <kit>
```

From the kit's CT6 folder, run `python preset.py test --kit .`, then `python preset.py D --kit .`. See [protocol-zh.md](windows/presets/protocol-zh.md) for the 2×2 shooting protocol.

### Clip verification and analysis

```sh
python experiments/pal-100p-10bit/verify.py C0808.MP4
python tools/clip/dark_window.py C0808.MP4 C0810.MP4
python experiments/pal-100p-10bit/windows/presets/analyze.py *.MP4
```

Gray-chart scripts and results live in [chart/](chart), and dated session notes live in [log.zh.md](log.zh.md).

### Next steps

- Shoot a symmetric A B C D D C B A run for error bars.
- Record 30 to 60 s of complex high-motion scenes to test long-run thermal and encoder headroom.
