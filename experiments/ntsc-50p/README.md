# NTSC 机身解锁 50p 与 100p | 50p and 100p on an NTSC body

[中文](#中文) · [English](#english)

## 中文

探索在相机保持 NTSC 制式的前提下直接录制 25p、50p 和 100p，免去原厂切制式重启。菜单、后屏、HDMI 和开机流程均维持 NTSC。

### 当前进展

研究阶段。

| 设计 | 改动 | 实机进展 |
|---|---|---|
| `ntscpal_v1` | `appFw.so` 制式 getter 对全部调用者返回 PAL | 菜单切换为 25p、50p 和 100p，PAL 视频可直接回放，录制帧率待实测。 |
| `ntscmix_v1` | 仅选中 25p、50p 或 100p 时返回 PAL，同时展示双制式列表 | 双列表已显示，PAL 项受禁用检查灰显。 |
| `ntscmix_v2` | 在 v1 上过滤 29 处禁用检查 | 已写入，待记录实测成片。 |

关键待验证点在于 CP 会读取自己的制式字节来挑选 60 Hz 或 50 Hz 传感器时序。后续实拍需第一时间核对成片的 `avg_frame_rate` 和 RTMD 读出时间。

### 构建

头文件位于 [headers/](headers)，设计 JSON 位于 [designs/](designs)。本目录不提交编译后的 `.so` 文件，运行以下命令可本地逐字节构建与实机一致的库：

```sh
python tools/helper/build.py experiments/ntsc-50p/headers/expected_mp_ntscpal_v1.h --sencore
```

| 设计 | Level 18 | Level 19 | Level 20 |
|---|---|---|---|
| `ntscpal_v1` | `02e88dd8…` | `4524d9a1…` | `e0bfe36c…` |
| `ntscmix_v1` | `d8eb8330…` | `4e446572…` | `96da7353…` |
| `ntscmix_v2` | `bc2a2759…` | `50e4ed40…` | `3b92c79b…` |

Level 18 读取，19 写入，20 撤销。[windows/patch_kit_ntscpal.py](windows/patch_kit_ntscpal.py) 把 `ntscpal_v1` 注册进工具包的 `ct6_level1_run.py`，随后用 `ct6_level1_run.py --level 19 --design ntscpal_v1 --go --firmware-shown 6.02 --library-sha256 <level 19 哈希>` 写入，level 20 或冷启动撤销。

### 离线重建与仿真

在 `experiments/ntsc-50p` 目录使用仓库 `.venv` 运行：

- `scripts/gen_ntscpal.py`、`scripts/gen_ntscmix.py` 和 `scripts/gen_ntscmix2.py` 生成头文件和设计 JSON。
- `scripts/emu_ntscmix.py` 跑 144 个 getter 用例，`scripts/emu_ntscmix2.py` 跑 84 个禁用检查用例。
- [scripts/](scripts) 中其余工具为 `appFw.so` 和 `CPAPP-B.BIN` 的反汇编分析脚本。

### 研究文档

- [docs/findings.zh.md](docs/findings.zh.md) 记录制式 getter 的 58 个调用点、CP 切模式字段以及开机单次初始化路径。
- [docs/reboot-switch.zh.md](docs/reboot-switch.zh.md) 追踪 Sony 原厂切制式重启流程，作为备选路线。
- [docs/integer-fps.md](docs/integer-fps.md) 评估 6.02 固件原生整数 30/60/120 fps 的传感器时序与录像有理数可行性。

### 下一步

- 实测 `ntscpal_v1` 成片是原生 50.00p 还是 59.94p 标称 50p。
- 验证 59.94 Hz 显示链路接收 50 帧输入的表现。
- 定位切模式时写入 CP 制式字节的调用者（setter 位于 vtable 槽 +8，`0x89bace`）。

## English

Research track for recording PAL rates (25p, 50p, and 100p) while the camera stays in NTSC mode, keeping menus, rear screen, HDMI, and boot on NTSC without a region-switch reboot.

### Status

Research stage.

| Design | What it changes | Camera progress |
|---|---|---|
| `ntscpal_v1` | `appFw.so` region getter returns PAL for all callers | Menus switch to 25p, 50p, and 100p, and PAL clips play; recording cadence pending check. |
| `ntscmix_v1` | Getter returns PAL only when a 25p, 50p, or 100p format is selected | Both rate lists appear; PAL entries remain greyed out by disable checks. |
| `ntscmix_v2` | Adds filters on 29 disable checks to v1 | Applied on camera; clip check pending. |

The key open question is sensor clocking, because the CP picks 60 Hz or 50 Hz timing from its own region byte. Check `avg_frame_rate` and RTMD readout time on the first recorded clip.

### Builds

Headers live in [headers/](headers) and design JSONs live in [designs/](designs). Built `.so` libraries are not committed in this folder. Build byte-exact libraries locally with:

```sh
python tools/helper/build.py experiments/ntsc-50p/headers/expected_mp_ntscpal_v1.h --sencore
```

| Design | Level 18 | Level 19 | Level 20 |
|---|---|---|---|
| `ntscpal_v1` | `02e88dd8…` | `4524d9a1…` | `e0bfe36c…` |
| `ntscmix_v1` | `d8eb8330…` | `4e446572…` | `96da7353…` |
| `ntscmix_v2` | `bc2a2759…` | `50e4ed40…` | `3b92c79b…` |

Level 18 reads, 19 applies, and 20 undoes. [windows/patch_kit_ntscpal.py](windows/patch_kit_ntscpal.py) registers `ntscpal_v1` in the kit's `ct6_level1_run.py`. Apply with `ct6_level1_run.py --level 19 --design ntscpal_v1 --go --firmware-shown 6.02 --library-sha256 <level 19 hash>` and undo with level 20 or a cold boot.

### Rebuild and test offline

From `experiments/ntsc-50p` with the repository `.venv`:

- `scripts/gen_ntscpal.py`, `scripts/gen_ntscmix.py`, and `scripts/gen_ntscmix2.py` generate headers and design JSONs.
- `scripts/emu_ntscmix.py` runs 144 getter cases, and `scripts/emu_ntscmix2.py` runs 84 disable-check cases.
- Other scripts in [scripts/](scripts) assist with `appFw.so` and `CPAPP-B.BIN` disassembly.

### Research notes

- [docs/findings.zh.md](docs/findings.zh.md) covers the 58 callers of the region getter, CP mode-switch fields, and boot-only paths (in Chinese).
- [docs/reboot-switch.zh.md](docs/reboot-switch.zh.md) traces Sony's stock region switch with reboot as an alternative route (in Chinese).
- [docs/integer-fps.md](docs/integer-fps.md) evaluates sensor timing and rational frame-rate support for integer 30, 60, and 120 fps on firmware 6.02.

### Next steps

- Measure whether `ntscpal_v1` records true 50.00p from the sensor or 59.94p tagged as 50p.
- Confirm how the 59.94 Hz display path handles 50 fps input.
- Find the caller that writes the CP region byte at mode switch (setter at vtable slot +8, `0x89bace`).
