# NTSC 机身 29.97p 开放画幅 | Open gate at 29.97p on NTSC

[中文](#中文) · [English](#english)

## 中文

将 A7 IV 的全高 3:2 开放画幅带到 NTSC 29.97p。本实验基于 Arcane Lantern 的 23.98p 与 25p 工具包，补齐驱动模式 `0x880` 的 NTSC 60 Hz 时序记录和 14 组 29.97p 编码描述符，并用 FX2 宽度模型拟合 4992×3328 和 5376×3584 的缩放几何。

### 实机结果

| 尺寸 | 编码与码率 | 实机结果 |
|---|---|---|
| 3840×2560 | AVC 4:2:2 10-bit 140 Mb/s、AVC 4:2:0 8-bit 100 Mb/s | 10-bit 14 min 4.8 s（C0789，25,320 帧）零错误无冻结帧；C0833（11.5 s）、C0834（12.0 s）通过 |
| 4992×3328 | AVC 4:2:2 10-bit 300 Mb/s、AVC 4:2:0 8-bit 300 Mb/s | 短片 C0791（7.0 s）、C0835（24.5 s）、C0836（10.0 s）零错误无冻结帧，长录未测 |
| 5184×3456 | AVC 4:2:0 8-bit 300 Mb/s | 短片 C0841（6.5 s，195 帧）通过，需在 CP `0x44718a` 和 `0x4471a6` 补 2 字节以启用非等宽 4 条带，长录未测 |
| 5376×3584 | AVC | 仅实机写入与 RAM 读回通过（0 录片，运动与画质未测） |
| 5760×3840 | AVC 8-bit 或 10-bit | 原厂 `upm.ko` `MOVIE_03` 锁定 `AVB_HALF` 与 `pcie_i Gen1` 时必重复帧（C0784 `passed=false`）；需 CFW 0.1.5 解除后方可通过短片测试，见 [og-7k30p](../og-7k30p) |

29.97p 下开放画幅读出占 2382 行，每帧余 78 行，所有 29.97p 成片的 RTMD 读出时间 `e518` 均为 31,683 µs。在当前相机设置下，原厂 6.02 的 XAVC HS 4K 菜单只提供 60p，因此 HEVC 29.97p 尚未上机测试。

### 补丁栈与构建

每个尺寸在一次 USB 会话中依次写入五层设计：

1. `dmmwb4688_v1`（level 13）扩展 raw 缓冲区。
2. 传感器（level 5），3840×2560 用 `ogsq880ntsc_v1`，其余尺寸用 `og<尺寸>n880ntsc_v1`，携带模式 `0x880` 的 NTSC 存储记录。
3. 缩放与输出（level 16），3840×2560 用工具包的 `outsz2560_v1`，其余尺寸用 `og<尺寸>cp_v1`。
4. 编码器（level 19），`ogfile2560_hs_s_30_v1` 或 `ogfile<尺寸>_30_v1`，在 25p 设计上补齐 14 个 29.97p 描述符。`ogfile4992_30_r140_v1` 额外为 4992 的三档原厂低码率行增加 140 Mb/s 中间档位。
5. `lcdfill_v2` 和 `lcdcycle_v7` 配置后屏显示。

| [windows/](windows) 运行脚本 | 尺寸 | 哈希清单 |
|---|---|---|
| `run4k.py` | 3840×2560 | `og30pins.json` |
| `run_isolation_B.py` | 4992×3328 | `og4992pins.json` |
| `run_isolation_C.py` | 5376×3584 | `og5376pins.json` |
| `run57.py`、`retest57.py` | 5760×3840 | `og57pins.json` |
| `run_isolation_A.py` | 5760 前端，3840×2560 输出 | `og30pins.json`、`og57pins.json` |
| `run51.py`、`switch51.py` | 5120 探索栈 | `og51pins.json` |

目录结构为 [headers/](headers)、[libs/](libs)、[designs/](designs)、[windows/](windows)（含 5248 和 `si57` 预备哈希清单）、[scripts/](scripts)、[emu/](emu) 和 [evidence/](evidence)。

### 上机运行

相机设为 NTSC、动态影像模式、XAVC S 4K、30p、100M 或更高、全画幅、代理关闭。切换不同开放画幅尺寸前先冷启动。

```sh
python tools/deploy.py experiments/og-30p/windows/run4k.py experiments/og-30p/windows/og30pins.json --kit <kit>
```

在工具包的 CT6 目录先运行 `python run4k.py test`，再运行 `python run4k.py apply`。用 `python run4k.py read` 读回传感器状态。用 [tools/undo](../../tools/undo) 的 `clear_og` 或冷启动撤销。

用成片质检脚本验证录下的视频：

```sh
python tools/clip/verify_take.py C0789.MP4 --width 3840 --seconds 60
```

### 离线重建与测试

在 `experiments/og-30p` 目录使用仓库 `.venv` 运行：

- `scripts/gen30.py` 从工具包的 25p 设计生成 29.97p 编码器设计。`scripts/gen4992rate.py` 生成 140 Mb/s 中间档位编码器设计 `ogfile4992_30_r140_v1`。
- `scripts/fit4992.py` 用 FX2 宽度模型拟合 9 组参考设计。`scripts/gen4992.py` 和 `scripts/gen5376.py` 生成传感器、缩放与编码器设计。
- `scripts/test_geometry.py` 复现 5 组未参与拟合的更大尺寸设计。`scripts/check4992.py <宽度>` 检查几何不变量。
- `emu/test_l5.py`、`emu/test_l19.py`、`emu/test_isolation.py`、`emu/test51.py` 和 `emu/test_switch51.py` 在 Unicorn 模型上验证已编译库。
- `scripts/pack*.py` 把运行脚本和库打包为 Windows 传输包。

### 下一步

- 在 4992×3328 录制一段原厂低码率档位（如 60M）成片，确认双档位码率行为。
- 补测 4992×3328 和 5376×3584 的 15 至 30 分钟长录。
- 在具备 XAVC HS 30p 菜单项的设置下实测 HEVC 29.97p 开放画幅。

完整按日会话记录见 [log.md](log.md)。

## English

Bring full-height 3:2 open gate recording to NTSC 29.97p on the Sony A7 IV. Starting from Arcane Lantern's 23.98p and 25p kit, this track adds the NTSC 60 Hz drive record for mode `0x880`, 14 matching 29.97p encoder descriptors, and fitted scaler geometry for 4992×3328 and 5376×3584.

### Verified on camera

| Size | Codec and bitrate | Camera result |
|---|---|---|
| 3840×2560 | AVC 4:2:2 10-bit 140 Mb/s, AVC 4:2:0 8-bit 100 Mb/s | 14 min 4.8 s 10-bit clip (C0789, 25,320 frames) with 0 errors and 0 holds; C0833 (11.5 s) and C0834 (12.0 s) pass |
| 4992×3328 | AVC 4:2:2 10-bit 300 Mb/s, AVC 4:2:0 8-bit 300 Mb/s | Short clips C0791 (7.0 s), C0835 (24.5 s), and C0836 (10.0 s) pass with 0 errors and 0 holds; endurance untested |
| 5184×3456 | AVC 4:2:0 8-bit 300 Mb/s | Short clip C0841 (6.5 s, 195 frames) passes with a 2-byte CP patch at `0x44718a` and `0x4471a6` for unequal 4-stripe output; endurance untested |
| 5376×3584 | AVC | RAM apply and read-back verified only (0 clips recorded; motion unverified) |
| 5760×3840 | AVC 8-bit or 10-bit | Repeats frames under stock `upm.ko` `MOVIE_03` (`AVB_HALF` and `pcie_i Gen1`, e.g., C0784 `passed=false`); requires CFW 0.1.5 unlocks in [og-7k30p](../og-7k30p) |

Open gate readout uses 2382 lines per frame, leaving 78 spare lines at 29.97p. Every 29.97p clip reports RTMD readout time `e518` equal to 31,683 µs. Stock firmware 6.02 offered only 60p under XAVC HS 4K in the test settings, so HEVC 29.97p remains untested.

### Patch stack and builds

Each size applies five layers in one USB session:

1. `dmmwb4688_v1` (level 13) expands the raw buffer.
2. Sensor (level 5) applies `ogsq880ntsc_v1` for 3840×2560 or `og<size>n880ntsc_v1`, carrying the NTSC stored record of mode `0x880`.
3. Scaler and output (level 16) applies `outsz2560_v1` from the kit or `og<size>cp_v1`.
4. Encoder (level 19) applies `ogfile2560_hs_s_30_v1` or `ogfile<size>_30_v1`, adding 14 29.97p descriptors. `ogfile4992_30_r140_v1` adds a 140 Mb/s middle tier to three lower stock 29.97p rows.
5. `lcdfill_v2` and `lcdcycle_v7` configure the rear screen.

| Runner in [windows/](windows) | Size | Pins |
|---|---|---|
| `run4k.py` | 3840×2560 | `og30pins.json` |
| `run_isolation_B.py` | 4992×3328 | `og4992pins.json` |
| `run_isolation_C.py` | 5376×3584 | `og5376pins.json` |
| `run57.py`, `retest57.py` | 5760×3840 | `og57pins.json` |
| `run_isolation_A.py` | 5760 front end, 3840×2560 output | `og30pins.json`, `og57pins.json` |
| `run51.py`, `switch51.py` | 5120 exploration stack | `og51pins.json` |

Files sit in [headers/](headers), [libs/](libs), [designs/](designs), [windows/](windows) (including staging pins for 5248 and `si57`), [scripts/](scripts), [emu/](emu), and [evidence/](evidence).

### Run it

Set the camera to NTSC, movie mode, XAVC S 4K, 30p, 100M or higher, full frame, and proxy off. Cold boot before switching open gate sizes.

```sh
python tools/deploy.py experiments/og-30p/windows/run4k.py experiments/og-30p/windows/og30pins.json --kit <kit>
```

From the kit's CT6 folder, run `python run4k.py test`, then `python run4k.py apply`. Use `python run4k.py read` to verify sensor state. Revert with `clear_og` in [tools/undo](../../tools/undo) or a cold boot.

Verify recorded clips with:

```sh
python tools/clip/verify_take.py C0789.MP4 --width 3840 --seconds 60
```

### Rebuild and test offline

From `experiments/og-30p` with the repository `.venv`:

- `scripts/gen30.py` derives the 29.97p encoder designs from the kit's 25p designs. `scripts/gen4992rate.py` builds the 140 Mb/s middle-tier design `ogfile4992_30_r140_v1`.
- `scripts/fit4992.py` fits scaler geometry to nine reference designs with the FX2 width model. `scripts/gen4992.py` and `scripts/gen5376.py` generate the sensor, scaler, and encoder designs.
- `scripts/test_geometry.py` reproduces five held-out larger designs. `scripts/check4992.py <width>` checks geometry invariants.
- `emu/test_l5.py`, `emu/test_l19.py`, `emu/test_isolation.py`, `emu/test51.py`, and `emu/test_switch51.py` test the built libraries in Unicorn.
- `scripts/pack*.py` bundles runners and libraries for Windows.

### Next steps

- Record one 4992×3328 clip on a lower stock bitrate row (such as 60M) to confirm two-tier bitrate control.
- Run 15- and 30-minute endurance tests at 4992×3328 and 5376×3584.
- Test HEVC 29.97p open gate once XAVC HS 30p is enabled in camera settings.

Full dated session notes live in [log.md](log.md).
