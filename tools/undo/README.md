# 撤销 | Undo

[中文](#中文) · [English](#english)

## 中文

本仓库的所有设计只改内存。冷启动一次就能全部撤销，方法是关机后取出电池 10 秒再装回。不确定相机里写了什么、会话失败或中断、更换开放画幅尺寸时，都用冷启动。

不想冷启动时，运行每个设计的撤销 level。按写入的相反顺序撤销。先读回，确认相机里写了什么。

| 设计 | 读取 | 写入 | 撤销 | 运行脚本 |
|---|---|---|---|---|
| 开放画幅传感器：`ogsq880ntsc_v1`、`og<尺寸>n880ntsc_v1` | 8 | 5 | 6 | 本目录的 `clear_og.py` |
| 开放画幅缩放：`outsz2560_v1`、`og<尺寸>cp_v1` | 无 | 16 | 17 | 本目录的 `clear_og.py` |
| 开放画幅编码器：`ogfile*_30_v1`、`ogfile4992_30_r140_v1` | 18 | 19 | 20 | 本目录的 `clear_og.py`（`r140` 用 level 20 或冷启动） |
| `dmmwb4688_v1` raw 缓冲区 | 无 | 13 | 14 | 本目录的 `clear_og.py` |
| `lcdfill_v2`、`lcdcycle_v7` 后屏 | 无 | 16、19 | 17、20 | 本目录的 `clear_og.py` |
| `ogpb_lm_v1`、`ogpb_reg_v1` 回放 | 18 | 19 | 20 | `og_playback.py undo` |
| `ogpb_fmt_v1`、`ogpb_meta_v1` 回放 | 无 | 29 | 30 | `og_playback.py undo` |
| `ae0c8pal_v1` HQ 读出 | 8 | 5 | 6 | `preset.py A` |
| `ae0bin2c_v1`、`ae0bin2w_v1/v2`、`ae0bin2ws_v1`、`ae0bin2wa_v1`、`ae0bin2wb_v1` 2×2 读出 | 8 | 5 | 6 | `bin2.py S` |
| `hd100pal422_v2` 10-bit 编码器 | 18 | 19 | 20 | `preset.py A` |
| `fpsswitch_v2` | 18 | 19 | 20 | `fps_switch_v2.py undo`，制式和帧率手动还原 |
| `fpsswitch_v1` | 18 | 19 | 20 | `fps_switch.py undo`，制式和帧率手动还原 |
| `ntscpal_v1`、`ntscmix_v1`、`ntscmix_v2` | 18 | 19 | 20 | `ct6_level1_run.py --level 20` |
| SSH CP 探针：`hmax-probe`、`vblank-probe` | 无 | CP RAM | 自动 | 脚本在 `finally` 块恢复原厂，冷启动亦可恢复 |
| SSH 7K 开放画幅：`og-7k30p` | 无 | AP/CP RAM | 冷启动 | 关机取电池 10 秒恢复原厂 |

### clear_og

[clear_og.py](clear_og.py) 在一次 USB 会话中把整套开放画幅改动恢复原厂。它按相反顺序撤销六层，依次为后屏、编码器、缩放、传感器和 raw 缓冲区。它先用 [pins.json](pins.json) 核对每个撤销库的 SHA-256，缺任何一个就停止。

```sh
python clear_og.py --offline 4k     # 只检查本机文件
python clear_og.py --check 4k       # 读取传感器和编码器状态
python clear_og.py --undo 4k        # 撤销 3840x2560 这一套
```

配置名对应已写入的那一套：`4k`、`A`、`4992`、`5376`、`5760`、`5248`、`5248x3520`、`5248x3648` 或 `5376x3520`。`--kit` 指向工具包的 CT6 目录，默认是 `C:\a7iv\a7iv-open-gate-test\...`。[clear_og.cmd](clear_og.cmd) 在 Windows 上用工具包的 Python 运行它。提示信息是中文。

它只适用于 NTSC 开放画幅。不带配置名运行时，它帮你给冷启动计时，不连接相机。`--undo` 之后，脚本会再次读取传感器和编码器。只有报告原厂状态时才录像，否则冷启动。

[test_clear.py](test_clear.py) 用预设的 helper 结果测试会话逻辑。`tools/selftest.py` 包含它。

## English

Every design in this repository changes RAM only. A cold boot undoes all of them at once. Switch off, take the battery out for 10 seconds, and put it back. Use a cold boot when you are unsure what the camera holds, after any failed or partial session, and between open gate sizes.

To undo without a cold boot, run each design's undo level. Undo in the reverse order of apply. Read back first to see what the camera holds.

| Design | Read | Apply | Undo | Runner |
|---|---|---|---|---|
| Open gate sensor: `ogsq880ntsc_v1`, `og<size>n880ntsc_v1` | 8 | 5 | 6 | `clear_og.py` here |
| Open gate scaler: `outsz2560_v1`, `og<size>cp_v1` | none | 16 | 17 | `clear_og.py` here |
| Open gate encoder: `ogfile*_30_v1`, `ogfile4992_30_r140_v1` | 18 | 19 | 20 | `clear_og.py` here (level 20 or cold boot for `r140`) |
| `dmmwb4688_v1` raw buffer | none | 13 | 14 | `clear_og.py` here |
| `lcdfill_v2`, `lcdcycle_v7` rear screen | none | 16, 19 | 17, 20 | `clear_og.py` here |
| `ogpb_lm_v1`, `ogpb_reg_v1` playback | 18 | 19 | 20 | `og_playback.py undo` |
| `ogpb_fmt_v1`, `ogpb_meta_v1` playback | none | 29 | 30 | `og_playback.py undo` |
| `ae0c8pal_v1` HQ readout | 8 | 5 | 6 | `preset.py A` |
| `ae0bin2c_v1`, `ae0bin2w_v1/v2`, `ae0bin2ws_v1`, `ae0bin2wa_v1`, `ae0bin2wb_v1` 2×2 readout | 8 | 5 | 6 | `bin2.py S` |
| `hd100pal422_v2` 10-bit encoder | 18 | 19 | 20 | `preset.py A` |
| `fpsswitch_v2` | 18 | 19 | 20 | `fps_switch_v2.py undo`, restore region and rate manually |
| `fpsswitch_v1` | 18 | 19 | 20 | `fps_switch.py undo`, restore region and rate manually |
| `ntscpal_v1`, `ntscmix_v1`, `ntscmix_v2` | 18 | 19 | 20 | `ct6_level1_run.py --level 20` |
| SSH CP probes: `hmax-probe`, `vblank-probe` | none | CP RAM | automatic | scripts restore stock bytes in `finally:`, or cold boot |
| SSH 7K open gate: `og-7k30p` | none | AP/CP RAM | cold boot | power off and remove battery for 10 seconds |

### clear_og

[clear_og.py](clear_og.py) puts a whole open gate stack back to stock in one USB session. It undoes the six layers in reverse order, starting with the rear screen, then encoder, scaler, sensor, and raw buffer. It checks the SHA-256 of every undo library against [pins.json](pins.json) first and stops if one is missing.

```sh
python clear_og.py --offline 4k     # check the local files only
python clear_og.py --check 4k       # read the sensor and encoder state
python clear_og.py --undo 4k        # undo the 3840x2560 stack
```

The profile names the stack that was applied: `4k`, `A`, `4992`, `5376`, `5760`, `5248`, `5248x3520`, `5248x3648` or `5376x3520`. `--kit` points at the kit's CT6 folder. It defaults to `C:\a7iv\a7iv-open-gate-test\...`. [clear_og.cmd](clear_og.cmd) runs it with the kit's Python on Windows. Messages are in Chinese.

It is for NTSC open gate stacks only. Run without a profile, it times a cold boot for you and does not connect to the camera. After `--undo`, the script reads the sensor and encoder again. Record only when it reports stock. Otherwise cold boot.

[test_clear.py](test_clear.py) runs the session logic against canned helper results. `tools/selftest.py` includes it.
