# A7 IV 6.02 固件结论 | Findings about the A7 IV 6.02 firmware

[中文](#中文) · [English](#english)

## 中文

这些是实验确认的事实，每条都有标签。“实测”表示由相机视频、相机读回或字节比对得出。“仿真”表示由 Unicorn 运行固件代码得出。“静态”表示只来自反汇编。地址只适用于 6.02。`appFw.so` 和 `libmpr.so` 的地址是 ELF 虚拟地址。`av-cam` 地址是 `firmware/av-cam.image.bin` 中的偏移。CP 地址按 `CPAPP-B.BIN` 加载到 0x108000 计算。

### 传感器驱动模式

- 静态。NTSC 全画幅 4K 29.97p 使用驱动模式 0x880，也就是 PAL 25p 所用的模式。它的 60 Hz 时序行为 HMAX 488、VMAX 2460，50 Hz 时序行为 HMAX 488、VMAX 2950。模式 0x8c0 只用于 23.98p。
- 静态。每个驱动模式按制式各存一份驱动参数记录。模式 0x880 的 NTSC 与 PAL 记录在 +0xb8、+0xe8 和 +0xec 处不同，所以为一种制式构建的设计在另一种制式上会拒绝写入。
- 实测。开放画幅读出占 2382 个行周期。29.97p 一帧有 2460 行，剩 78 行，约 1.06 ms。每段 29.97p 开放画幅视频的 RTMD 读出时间，即标签 e518，都是 31,683 µs。
- 静态。模式 0xae0 负责 1080p 100p 和 120p。把它移到寄存器矩阵第 8 列，即 3×3 模式 0xb20 所用的列，并使用 0xae1 的 PAL 时序行 HMAX 489、VMAX 1472，得到 100.03p。RTMD e518 从 6503 µs 变为 8925 µs。
- 实测。PAL HD 100p 的两种码率共用传感器模式 0xae0。APS-C 设置不会改变它。因此没有菜单项能开关 HQ 读出。
- 仿真。驱动模式表里有两个 2×2 合并模式。0x5002 用寄存器矩阵第 2 列，读出整个传感器 3504×2336，ADC 代码 11（与 0xae0 相同），HMAX 356，VMAX 3374，即 59.94p 取景。0x5004 用第 10 列，读出居中的 2304×1536。按每行 4.95 µs 算，100p 一帧最多读约 1942 行。用 `tools/emu/emu_drvparam.py a7iv_602` 复现，列号见 0xfb401c 的列映射表。

### 编码器

- 静态。av-cam 编码描述符从 0x383c0c 减 5 × 0x90 处开始，每 0x90 字节一个。[desc.py](tools/firmware/desc.py) 读取它们。
- 实测。PAL XAVC S HD 100p 100M 使用描述符 #11 和 profile 51。最初猜测的描述符 #66 不是相机实际使用的，它的 SPS level 和 tick 值与视频不符。
- 实测。把描述符 #11 改为 AVC High 4:2:2 10-bit 后，1920×1080 100p 录出 `yuv422p10le`。短视频不需要改动链路中的其他部分。
- 静态。开放画幅设计修改的每个 25p 描述符，都有一个对应的 29.97p 描述符，36 个字中除了帧率代码和 profile 键之外完全相同。[gen30.py](experiments/og-30p/scripts/gen30.py) 据此生成 29.97p 设计。
- 实测。Imola2 双核 H.264 编码器与 `libmpr.so` 在 29.97p 下接受 5184×3456，步长 7776，半高 1728，像素速率 536.9 Mpx/s。两段 300 Mb/s AVC High 4:2:0 8-bit 样片 C0840 共 375 帧，C0841 共 195 帧，均以零解码错误和零重复帧通过 `ffmpeg -xerror` 全帧解码，RTMD e518 为 31,683 µs。
- 静态。CP 后级条带选择器 0x430d5c 与 `ispParallel` 分发函数 0x460894 只支持 1、2、4 条带，没有 3 条带模式。输出宽度超过双条带上限 4928 像素后，CP 必须运行 4 条带，即把 0x143c9b8 设为 3。
- 实测。CP 4 条带规划器 0x460920 与下游 TDL、DST、VFX4B、SRC 驱动原生支持非等宽条带。原厂视频路径在 5184×3456 下于 0x14512e0 报错误码 0x01000005。原因是 0x447100 把 `src_on[1]` 到 `src_on[3]` 固定设为 1 并把主输出尺寸复制到未使用的输出槽，而 0xa27698 只对前 `num_output` 个输出做 32 像素对齐，导致未用的 SRC2 收到 1296 并在 0x45eb80 失败。把 0x44718a 从 0x02 改为 0x04，把 0x4471a6 从 0x03 改为 0x04，配合 0x6ccdbf 生成的 2592 加 2592 对称 SplitEE，实机 0x1450d70 写出 1312、1280、1280、1312 四条带且错误码为 0，C0841 全画幅无接缝。
- 实测。5760×3840 29.97p 重复帧来自原厂 `upm.ko` `MOVIE_03`（19）锁定 `AVB_HALF` 与 `pcie_i Gen1`。在 CFW `0.1.5` 下保持 Wi-Fi `AVB_FULL` 并通过 OSAL 队列 `0x8092026f` 子命令 `0x2c` 将 `pcie_i` 升至 Gen2 或 Gen3 后，4.0 s 短片 5760×3840（C0845、C0846）、6528×4288（C0847，交换 `av-cam 0x3838cc` `LD`/`ES`）与 6912×4608（C0850，CP DMM Layout `0x49` 重挂至 `0x712` 配 6×39.85 MB `0x5f2`）均以 AVC 4:2:2 10-bit 0/119 重复帧通过；原生 1:1 7008×4672（C0853，5.5 s / 165 帧，5×41.16 MB `0x5f2` 加 4 处 `StartVfx` `buf_w=7040` 步长修复以匹配 Imola2 64 像素 DMA 对齐）画面无错切（离线 MAE/重复帧未留档，>5.5 s 长录未测）。见 [og-7k30p](experiments/og-7k30p)。

### NTSC 与 PAL

- 实测。fpsswitch_v1 选 50p 后为 PAL 25p。切换后 level 18 读回 36 个位置全为原厂值，不能依赖 RAM 开机钩子。

- 静态。XAVC S 4K 菜单 0x530 从 0x40579f0 起，行偏移 0x34 是帧率枚举。0x1cd71b8 提交帧率，原厂制式确认在 0x21d5d84 和 0x21d5ffc 调用 0x276c4b4。

- 静态。`appFw.so` 通过 0x290a420 处唯一的 getter 读取 NTSC/PAL 设置，它读取 0x8003548 处的字，0 为 NTSC，1 为 PAL。它有 58 个调用点，大多在模式开始时复制这个值。
- 实测。在 NTSC 机身上让 getter 返回 PAL 后，菜单只显示 25p、50p 和 100p，PAL 视频可以回放。这种状态下传感器是否以 50 Hz 运行，还没有测量。
- 静态。CP 根据自己在驱动参数对象 +0xc 处的制式字节选择 60 Hz 或 50 Hz 驱动记录。所以 NTSC 机身上录的 50p 可能仍按 59.94 计时。
- 实测。设为 PAL 的相机完全无法回放 29.97p 视频。任何回放测试前都先确认制式。

### 回放

- 仿真。宽 AVC 视频显示“无法显示”，来源是 `libmpr.so` 0x2256fc 处的 AVC profile 选择器。宽度超过 1440 时，它只接受 3840、4096 和 1920，其他宽度返回错误 3。随后应用层打开对话框 `dlg_ply034`。高度、XML、`tkhd` 和 SPS level 都不参与判断。
- 仿真。`libmpr.so` 0x10ccec 处的流分类器对不认识的宽度返回属性 0，随后 av-cam 报 INPUT_VIDEO_ERROR。
- 静态。大于 4096×2160 的解码帧使用 DMM 单元 0x498，共三条记录，每条 30,824,400 字节。输出格式 0xa（8-bit）和 0xe（10-bit）每像素 1.5 字节，格式 0xd 每像素 1.25 字节。5760×3840 按每像素 1.5 字节需要 33,177,600 字节，多出 2,353,200 字节。
- 实测。宽 8-bit 视频改用 5-bit 压缩格式 0x9 后，可以放进单元 0x498。5760×3840 8-bit 视频用它可以播放。按同样的算法，能放下的最大偶数尺寸是 6144×4012，这一点只在仿真中检查过。
- 实测。`appFw.so` 0x2e2a29c 和 0x2e2a32c 拒绝另一制式帧率的视频。改这两个分支后，NTSC 相机可以回放 PAL 视频，速度和声音都正常。

### 写相机内存

- 实测。不冷启动直接修改开放画幅输出尺寸和编码设置，曾导致一次画面损坏。CP 日志显示 0x432342 处 data abort，“S-Ele Refresh ng force exception”。换开放画幅尺寸前请冷启动。
- 实测。USB 读回只能确认内存内容，不能说明读出、编码或帧节奏。请用 [tools/clip](tools/clip) 检查录下的视频。
- 实测。在 5760×3840 29.97p 下，每帧哈希都不同，时间戳也正确，但约一半的帧与前一帧几乎没有差别。哈希不同不代表画面在动。[verify_take.py](tools/clip/verify_take.py) 会检查冻结帧序列。

### RTMD 元数据

- 实测。标签 e518 是传感器读出时间，单位 µs。标签 e523 是 AE 增益，ISO 100 时为 0。标签 8108 到 810c 是曝光设置。只在 8108 到 810c 一致时比较视频。

## English

Facts these experiments established. Each one is labeled. Measured means a camera clip, a camera read-back or a byte comparison showed it. Emulated means a Unicorn run of the firmware code showed it. Read means it comes from disassembly alone. Addresses are for firmware 6.02 only. `appFw.so` and `libmpr.so` addresses are ELF virtual addresses. `av-cam` addresses are offsets in `firmware/av-cam.image.bin`. CP addresses are in `CPAPP-B.BIN` loaded at 0x108000.

### Sensor drive modes

- Read. NTSC full-frame 4K 29.97p uses drive mode 0x880, the mode PAL uses for 25p. Its 60 Hz timing row is HMAX 488, VMAX 2460. Its 50 Hz row is HMAX 488, VMAX 2950. Mode 0x8c0 is 23.98p only.
- Read. Each drive mode has a stored drive-parameter record per region. The NTSC and PAL records of mode 0x880 differ at +0xb8, +0xe8 and +0xec, so a design built for one region refuses to write on the other.
- Measured. The open gate readout takes 2382 line periods. At 29.97p the frame has 2460, which leaves 78 lines, about 1.06 ms. The RTMD readout time (tag e518) of every 29.97p open gate clip is 31,683 µs.
- Read. Mode 0xae0 serves 1080p 100p and 120p. Moving it to register-matrix column 8, the column of the 3×3 mode 0xb20, with the PAL timing row of 0xae1 (HMAX 489, VMAX 1472) gives 100.03p. RTMD e518 goes from 6503 to 8925 µs.
- Measured. One sensor mode, 0xae0, serves both PAL HD 100p bitrates. The APS-C setting does not change it. So no menu item can switch the HQ readout on and off.
- Emulated. The drive-mode tables hold two 2×2 binning modes. 0x5002 uses register-matrix column 2 and reads the whole sensor as 3504×2336, ADC code 11 (as 0xae0), HMAX 356, VMAX 3374, a 59.94p live-view mode. 0x5004 uses column 10 and reads a centred 2304×1536. At 4.95 µs per row a 100p frame fits at most about 1942 rows. Reproduce with `tools/emu/emu_drvparam.py a7iv_602`; the column map is at 0xfb401c.

### Encoder

- Read. The av-cam encoder descriptors start at 0x383c0c minus 5 × 0x90, one descriptor every 0x90 bytes. [desc.py](tools/firmware/desc.py) reads them.
- Measured. PAL XAVC S HD 100p 100M uses descriptor #11 with profile 51. Descriptor #66, the first guess, is not the one the camera uses. Its SPS level and tick values do not match the clips.
- Measured. Changing descriptor #11 to AVC High 4:2:2 10-bit records 1920×1080 100p as `yuv422p10le`. Nothing else in the chain needed a change for a short clip.
- Read. Each 25p descriptor the open gate designs change has one 29.97p sibling that matches in all 36 words except the rate code and the profile key. [gen30.py](experiments/og-30p/scripts/gen30.py) uses that to derive the 29.97p designs.
- Measured. The Imola2 dual-core H.264 encoder and `libmpr.so` accept 5184×3456 at 29.97p, with stride 7776, half-height 1728, and a pixel rate of 536.9 Mpx/s. Two 300 Mb/s AVC High 4:2:0 8-bit clips, C0840 with 375 frames and C0841 with 195 frames, passed `ffmpeg -xerror` full decode with zero errors, zero repeated frames, and RTMD e518 equal to 31,683 µs.
- Read. The CP post-ISP stripe selector at 0x430d5c and the `ispParallel` dispatcher at 0x460894 accept only 1, 2, or 4 stripes. There is no 3-stripe mode. Above the 2-stripe limit of 4928 pixels, CP runs 4 stripes with 0x143c9b8 set to 3.
- Measured. The CP 4-stripe planner at 0x460920 and the downstream TDL, DST, VFX4B, and SRC drivers support unequal stripe widths. Stock movie mode fails at 5184×3456 with error code 0x01000005 at 0x14512e0. Function 0x447100 sets `src_on[1]` through `src_on[3]` to 1 and copies output 0 into unused slots, while 0xa27698 aligns only the first `num_output` slots to 32 pixels. Unused SRC2 then receives an unaligned width of 1296 and fails at 0x45eb80. Changing 0x44718a from 0x02 to 0x04 and 0x4471a6 from 0x03 to 0x04 aligns all four slots. With a symmetric 2592 plus 2592 SplitEE descriptor from 0x6ccdbf, the camera writes 1312, 1280, 1280, and 1312 to 0x1450d70 with error code 0, and clip C0841 renders to pixel 5183 with no stripe seams.
- Measured. The 5760×3840 29.97p frame-repeat ceiling comes from stock `upm.ko` `MOVIE_03` (19) locking `AVB_HALF` and `pcie_i Gen1`. Under CFW `0.1.5` with Wi-Fi `AVB_FULL` and `pcie_i` raised to Gen2 or Gen3 via OSAL queue `0x8092026f` subcommand `0x2c`, 4.0 s AVC 4:2:2 10-bit clips at 5760×3840 (C0846), 6528×4288 (C0847, swapping `av-cam 0x3838cc` `LD`/`ES`), and 6912×4608 (C0850, reparenting CP DMM Layout `0x49` to `0x712` with 6×39.85 MB `0x5f2`) had 0/119 holds; native 1:1 7008×4672 (C0853, 5.5 s, 165 frames, 5×41.16 MB `0x5f2` plus 4-site `StartVfx` `buf_w=7040` for Imola2 64-px DMA alignment) played unsheared (offline MAE/hold log not archived; >5.5 s untested). See [og-7k30p](experiments/og-7k30p).

### NTSC and PAL

- Measured. Selecting 50p with fpsswitch_v1 landed on PAL 25p. Level 18 then found all 36 sites stock. RAM boot hooks cannot be relied on across this switch.

- Read. XAVC S 4K menu 0x530 starts at 0x40579f0. Row offset 0x34 holds the rate enum. 0x1cd71b8 submits the rate. Stock region confirmations call 0x276c4b4 at 0x21d5d84 and 0x21d5ffc.

- Read. `appFw.so` reads the NTSC/PAL setting through one getter at 0x290a420, which loads the word at 0x8003548 (0 is NTSC, 1 is PAL). It has 58 callers. Most copy the value when a mode starts.
- Measured. Making the getter return PAL on an NTSC camera shows only the 25p, 50p and 100p menu entries, and PAL clips then play. Whether the sensor runs at 50 Hz in that state is not measured.
- Read. The CP picks the 60 Hz or 50 Hz stored drive record from its own region byte at drive-parameter object +0xc. So a 50p recording on an NTSC camera may still be clocked at 59.94.
- Measured. A camera set to PAL cannot play 29.97p clips at all. Check the region before any playback test.

### Playback

- Emulated. "Unable to display" on wide AVC clips comes from the AVC profile selector at `libmpr.so` 0x2256fc. Above 1440 wide it accepts only 3840, 4096 and 1920, and returns error 3 for any other width. The application then opens dialog `dlg_ply034`. Height, XML, `tkhd` and the SPS level play no part.
- Emulated. The stream classifier at `libmpr.so` 0x10ccec returns property 0 for widths it does not know, and av-cam then reports INPUT_VIDEO_ERROR.
- Read. Decoded frames above 4096×2160 use DMM unit 0x498, which holds three records of 30,824,400 bytes each. Output format 0xa (8-bit) and 0xe (10-bit) take 1.5 bytes per pixel. Format 0xd takes 1.25. A 5760×3840 frame at 1.5 bytes per pixel needs 33,177,600 bytes, which is 2,353,200 too many.
- Measured. Selecting the 5-bit compressed format 0x9 for wide 8-bit clips fits them into unit 0x498. 5760×3840 8-bit clips play with it. By the same arithmetic the largest even frame that fits is 6144×4012, which only the emulator has checked.
- Measured. `appFw.so` 0x2e2a29c and 0x2e2a32c refuse clips whose frame rate belongs to the other region. Changing those two branches lets an NTSC camera play PAL clips with correct speed and sound.

### Writing to camera memory

- Measured. Changing the open gate output size and encoder settings without a cold boot corrupted the image once. The CP log showed a data abort at 0x432342, "S-Ele Refresh ng force exception". Cold boot between open gate sizes.
- Measured. A USB read-back confirms only RAM contents. It says nothing about readout, encoding or cadence. Check the recorded clip with [tools/clip](tools/clip).
- Measured. At 5760×3840 29.97p, every frame has a distinct hash and correct timestamps, yet about half of the frames barely differ from the previous one. Distinct hashes do not prove motion. [verify_take.py](tools/clip/verify_take.py) checks for frozen runs.

### RTMD metadata

- Measured. Tag e518 is the sensor readout time in µs. Tag e523 is AE gain, 0 at ISO 100. Tags 8108 to 810c hold exposure settings. Compare clips only when 8108 to 810c match.
