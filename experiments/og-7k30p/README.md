# 5.7K 至原生 7K 29.97p 10-bit 4:2:2 开放画幅 | 5.7K to native 7K 29.97p 10-bit 4:2:2 open gate

[中文](#中文) · [English](#english)

## 中文

### 目标

解除 Sony A7 IV（固件 6.02）在 29.97p 开放画幅下约 550 Mpx/s 的吞吐上限，通过纯 RAM 补丁实测 5760×3840、6528×4288、6912×4608 与原生 1:1 传感器全分辨率 7008×4672 的 29.97p 10-bit 4:2:2 录制。

### 实机结果

以下测试均在 NTSC 动态影像模式 `0x0880`、CFW `0.1.5`（Wi-Fi `DFS_FACTOR_NETWORK` 保持 `AVB_FULL`）并通过 OSAL 队列 `0x8092026f` 子命令 `0x2c` 提升 `pcie_i` 链路速率后完成，全部修改仅在 RAM 中生效，断电冷启动即恢复。

| 分辨率（29.97p） | 像素率 / YC 带宽 | 编码与码率 | 关键解锁项 | 实机结果（均为短片，长录未测） |
|---|---|---|---|---|
| 5760×3840 | 662.9 Mpx/s，828.6 MB/s | AVC 4:2:0 8-bit（C0845）、AVC 4:2:2 10-bit 340.0 Mb/s（C0846） | `AVB_FULL` 加 `pcie_i` Gen2/Gen3 | 120 帧（4.0 s）：120/120 唯一 MD5，0 解码错误，0/119 重复帧（Gen1 对照 C0844 有 56/119 重复帧） |
| 6528×4288 | 838.9 Mpx/s，1048.6 MB/s | AVC 4:2:2 10-bit 304.4 Mb/s（C0847） | 以上加交换 `av-cam 0x3838cc` `LD`/`ES`（`0x47a` 138.7 MB、`0x486` 100.8 MB） | 120 帧（4.0 s）：120/120 唯一 MD5，0 错误，0/119 重复帧（`MAE min 8.617`） |
| 6912×4608 | 954.6 Mpx/s，1193.3 MB/s | AVC 4:2:2 10-bit 302.7 Mb/s（C0850） | 以上加 CP DMM Layout `0x49`（`0x1d9cc98`）重挂至 `0x712`（242.22 MB）分配 6×39.85 MB `0x5f2` | 120 帧（4.0 s）：120/120 唯一 MD5，0 错误，0/119 重复帧（`MAE min 8.688`），无 CP `.text` 补丁 |
| 7008×4672（原生 1:1） | 981.3 Mpx/s，1226.6 MB/s | AVC 4:2:2 10-bit 300.8 Mb/s（C0853） | 以上加完整 3000 B `align=4` SplitEE（3520+3488）、2 字节 `0x44718a`/`0x4471a6`（1760+1760+1760+1728）、4 处 `StartVfx` `buf_w=7040`、5×`0x02740000` `0x5f2` | C0853（165 帧，5.5 s，268.7 MB）：`TZ_ERR=0`，`SLVS-EC=0`，画面无错切；离线 MAE/重复帧未留档（仅错切对照 C0851 核验了帧 5..134 稳态 0 重复），>5.5 s 未测 |

- 实测。6912×4608 单帧 YC 占 39.81 MB，缓冲池深度直接决定卡顿节奏。3 个缓冲（C0849）出现 59/119 精确 `N N H H` 重复帧，4 个缓冲（C0848）出现 30/119 精确 `N N N H` 重复帧，重挂 `0x712` 配 6 个缓冲（C0850）后重复帧降为 0/119。
- 实测。未补 `StartVfx` 步长时，7008×4672 10-bit 样片 C0851（135 帧，4.5 s）出现精确的每行 +32 亮度像素错切并在 `y = 4650` 处越界，因为 Imola2 10-bit YC10 DMA 按 64 像素对齐读取步长 7040。把 `0x4583be`、`0x45856e`、`0x4586fe`、`0x458896` 改为 `movw #7040` 后，C0853 画面无错切。
- 静态。离线（非 Wi-Fi）自定义固件需要同时解锁 `AVB_FULL` 与 `pcie_i`（5.7K 需 Gen2，6.5K 至 7K 需 Gen3），因为原厂 `upm.ko` `MOVIE_03`（19）会把 AP/CP 降频到 `AVB_HALF` 并锁定 `pcie_i Gen1`。`7008x4640` 预备设计仅通过离线字节校验，尚未上机录制。

### 文件清单

- [scripts/run_og_test.py](scripts/run_og_test.py) 通过 SSH 在回放模式下写入 CP DMM、SplitEE、非等宽 4 条带、`StartVfx` 步长与 AP `av-cam`/`libmpr.so` 补丁，并切回取景检查 `TZ_ERR`（`0x14512e0`）与 SLVS-EC 误码。运行前需先执行 `tools/materialize.py` 物化设计 JSON。
- [scripts/check_designs.py](scripts/check_designs.py) 离线校验全部 3 份 SplitEE JSON、4 份编码器 JSON 与 CP 补丁位点，已注册进 [tools/selftest.py](../../tools/selftest.py)。
- [designs/](designs) 保存零原厂字节的 `.spec.json` 稀疏差分规范（运行 `tools/materialize.py` 本地物化为 `splitee_6912x4608.json`、`splitee_7008x4672_exact.json`、`splitee_7008x4640_exact.json`、`ogfile6528x4288_v1_30p.json`、`ogfile_6912x4608_30p.json`、`ogfile_7008x4672_30p.json` 和 `ogfile_7008x4640_30p.json`）。

### 运行与撤销

相机前提：NTSC 制式，动态影像模式，SSH 可达，相机 `/tmp_wbshd/` 已部署 `cpmem`、`kmem` 与 `hp.sh`，且已开启 `AVB_FULL` 并将 `pcie_i` 提升至 Gen3。

```sh
# 6912x4608 29.97p 10-bit 4:2:2（6 缓冲）
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/og-7k30p/scripts/run_og_test.py 6912_6buf

# 原生 1:1 7008x4672 29.97p 10-bit 4:2:2（5 缓冲 + StartVfx 7040 步长修复）
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/og-7k30p/scripts/run_og_test.py 7008x4672_5buf
```

全部修改仅在 RAM 中生效，关机拔电池 10 秒冷启动即可恢复原厂。

## English

### Goal

Lift the stock ~550 Mpx/s 29.97p open gate ceiling on the Sony A7 IV (firmware 6.02) and verify 5760×3840, 6528×4288, 6912×4608, and native 1:1 full-sensor 7008×4672 at 29.97p in AVC 4:2:2 10-bit using RAM-only patches.

### Verified on camera

All runs used NTSC movie mode `0x0880` on CFW `0.1.5` (Wi-Fi `DFS_FACTOR_NETWORK` holding `AVB_FULL`) with `pcie_i` raised via OSAL queue `0x8092026f` subcommand `0x2c`. Every patch touches RAM only and clears on cold boot.

| Resolution (29.97p) | Pixel rate / YC BW | Codec and bitrate | Required unlocks | Measured result (short clips only; endurance untested) |
|---|---|---|---|---|
| 5760×3840 | 662.9 Mpx/s, 828.6 MB/s | AVC 4:2:0 8-bit (C0845), AVC 4:2:2 10-bit 340.0 Mb/s (C0846) | `AVB_FULL` plus `pcie_i` Gen2 or Gen3 | 120 frames (4.0 s): 120/120 unique MD5s, 0 decode errors, 0/119 held frames (Gen1 control C0844 had 56/119 holds) |
| 6528×4288 | 838.9 Mpx/s, 1048.6 MB/s | AVC 4:2:2 10-bit 304.4 Mb/s (C0847) | Above plus swap `av-cam 0x3838cc` `LD`/`ES` (`0x47a` 138.7 MB, `0x486` 100.8 MB) | 120 frames (4.0 s): 120/120 unique MD5s, 0 errors, 0/119 held frames (`MAE min 8.617`) |
| 6912×4608 | 954.6 Mpx/s, 1193.3 MB/s | AVC 4:2:2 10-bit 302.7 Mb/s (C0850) | Above plus reparent CP DMM Layout `0x49` (`0x1d9cc98`) to `0x712` (242.22 MB) with 6×39.85 MB `0x5f2` | 120 frames (4.0 s): 120/120 unique MD5s, 0 errors, 0/119 held frames (`MAE min 8.688`), zero CP `.text` patches |
| 7008×4672 (native 1:1) | 981.3 Mpx/s, 1226.6 MB/s | AVC 4:2:2 10-bit 300.8 Mb/s (C0853) | Above plus full 3000 B `align=4` SplitEE (3520+3488), 2-byte `0x44718a`/`0x4471a6` (1760+1760+1760+1728), 4-site `StartVfx` `buf_w=7040`, 5×`0x02740000` `0x5f2` | C0853 (165 frames, 5.5 s, 268.7 MB): `TZ_ERR=0`, `SLVS-EC=0`, unsheared playback; offline MAE/hold log not archived (sheared control C0851 verified 0 steady-state holds on frames 5..134); >5.5 s untested |

- Measured. At 6912×4608 (39.81 MB per YC frame), ring depth directly sets stall cadence. Three buffers (C0849) produced 59/119 exact `N N H H` holds, four buffers (C0848) produced 30/119 exact `N N N H` holds, and six buffers in `0x712` (C0850) produced 0/119 holds.
- Measured. Without the `StartVfx` stride fix, 7008×4672 10-bit clip C0851 (135 frames, 4.5 s) sheared by +32 luma pixels per row and overran at `y = 4650` because Imola2 10-bit YC10 DMA reads 64-pixel-aligned stride 7040. Patching `0x4583be`, `0x45856e`, `0x4586fe`, and `0x458896` to `movw #7040` produced unsheared C0853.
- Read. Offline (non-Wi-Fi) custom firmware must unlock both `AVB_FULL` and `pcie_i` (Gen2 for 5.7K, Gen3 for 6.5K to 7K), because stock `upm.ko` `MOVIE_03` (19) locks AP and CP to `AVB_HALF` and `pcie_i Gen1`. The backup `7008x4640` design is verified offline only and has not been recorded on camera.

### Files

- [scripts/run_og_test.py](scripts/run_og_test.py) enters playback mode over SSH, writes the CP DMM, SplitEE, unequal 4-stripe, `StartVfx` stride, and AP `av-cam` and `libmpr.so` patches, then returns to live view and checks `TZ_ERR` (`0x14512e0`) and SLVS-EC counters. Run `tools/materialize.py` first to materialize the design JSONs.
- [scripts/check_designs.py](scripts/check_designs.py) verifies all three SplitEE JSONs, four encoder JSONs, and stock CP patch sites offline. It is registered in [tools/selftest.py](../../tools/selftest.py).
- [designs/](designs) holds zero-firmware `.spec.json` sparse-diff specs that `tools/materialize.py` materializes locally into `splitee_6912x4608.json`, `splitee_7008x4672_exact.json`, `splitee_7008x4640_exact.json`, `ogfile6528x4288_v1_30p.json`, `ogfile_6912x4608_30p.json`, `ogfile_7008x4672_30p.json`, and `ogfile_7008x4640_30p.json`.

### Run and undo

Camera prerequisites: NTSC region, movie mode, SSH access with `cpmem`, `kmem`, and `hp.sh` in `/tmp_wbshd/`, `AVB_FULL` active, and `pcie_i` set to Gen3.

```sh
# 6912x4608 29.97p 10-bit 4:2:2 (6 buffers)
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/og-7k30p/scripts/run_og_test.py 6912_6buf

# Native 1:1 7008x4672 29.97p 10-bit 4:2:2 (5 buffers + StartVfx 7040 stride fix)
CAM_HOST=service@<camera-ip> .venv/bin/python experiments/og-7k30p/scripts/run_og_test.py 7008x4672_5buf
```

Every patch is RAM-only. Power off and remove the battery for 10 seconds to restore stock state.
