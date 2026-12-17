# Sony A7 IV 6.02 机内回放补丁参考

本页记录固件 6.02 机内回放补丁的精确地址、字节、校验和、格式表、容量边界与验证命令。原理与取舍见 [architecture.zh.md](architecture.zh.md)，操作步骤见 [run-on-camera.zh.md](run-on-camera.zh.md)。

## 补丁设计总览

所有补丁均为纯 RAM 写入，冷启动（拔电池 10 秒）或执行 `undo` 后完全恢复。

| 设计名 | 目标二进制 | Helper 级别 | 修改位点数 | 作用 |
|---|---|---|---:|---|
| `ogpb_lm_v1` | `libmpr.so` | 18, 19, 20 | 14 | 流分类器扩展、AVC 与 HEVC 宽度放行、几何与 `0x498` 缓冲守卫 |
| `ogpb_fmt_v1` | `av-cam` 页 `0x20f000` | 29, 30 | 8 | 按分辨率类别与位深选择 YC `OutputFormat` |
| `ogpb_meta_v1` | `av-cam` 页 `0x233000` | 29, 30 | 1 | 让 8K 类 8-bit 与 10-bit 统一向显示端报告压缩比 `5` |
| `ogpb_reg_v1` | `appFw.so` 页 `0x2e2a000` | 18, 19, 20 | 2 | 解锁 NTSC 与 PAL 双向跨制式回放拦截 |

## 精确补丁位点

### `ogpb_lm_v1`（`libmpr.so`）

生成脚本为 [gen.py](../gen.py)，头文件为 [expected_mp_ogpb_lm_v1.h](../headers/expected_mp_ogpb_lm_v1.h.spec.json)。

| ELF VA | 作用 | 原厂指令 | 补丁指令 |
|---:|---|---|---|
| `0x10cd28` | `721..1439`（不含 800 与 1280）归入 1080p 类 | `b.ne #0x10cd14` | `b.ne #0x10cf0c` |
| `0x10cd68` | `1441..3839`（不含 1920 与 2048）归入 4K 类 | `b.ne #0x10cd14` | `b.ne #0x10ce5c` |
| `0x10cda8` | `3841..7680`（不含 4096）归入 8K 类 | `b.ne #0x10cd14` | `b.hi #0x10cd14` |
| `0x225728..0x225cb8` | 非标准宽度跳入共享几何与缓冲守卫（共 11 处） | 见头文件 | 检查偶数、`64<=w<=7680`、`64<=h<=4320`、`align64(w)*h<=24659520` |

### `ogpb_fmt_v1`（`av-cam` 页 `0x20f000`）

生成脚本为 [gen.py](../gen.py)，头文件为 [expected_ad_ogpb_fmt_v1.h](../headers/expected_ad_ogpb_fmt_v1.h.spec.json)。数据守卫位于 `0xbaceec`（`0a 1e e0 10 01 02`）。

| 分辨率类别 | 位深字段 | `OutputFormat` | 压缩比 | 每像素字节 | 状态 |
|---|---:|---:|---|---:|---|
| 非 8K（1080p、4K、3840x2560） | `0`（8-bit） | `0xa` | 6-bit（`6/4`） | 1.50 | 原厂 |
| 非 8K（1080p、4K、3840x2560） | `1`（10-bit） | `0xe` | 6-bit（`6/4`） | 1.50 | 原厂 |
| 8K 类（宽度 `4097..7680`） | `0`（8-bit） | `0x9` | 5-bit（`5/4`） | 1.25 | 补丁（已实机验证） |
| 8K 类（宽度 `4097..7680`） | `1`（10-bit） | `0xd` | 5-bit（`5/4`） | 1.25 | 原厂（已实机验证） |

非法位深（`> 1`）与 HEIF 路径保持原厂逻辑不变。

### `ogpb_meta_v1`（`av-cam` 页 `0x233000`）

生成脚本为 [gen.py](../gen.py)，头文件为 [expected_ad_ogpb_meta_v1.h](../headers/expected_ad_ogpb_meta_v1.h.spec.json)。

| VA | 原厂字节 | 原厂指令 | 补丁字节 | 补丁指令 |
|---:|---|---|---|---|
| `0x233094` | `41 03 00 54` | `b.ne #0x2330fc` | `1f 20 03 d5` | `nop` |

### `ogpb_reg_v1`（`appFw.so` 页 `0x2e2a000`）

生成脚本为 [gen.py](../gen.py)，头文件为 [expected_mp_ogpb_reg_v1.h](../headers/expected_mp_ogpb_reg_v1.h.spec.json)。守卫位于 `0x2e2a288`（16 字节）与 `0x2e2a31c`（16 字节）。

| ELF VA | 路径 | 原厂字节 | 原厂指令 | 补丁字节 | 补丁指令 |
|---:|---|---|---|---|---|
| `0x2e2a29c` | NTSC 模式播 PAL 帧率 | `e1 00 00 54` | `b.ne #0x2e2a2b8` | `01 05 00 54` | `b.ne #0x2e2a33c` |
| `0x2e2a32c` | PAL 模式播 NTSC 帧率 | `21 01 00 54` | `b.ne #0x2e2a350` | `81 00 00 54` | `b.ne #0x2e2a33c` |

## `0x498` 缓冲区容量表

`0x498` 单帧缓冲容量为 `30,824,400` 字节。5-bit 压缩格式按 `align64(W) * H * 5 / 4` 计算帧大小，且要求宽和高均为偶数。

| 分辨率 | 帧大小（字节） | 余量或缺口 | 守卫结果 | 验证状态 |
|---|---:|---:|---|---|
| 3840x2560 | 14,745,600（4K 类 `6/4`） | +16.08 MB | 放行 | 已实机验证（10-bit） |
| 4992x3328 | 20,766,720 | +10.06 MB | 放行 | 已实机验证（10-bit） |
| 5248x3456 | 22,671,360 | +8.15 MB | 放行 | 已实机验证（10-bit 原版 L6.1） |
| 5376x3584 | 24,084,480 | +6.74 MB | 放行 | 已实机验证（10-bit 原版 L6.1） |
| 5760x3840 | 27,648,000 | +3.18 MB | 放行 | 已实机验证（8-bit 与 10-bit，S 与 HS，含 PAL 25p） |
| 6144x3968 | 30,474,240 | +0.35 MB | 放行 | 已实机验证（PAL 25p 10-bit） |
| 6144x4012 | 30,812,160 | +12.2 KB | 放行（偶数精确上限） | 已在 Unicorn 模拟验证 |
| 6144x4013 | 30,819,840 | 奇数高 | 拦截（返回错误 `3`） | 已在 Unicorn 模拟验证 |
| 6144x4014 | 30,827,520 | -3.1 KB | 拦截（返回错误 `3`） | 已在 Unicorn 模拟验证 |
| 6144x4096 | 31,457,280 | -633 KB | 拦截（返回错误 `3`） | 已在 Unicorn 模拟验证 |
| 6528x4224 | 34,467,840 | -3.64 MB | 拦截（返回错误 `3`） | 已在 Unicorn 模拟验证 |
| 7008x4672 | 41,113,600 | -10.29 MB | 拦截（返回错误 `3`） | 已在 Unicorn 模拟验证 |

## 编译产物与 SHA-256

全部 10 个二进制位于 [libs/](../libs/)，清单见 [SHA256SUMS.txt](../libs/SHA256SUMS.txt)。

| 文件 | SHA-256 |
|---|---|
| `libJit_level18_ogpb_lm_v1.so` | `a0bea1979c2293536dd2ea8447f6d90f4c697835b1943dfd31f77d21e070d6ad` |
| `libJit_level19_ogpb_lm_v1.so` | `11987227ec2cbbbdefffd0c3e3e248cfdc7b6e594c3e7219215b0402a785d1a6` |
| `libJit_level20_ogpb_lm_v1.so` | `eb628bd8ba12d9ee7cc077947df733b33f78fea60b4110a42a63dee12ccffc0c` |
| `libJit_level29_ogpb_fmt_v1.so` | `7c81d8efd3cb006c9c36a8a32329f8139d0dadb08e70eeff79bc7c261e28bbbb` |
| `libJit_level30_ogpb_fmt_v1.so` | `c8c54b2b2a9780ef7ffd1804895d0bc446c56528b0447b88e2c72a510491907e` |
| `libJit_level29_ogpb_meta_v1.so` | `1868915b22a5f3bc2c5376171fda32bcf9446dc99d4f78240cfeda3f33f4437d` |
| `libJit_level30_ogpb_meta_v1.so` | `3d7fc487445efd2f25d3c7551da44f02ff73f30f21b739378523a3c8b7d57d9f` |
| `libJit_level18_ogpb_reg_v1.so` | `8ca806b44b9bba9daff83a44f67cc63c1f66faa04e650e8efc7c4f0cd173cb3b` |
| `libJit_level19_ogpb_reg_v1.so` | `c043b5b310d5802ad5967f6ac2e33fa99919a0689f68330b4292046fa8ce8664` |
| `libJit_level20_ogpb_reg_v1.so` | `b8ef3a301b49cd74386a2c06f14db7837b6ca6d5672c5789f7a1a32c37181a2b` |

## 离线复现与验证命令

在仓库根目录下运行以下命令，可重新生成全部 4 个头文件并复现全部 Unicorn 验证（`gen.py` 共 28+8+26 项功能测试，`test_emu.py` 共 24 项 helper 测试）。

```sh
	.venv/bin/python experiments/og-playback/gen.py
	.venv/bin/python experiments/og-playback/test_emu.py
```
