# 机内回放开放画幅与跨制式视频 | In-camera open gate and cross-region playback

[中文](#中文) · [English](#english)

## 中文

在 A7 IV 6.02 机身上直接回放开放画幅、非标准分辨率以及另一制式录制的视频。四组可逆内存补丁一次写入，在 DMM `0x498` 缓冲区上限（`align64(宽) × 高 <= 24,659,520`，实机最高 6144×3968，不支持 6.5K 至 7K）内解除原厂“无法显示”拦截，并附缓冲区守卫阻止超限视频进入解码器。

### 实机表现

| 视频类型 | 结果 |
|---|---|
| 3840×2560 10-bit | 正常播放 |
| 4992×3328 10-bit | 正常播放 |
| 5248×3456 与 5376×3584 10-bit（原版 SPS level 6.1） | 直接播放，无需改文件头 |
| 5760×3840 8-bit 与 10-bit，XAVC S 与 XAVC HS（含 PAL 25p） | 正常播放 |
| 6144×3968 PAL 25p 10-bit | 正常播放 |
| NTSC 机身回放 PAL 视频 | 正常播放，速度与声音同步 |
| PAL 机身回放 NTSC 视频 | 正常播放，速度与声音同步 |
| 超出 6144×4012 的视频（如 6144×4096） | 守卫提前拦截并显示“无法显示”（仿真验证） |

### 工作原理

四组内存补丁分别解除原厂三道拦截。

1. `ogpb_lm_v1` 扩展 `libmpr.so` 的 profile 选择器（`0x2256fc`）和流分类器（`0x10ccec`），把 721 到 7680 的宽度映射到最接近的原厂类别，并在未使用代码空间植入守卫。守卫要求宽高为偶数、不超过 7680×4320，且 `align64(宽) × 高` 不超过 24,659,520 像素，超限直接返回“无法显示”而不进入解码器。
2. `ogpb_fmt_v1` 为宽于 4096 的 8-bit 视频切换 5-bit 压缩格式 `0x9`（每像素 1.25 字节），使 5760×3840 8-bit 满足 30,824,400 字节的 `0x498` 解码缓冲区上限。`ogpb_meta_v1` 同步向显示管线报告压缩比 `5`。
3. `ogpb_reg_v1` 放开 `appFw.so` 在 `0x2e2a29c` 和 `0x2e2a32c` 的跨制式拦截，精确 24.00p 保持原厂规则。

完整地址见 [FINDINGS.md](../../FINDINGS.md)，逐位点字节见 [docs/reference.zh.md](docs/reference.zh.md)，设计取舍见 [docs/architecture.zh.md](docs/architecture.zh.md)。

### 构建产物

| 设计 | 目标二进制 | Level | 位点数 |
|---|---|---|---:|
| `ogpb_lm_v1` | `libmpr.so` | 18 读取，19 写入，20 撤销 | 14 |
| `ogpb_fmt_v1` | `av-cam` 页 `0x20f000` | 29 写入，30 撤销 | 8 |
| `ogpb_meta_v1` | `av-cam` 页 `0x233000` | 29 写入，30 撤销 | 1 |
| `ogpb_reg_v1` | `appFw.so` 页 `0x2e2a000` | 18 读取，19 写入，20 撤销 | 2 |

头文件在 [headers/](headers)，全部 10 个已编译库与 `SHA256SUMS.txt` 在 [libs/](libs)，Windows 运行脚本在 [windows/og_playback.py](windows/og_playback.py)。

### 上机运行

若相机曾写入旧版原型（如 `pball_v2` 或 `pb8bit`），先冷启动。

```sh
python tools/deploy.py experiments/og-playback/windows/og_playback.py --kit <kit>
```

在工具包的 CT6 目录中执行：

```sh
python og_playback.py test    # 离线自检
python og_playback.py apply   # 依次写入 av-cam、libmpr、appFw
python og_playback.py read    # 读取验证 libmpr 和 appFw
python og_playback.py undo    # 逆序撤销恢复原厂
```

详细图文步骤见 [docs/run-on-camera.zh.md](docs/run-on-camera.zh.md)。冷启动同样会清除全部内存改动。

### 离线重建与测试

在本目录使用仓库的 `.venv` 运行：

- `gen.py` 重新生成全部 4 个头文件并在 Unicorn 中跑完 62 项功能测试（28 项几何、8 项格式、26 项跨制式）。
- `test_emu.py` 在 helper 仿真器中验证全部 10 个库的写入、幂等重复写入、撤销、守卫拒写与回滚，共 24 项检查。
- `python tools/helper/build.py headers/<头文件>` 单独重建任意库。

### 逆向定位档案

[investigation/](investigation) 完整保留了从零定位到最终方案的静态脚本、仿真回放、实验原型和实机日志。

### 下一步

- 实机验证竖屏视频在后屏上的缩放比例（守卫仿真已放行）。

## English

Play open gate clips, custom resolutions, and clips from the other region directly on the Sony A7 IV (firmware 6.02). Four reversible RAM patches remove stock "Unable to display" blocks up to 6144×3968 while guarding the decoder buffer against oversized files.

### Verified on camera

| Clip | Result |
|---|---|
| 3840×2560 10-bit | Plays |
| 4992×3328 10-bit | Plays |
| 5248×3456 and 5376×3584 10-bit (stock SPS level 6.1) | Plays directly without editing file headers |
| 5760×3840 8-bit and 10-bit, XAVC S and XAVC HS (including PAL 25p) | Plays |
| 6144×3968 PAL 25p 10-bit | Plays |
| PAL clips on an NTSC camera | Plays with synced speed and audio |
| NTSC clips on a PAL camera | Plays with synced speed and audio |
| Frames above 6144×4012 (such as 6144×4096) | Blocked by the guard with "Unable to display" (emulated) |

### How it works

Four RAM designs lift the three stock playback gates.

1. `ogpb_lm_v1` extends the `libmpr.so` profile selector (`0x2256fc`) and stream classifier (`0x10ccec`) to map widths from 721 to 7680 onto the nearest stock class, and installs a geometry guard in unused code space. The guard enforces even dimensions up to 7680×4320 and `align64(width) × height <= 24,659,520` pixels so oversized files exit before reaching the decoder.
2. `ogpb_fmt_v1` selects 5-bit compressed format `0x9` (1.25 bytes per pixel) for 8-bit clips wider than 4096 so 5760×3840 8-bit fits inside the 30,824,400-byte `0x498` buffer. `ogpb_meta_v1` reports the matching compression ratio to the display pipeline.
3. `ogpb_reg_v1` opens the cross-region branches in `appFw.so` at `0x2e2a29c` and `0x2e2a32c`, keeping stock handling for exact 24.00p.

See [FINDINGS.md](../../FINDINGS.md) for addresses, [docs/reference.zh.md](docs/reference.zh.md) for every byte and hash, and [docs/architecture.zh.md](docs/architecture.zh.md) for design decisions.

### Builds

| Design | Target binary | Levels | Sites |
|---|---|---|---:|
| `ogpb_lm_v1` | `libmpr.so` | 18 read, 19 apply, 20 undo | 14 |
| `ogpb_fmt_v1` | `av-cam` page `0x20f000` | 29 apply, 30 undo | 8 |
| `ogpb_meta_v1` | `av-cam` page `0x233000` | 29 apply, 30 undo | 1 |
| `ogpb_reg_v1` | `appFw.so` page `0x2e2a000` | 18 read, 19 apply, 20 undo | 2 |

Headers live in [headers/](headers), the 10 built libraries and `SHA256SUMS.txt` live in [libs/](libs), and the Windows runner lives at [windows/og_playback.py](windows/og_playback.py).

### Run it

Cold boot first if an older playback prototype (`pball_v2` or `pb8bit`) is loaded.

```sh
python tools/deploy.py experiments/og-playback/windows/og_playback.py --kit <kit>
```

From the kit's CT6 folder:

```sh
python og_playback.py test    # offline self-test
python og_playback.py apply   # av-cam, then libmpr, then appFw
python og_playback.py read    # verify libmpr and appFw
python og_playback.py undo    # revert appFw, libmpr, then av-cam
```

A cold boot also reverts every change.

### Rebuild and test offline

From this folder with the repository `.venv`:

- `gen.py` writes all four headers and runs 62 Unicorn checks (28 geometry, 8 format, and 26 cross-region cases).
- `test_emu.py` exercises all 10 libraries in the helper emulator across 24 checks covering apply, idempotent re-apply, undo, guard refusal, and rollback.
- `python tools/helper/build.py headers/<header>` rebuilds any single library.

### Investigation archive

[investigation/](investigation) preserves the static checks, Unicorn replays, early prototypes, and camera session logs that led to this design.

### Next steps

- Confirm portrait clip scaling on the rear screen (already admitted by the guard in emulation).
