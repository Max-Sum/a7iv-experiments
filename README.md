# A7 IV 实验 | A7 IV experiments

[中文](#中文) · [English](#english)

## 中文

索尼 A7 IV 的纯 RAM 实验与离线逆向脚本。本项目只修改运行内存，不刷写闪存。

### 已验证能力

| 能力 | 实机结果 | 目录 |
|---|---|---|
| 机内回放开放画幅视频，最高 6144×3968，8-bit 与 10-bit，XAVC S 与 XAVC HS | 已在实机播放 3840×2560 至 6144×3968（受 `0x498` 池 `align64(w)×h <= 24,659,520` 上限约束，不支持 6.5K 至 7K） | [og-playback](experiments/og-playback) |
| 跨制式机内回放 | NTSC 与 PAL 视频直接机内回放，速度与声音同步 | [og-playback](experiments/og-playback) |
| 29.97p 开放画幅录制，3840×2560 AVC 4:2:2 10-bit 与 4:2:0 8-bit | 10-bit 连续录制 14 min 4.8 s（C0789，25,320 帧）零解码错误无冻结帧；8-bit 样片 C0834（12.0 s）通过 | [og-30p](experiments/og-30p) |
| 29.97p 开放画幅录制，4992×3328 AVC 4:2:2 10-bit 与 4:2:0 8-bit | 300 Mb/s 短片 C0791（7.0 s）、C0835（24.5 s）与 C0836（10.0 s）通过，长录未测 | [og-30p](experiments/og-30p) |
| 29.97p 开放画幅录制，5184×3456 AVC 4:2:0 8-bit | 300 Mb/s 短片 C0841（6.5 s，195 帧）通过，需 2 字节 CP 非等宽 4 条带补丁，长录未测 | [og-30p](experiments/og-30p) |
| 29.97p 开放画幅录制，5760×3840、6528×4288、6912×4608 与原生 7008×4672 AVC 4:2:2 10-bit | **需 CFW 0.1.5 + Wi-Fi `AVB_FULL` + SSH + `pcie_i` Gen2/3（非 CT6）**：短片 C0846（5.7K，4.0 s）、C0847（6.5K，4.0 s）与 C0850（6.9K，4.0 s，重挂 `0x712`）均 0/119 重复帧；C0853（7008×4672，5.5 s，165 帧，加 `StartVfx` 7040 步长补丁）画面无错切（离线 MAE/重复帧未留档，>5.5 s 未测） | [og-7k30p](experiments/og-7k30p) |
| PAL 1080p 100p 12-bit ADC 读出（HQ 读出） | ISO 100 三脚架对比（`n=2` 对样片），暗场时间噪声降低 18%，伴随未查明原因的中间调 +5% 至 +10% 亮度偏移 | [pal-100p-readout](experiments/pal-100p-readout) |
| PAL 1080p 100p AVC 4:2:2 10-bit 录制 | PAL 100p 100M 录出 `yuv422p10le`（C0808，5.76 s）；ISO 100 2×2 灰阶卡（`n=1`/格）叠加 HQ 读出后暗部噪声降 35% 至 37%、亮部降 11% | [pal-100p-10bit](experiments/pal-100p-10bit) |
| IMX510 最小 HMAX、VMAX 与 `reg 0x0001` 探测 | 实时取景态（Live View）测得 12/11/10-bit 行周期底线、固定行数垂直消隐底线与隐藏传感器模式（录像负载未测） | [hmax-probe](experiments/hmax-probe)、[vblank-probe](experiments/vblank-probe) |

### 进行中的实验

- [双制式帧率菜单](experiments/fps-switch) 的 `v2` 已在实机把 PAL 25p 跨制式切换为 NTSC 60p 与 24p，重启后菜单显示目标帧率，下一步核验成片帧率。
- [NTSC 解锁 50p 与 100p](experiments/ntsc-50p) 已在菜单层显示并写入 `ntscmix_v2`，下一步核验成片实际帧率与传感器时钟。目录内另附整数 30/60/120 fps 离线可行性分析。
- [PAL 1080p 100p 2×2 合并读出](experiments/pal-100p-bin2) 已在实机验证 `ae0bin2ws_v1`（列 2 传感器表加原厂图像记录，C0832）可无重启录 100p，而自定义 3000 字节图像记录会触发重启。二分版本 `ae0bin2wa_v1` 与 `ae0bin2wb_v1` 已构建待测。
- [原厂菜单全画幅 4K 60p/50p](experiments/stock-4k60-ff) 已完成 6.02 静态地址断言与安全状态机规约，尚未构建 RAM 补丁或上机运行。

[FINDINGS.md](FINDINGS.md) 汇总了由本仓库实验确认的 6.02 固件事实，涵盖传感器驱动模式、编码器表、回放校验链路与缓冲区容量。

### 上手体验

本仓库不分发任何 Sony 原厂固件字节或预编译 `.so` 二进制。部署前需先按下方“本地研发与验证”步骤，从你合法拥有的官方 6.02 `BODYDATA.DAT` 本地物化设计文件并编译 helper 库（约 40 秒，全部 160 个库与锁定 SHA-256 逐字节一致）。

准备一台已配置 Arcane Lantern [a7iv-open-gate-test](https://github.com/ArcaneLantern/a7iv-open-gate-test) 工具包的 Windows 电脑（注：`og-7k30p`、`hmax-probe` 与 `vblank-probe` 不通过 CT6 运行，需按各自 README 配置 CFW 0.1.5 与 SSH）。

1. 冷启动相机，按目标实验的 README 设好 NTSC 或 PAL。
2. 先在本地物化并编译 helper 库，再用部署脚本把运行脚本和锁定哈希的 helper 库复制到工具包中：

	```sh
	.venv/bin/python tools/materialize.py --build
	python tools/deploy.py experiments/og-playback/windows/og_playback.py --kit C:\path\to\a7iv-open-gate-test
	```

3. 在工具包的 `windows/tools/camera_tests/CT6_memory_read_check` 目录运行离线自检，再写入内存：

	```sh
	python og_playback.py test
	python og_playback.py apply
	```

4. 随时用 `undo` 命令或拔电池冷启动恢复原厂。[tools/undo](tools/undo) 列出了每个设计的撤销级别。

### 本地研发与验证

```sh
uv venv -p 3.12 .venv && VIRTUAL_ENV=$PWD/.venv uv pip install -r requirements.txt
git clone https://github.com/ArcaneLantern/a7iv-open-gate-test kit
.venv/bin/python tools/firmware/extract.py <BODYDATA.DAT> --cfw <sony-a7m4-custom-firmware checkout>
.venv/bin/python tools/materialize.py --build
.venv/bin/python tools/selftest.py --rebuild
```

`BODYDATA.DAT` 来自 Sony 官方 ILCE-7M4 6.02 升级包。[extract.py](tools/firmware/extract.py) 调用 Erlla 的 [sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware) 解包到 `firmware/`。[materialize.py](tools/materialize.py) 依据稀疏差分与 SHA-256 校验从 `firmware/` 本地物化设计 JSON、C 头文件并构建全部 160 个 helper 库。

`tools/selftest.py --rebuild` 不连相机，运行全部离线检查、原厂字节零重叠门禁、OPSEC 门禁与仓库卫生检查，并强制逐字节重建全部 160 个 helper 库。

### 仓库结构

CT6 内存补丁实验在仓库中提交稀疏差分规范（`*.spec.json`）、构建脚本与 `windows/` 运行脚本；物化后的设计 JSON、含原厂字节的 `headers/` 与编译产物 `libs/*.so` 均在本地生成且由 `.gitignore` 忽略。SSH 实时实验（`og-7k30p`、`hmax-probe`、`vblank-probe`）和纯静态分析目录（`stock-4k60-ff`）使用 `tools/` 或 `scripts/`、`designs/` 以及 `DATA_SUMMARY.md`。

| 路径 | 内容 |
|---|---|
| [experiments/](experiments) | 每个方向一个独立目录，包含目标、实机结果、构建与运行说明 |
| [tools/materialize.py](tools/materialize.py) | 从零原厂字节的 `.spec.json` 规范与 `tools/lib_manifest.json` 本地物化头文件、JSON 并构建 160 个 helper 库 |
| [tools/firmware](tools/firmware) | 固件提取工具，以及 `libmpr` 和 `av-cam` 内部表解析器 |
| [tools/helper](tools/helper) | 从设计头文件编译 CT6 helper 库 |
| [tools/emu](tools/emu) | 离线运行 helper 库和 CP 驱动参数计算的 Unicorn 仿真模型 |
| [tools/clip](tools/clip) | 成片质检脚本，检查帧节奏、冻结帧、RTMD 读出时间和暗场噪声 |
| [tools/undo](tools/undo) | 全部设计的撤销参考表，以及按顺序还原开放画幅的 `clear_og` |
| [tools/deploy.py](tools/deploy.py) | 按 SHA-256 核对并复制运行脚本和本地构建的 helper 库到工具包 |
| [tools/selftest.py](tools/selftest.py) | 运行全部离线检查并校验 160 个库重建 |
| [tools/check_firmware_overlap.py](tools/check_firmware_overlap.py) | 自动化门禁：验证仓库已追踪文件与本地原厂固件二进制连续字节重叠为 0 |
| [tools/re](tools/re) | `appFw.so`、`libmpr.so` 与 `CPAPP-B.BIN` 离线 RTTI、xref 与 PyGhidra 标注脚本 |
| [tools/ghidra](tools/ghidra) | Ghidra Script Manager 批量标注脚本 |
| [third_party/fx2](third_party/fx2) | Arcane Lantern 的 FX2 宽度模型（设计文件已改为零原厂字节稀疏规范），用于拟合 4992 和 5376 缩放几何 |

### 离线逆向与 Ghidra 标注

[tools/re](tools/re) 包含 21 个面向 `appFw.so`、`libmpr.so` 与 `CPAPP-B.BIN` 的离线 RTTI 恢复、SQLite xref 构建与 PyGhidra 标注脚本，完整流程见 [tools/re/README.md](tools/re/README.md)。生成的符号表和数据库默认输出到本地 `analysis/` 目录，该目录已由 `.gitignore` 忽略。

```sh
PYTHONPATH=<prism-research checkout> .venv/bin/python \
	tools/re/recover_appfw_rtti.py firmware/appFw.so \
	--out analysis/appfw-rtti-full

.venv/bin/python tools/re/make_ghidra_rtti_manifest.py \
	analysis/appfw-rtti-full/appfw-rtti.json \
	analysis/appfw-rtti-full/ghidra-rtti.tsv
```

A7 IV 6.02 输入可恢复 4,234 个 typeinfo、3,931 张 vtable 和 33,941 个槽位。该步骤只做静态分析，不连接相机，也不修改固件。随后可在 Ghidra Script Manager 运行 [ApplyAppfwRttiLabels.java](tools/ghidra/ApplyAppfwRttiLabels.java) 或使用 `tools/re` 下的 PyGhidra 脚本批量写入工程。

### 开展新实验

在 `experiments/` 下新建目录，沿用标准布局。把新的离线检查注册进 [tools/selftest.py](tools/selftest.py) 的 `CHECKS`，新确认的固件事实记入 [FINDINGS.md](FINDINGS.md)。

### 致谢

Arcane Lantern 编写了 CT6 helper（`readcheck.c`）、USB 运行器、头文件格式、开放画幅基础设计以及 FX2 宽度模型，见 [a7iv-open-gate-test](https://github.com/ArcaneLantern/a7iv-open-gate-test) 和 [fx2-open-gate-test](https://github.com/ArcaneLantern/fx2-open-gate-test)。固件解码使用 Erlla 的 [sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware)。

### 许可与免责声明

GPL-3.0-only，附 [NOTICE](NOTICE) 中的额外条款，继承自 Arcane Lantern 的工具包。本项目为独立研究与互操作实验，仅面向个人合法拥有的设备，与 Sony Group Corporation 无任何关联、赞助或背书关系。本仓库不分发 Sony 固件二进制、原厂字节表或预编译 `.so` 文件。所有资料按现状提供且不附任何担保，修改运行内存的风险由使用者自行承担。

## English

RAM-only experiments and offline reverse-engineering scripts for the Sony A7 IV. Nothing in this repository flashes firmware.

### Verified on camera

| Capability | Camera result | Folder |
|---|---|---|
| In-camera open gate playback up to 6144×3968, 8-bit and 10-bit, XAVC S and XAVC HS | Plays 3840×2560 through 6144×3968 (bounded by DMM `0x498` `align64(w)×h <= 24,659,520`; 6.5K to 7K unsupported) | [og-playback](experiments/og-playback) |
| Cross-region playback | Plays clips from the other region in-camera with synced speed and audio | [og-playback](experiments/og-playback) |
| Open gate 3840×2560 at 29.97p, AVC 4:2:2 10-bit and 4:2:0 8-bit | 14 min 4.8 s 10-bit clip (C0789, 25,320 frames) decoded with 0 errors and 0 holds; 8-bit clip C0834 (12.0 s) passed | [og-30p](experiments/og-30p) |
| Open gate 4992×3328 at 29.97p, AVC 4:2:2 10-bit and 4:2:0 8-bit | Short 300 Mb/s clips C0791 (7.0 s), C0835 (24.5 s), and C0836 (10.0 s) passed; long endurance untested | [og-30p](experiments/og-30p) |
| Open gate 5184×3456 at 29.97p, AVC 4:2:0 8-bit | Short 300 Mb/s clip C0841 (6.5 s, 195 frames) passed with a 2-byte CP unequal 4-stripe patch; long endurance untested | [og-30p](experiments/og-30p) |
| Open gate 5760×3840, 6528×4288, 6912×4608, and native 7008×4672 at 29.97p, AVC 4:2:2 10-bit | **Requires CFW 0.1.5 + Wi-Fi `AVB_FULL` + SSH + `pcie_i` Gen2/Gen3 (not CT6)**: short clips C0846 (5.7K, 4.0 s), C0847 (6.5K, 4.0 s), and C0850 (6.9K, 4.0 s, `0x712` reparent) had 0/119 held frames; C0853 (7008×4672, 5.5 s, 165 frames, `StartVfx` 7040 stride fix) played unsheared (offline MAE/hold log not archived; >5.5 s untested) | [og-7k30p](experiments/og-7k30p) |
| PAL 1080p 100p on the 12-bit ADC (HQ readout) | ISO 100 tripod A/B (`n=2` clip pairs): 18% lower dark temporal noise, with an unexplained +5% to +10% midtone brightness shift | [pal-100p-readout](experiments/pal-100p-readout) |
| PAL 1080p 100p AVC 4:2:2 10-bit recording | PAL 100p 100M records `yuv422p10le` (C0808, 5.76 s); ISO 100 2×2 chart (`n=1` per cell) with HQ readout lowers shadow noise 35% to 37% and bright-patch noise 11% | [pal-100p-10bit](experiments/pal-100p-10bit) |
| IMX510 HMAX, VMAX, and `reg 0x0001` probing | Measured 12-, 11-, and 10-bit line-time floors, fixed-line V-blanking floors, and undocumented modes in Live View only (recording load untested) | [hmax-probe](experiments/hmax-probe), [vblank-probe](experiments/vblank-probe) |

### Active research

- [Frame rate switching](experiments/fps-switch) `v2` switched a PAL 25p body to NTSC 60p and 24p on camera after restart. Clip cadence checks are next.
- [50p and 100p on NTSC](experiments/ntsc-50p) applied `ntscmix_v2` on camera and unlocked PAL entries in the menu. Clip cadence and sensor clocking checks are next. The folder also holds an offline integer 30/60/120 fps study.
- [PAL 1080p 100p 2×2 binned readout](experiments/pal-100p-bin2) proved on camera (`ae0bin2ws_v1`, clip C0832) that column 2 `0x5002` sensor tables record 100p without rebooting, while the custom 3000-byte image record reboots. Bisect builds `ae0bin2wa_v1` and `ae0bin2wb_v1` await camera tests.
- [Stock-menu 4K 60p/50p full frame](experiments/stock-4k60-ff) holds verified 6.02 address assertions and a safe state-machine spec. No RAM patch has been built or run on camera.

[FINDINGS.md](FINDINGS.md) lists the firmware 6.02 facts established by these experiments, including sensor drive modes, encoder tables, playback gates, and buffer pools.

### Try a build

This repository distributes no Sony firmware bytes and no precompiled `.so` binaries. Before deploying, follow "Development setup" below to materialize designs and compile helper libraries locally from your own legally obtained official 6.02 `BODYDATA.DAT` (~40 s; all 160 libraries match pinned SHA-256 digests byte for byte).

Use a Windows PC with Arcane Lantern's [a7iv-open-gate-test](https://github.com/ArcaneLantern/a7iv-open-gate-test) kit installed (`og-7k30p`, `hmax-probe`, and `vblank-probe` do not use CT6 and require CFW 0.1.5 + SSH per their READMEs).

1. Cold boot the camera and set NTSC or PAL as the experiment README specifies.
2. Materialize specs and compile helper libraries locally, then deploy the runner and its SHA-256 pinned libraries into the kit:

	```sh
	.venv/bin/python tools/materialize.py --build
	python tools/deploy.py experiments/og-playback/windows/og_playback.py --kit C:\path\to\a7iv-open-gate-test
	```

3. From the kit's `windows/tools/camera_tests/CT6_memory_read_check` folder, run the offline check and apply:

	```sh
	python og_playback.py test
	python og_playback.py apply
	```

4. Revert anytime with `undo` or a cold boot. [tools/undo](tools/undo) lists the undo level for every design.

### Development setup

```sh
uv venv -p 3.12 .venv && VIRTUAL_ENV=$PWD/.venv uv pip install -r requirements.txt
git clone https://github.com/ArcaneLantern/a7iv-open-gate-test kit
.venv/bin/python tools/firmware/extract.py <BODYDATA.DAT> --cfw <sony-a7m4-custom-firmware checkout>
.venv/bin/python tools/materialize.py --build
.venv/bin/python tools/selftest.py --rebuild
```

`BODYDATA.DAT` comes from Sony's official ILCE-7M4 6.02 update. [extract.py](tools/firmware/extract.py) unpacks it with Erlla's [sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware) into `firmware/`. [materialize.py](tools/materialize.py) reconstructs local design JSONs, C headers, and all 160 helper libraries from sparse SHA-256-verified specs.

`tools/selftest.py --rebuild` runs offline with no camera attached. It executes all offline checks, firmware-overlap and OPSEC gates, repo hygiene, and forces a byte-exact rebuild of all 160 helper libraries.

### Repository layout

CT6 RAM-patch experiments commit sparse-diff specs (`*.spec.json`), build scripts, and `windows/` runners. Materialized design JSONs, firmware-derived `headers/`, and compiled `libs/*.so` binaries are generated locally and gitignored. SSH tracks (`og-7k30p`, `hmax-probe`, `vblank-probe`) and static analysis tracks (`stock-4k60-ff`) use `tools/` or `scripts/`, `designs/`, and `DATA_SUMMARY.md`.

| Path | Contents |
|---|---|
| [experiments/](experiments) | One folder per capability or research track |
| [tools/materialize.py](tools/materialize.py) | Materializes local JSONs and C headers from zero-firmware `.spec.json` files and builds all 160 helper libraries from `tools/lib_manifest.json` |
| [tools/firmware](tools/firmware) | Firmware extraction and parsers for `libmpr` and `av-cam` tables |
| [tools/helper](tools/helper) | Compiles CT6 helper libraries from design headers |
| [tools/emu](tools/emu) | Unicorn models for offline helper execution and CP drive-parameter math |
| [tools/clip](tools/clip) | Clip verification tools for cadence, frozen frames, RTMD readout time, and dark noise |
| [tools/undo](tools/undo) | Undo reference for every design, plus `clear_og` for open gate stacks |
| [tools/deploy.py](tools/deploy.py) | Verifies SHA-256 pins and copies runners and locally built libraries into the kit |
| [tools/selftest.py](tools/selftest.py) | Runs all offline checks and byte-exact rebuild of 160 libraries |
| [tools/check_firmware_overlap.py](tools/check_firmware_overlap.py) | Automated gate verifying 0 non-symbol >=16 B overlap against local Sony firmware binaries |
| [tools/re](tools/re) | Offline RTTI recovery, SQLite xrefs, and PyGhidra batch-labeling scripts for `appFw.so`, `libmpr.so`, and `CPAPP-B.BIN` |
| [tools/ghidra](tools/ghidra) | Ghidra Script Manager batch-labeling script |
| [third_party/fx2](third_party/fx2) | Arcane Lantern's FX2 width model (design JSONs converted to zero-firmware sparse specs), used to fit 4992 and 5376 scaler geometry |

### Offline RE and Ghidra labeling

[tools/re](tools/re) holds 21 offline RTTI recovery, SQLite xref, and PyGhidra batch-labeling scripts for `appFw.so`, `libmpr.so`, and `CPAPP-B.BIN`. See [tools/re/README.md](tools/re/README.md) for the full pipeline. Generated tables and SQLite indices write to `analysis/`, which is gitignored.

```sh
PYTHONPATH=<prism-research checkout> .venv/bin/python \
	tools/re/recover_appfw_rtti.py firmware/appFw.so \
	--out analysis/appfw-rtti-full

.venv/bin/python tools/re/make_ghidra_rtti_manifest.py \
	analysis/appfw-rtti-full/appfw-rtti.json \
	analysis/appfw-rtti-full/ghidra-rtti.tsv
```

The A7 IV 6.02 input recovers 4,234 typeinfo objects, 3,931 vtables, and 33,941 slots. This step is static analysis only. It does not connect to a camera or modify firmware. Apply the manifest in Ghidra with [ApplyAppfwRttiLabels.java](tools/ghidra/ApplyAppfwRttiLabels.java) or the PyGhidra scripts in `tools/re`.

### Adding an experiment

Create a folder under `experiments/` following the standard layout. Register new offline checks in `CHECKS` inside [tools/selftest.py](tools/selftest.py), and add new firmware facts to [FINDINGS.md](FINDINGS.md).

### Credit

Arcane Lantern wrote the CT6 helper (`readcheck.c`), the USB runner, the header formats, the base open gate designs, and the FX2 width model. See [a7iv-open-gate-test](https://github.com/ArcaneLantern/a7iv-open-gate-test) and [fx2-open-gate-test](https://github.com/ArcaneLantern/fx2-open-gate-test). Firmware decoding uses Erlla's [sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware).

### License and disclaimer

GPL-3.0-only with the additional terms in [NOTICE](NOTICE), inherited from Arcane Lantern's kit. This repository is an independent research and interoperability project for personally owned equipment. It is not affiliated with, sponsored by, or endorsed by Sony Group Corporation. No Sony firmware binaries, proprietary tables, or precompiled `.so` libraries are distributed here. Provided as-is without warranty; patch live camera RAM at your own risk.
