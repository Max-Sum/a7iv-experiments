# A7 IV 整数 30/60/120 fps 可行性 | Integer 30/60/120 fps feasibility

## 中文

**结论（推断）**。6.02 固件存在可调查的实现路径。要实现原生整数帧率，须让实际曝光节奏和录像时间轴使用同一整数速率。离线结果确认两条路径存在，尚未确认硬件帧同步能否切到目标频率。

**传感器（静态、模拟）**。用 [驱动参数模拟器](../../../tools/emu/emu_drvparam.py) 读取 Sony 6.02 的 CP 时序表，分别替换 60 Hz 行中的两组 HMAX/VMAX。三个候选均通过参数计算，新数值出现在记录的 +0x24/+0x28 和 +0x30/+0x34，计算器也重新生成依赖字段。

| 目标模式 | CP 模式 / 时序行地址 | 原厂 HMAX × VMAX | 候选 HMAX × VMAX | 候选假设的有效时钟 |
|---|---|---:|---:|---:|
| 全画幅 4K 30 | 0x880 / 0xc98b88 | 488 × 2460 | 480 × 2500 | 36 MHz |
| Super 35 4K 60 | 0x821 / 0xc98cd8 | 356 × 3374 | 375 × 3200 | 72 MHz |
| 1080p 120 | 0xae0 / 0xc98bb8 | 357 × 1680 | 375 × 1600 | 72 MHz |

**时钟（推断）**。按有效时钟 ÷ (HMAX × VMAX) 算，上述候选在假设下恰好是整数。把同一假设用于原厂三行，会算出 29.9880、59.9429、120.0480 fps，与标称的 30000/1001、60000/1001、120000/1001 不完全吻合。可能还有时钟选择或帧同步约束。模拟只运行驱动参数计算器，无法验证硬件采用的时钟、消隐是否足够或实际曝光间隔。三个候选都只能作为离线探针。[Sony 原厂帧率](https://helpguide.sony.net/ilc/2110/v1/en/contents/TP1000640834.html)

**录像（反汇编）**。Sony 6.02 的 `libmpr.so+0x2c9378`（`ConvertFrameRateToNumerAndDenom`）为这三个档位返回 30000、60000、120000，并共用分母 1001。PAL 25/50/100 和整数 24 的分支可返回分母 1。整数有理数已有表示方式。须继续追踪录像实际使用的调用点、编码时序和 MP4 样本间隔，单一转换函数不足以覆盖录像链。

**现成对照（实测文件、推算时序）**。PAL 100p 的替代传感器时序曾被估算为 100.03p。对应成片 C0809/C0810 仍有 10 ms 的 PTS 间隔和等长音视频。实验没有测真实曝光间隔。RTMD e518 是读出时间元数据。[时序实验](../../pal-100p-readout/README.md) · [文件验证](../../pal-100p-10bit/log.zh.md#l50)

**判定方法**。先用原厂全画幅 4K 30p 建立光学基线，再追踪 6.02 驱动记录到帧同步源的选择。用独立时钟驱动的光学目标测实际曝光间隔，同时检查整数 PTS、音频同步和重复或丢帧。整数与分数速率相差 0.1%，一分钟会累计约 60 ms。单纯比较容器帧率无法判定采集是否加快。

## English

**Conclusion (inferred).** Firmware 6.02 has a plausible implementation path. Native integer recording requires the exposure cadence and recording timeline to run at the same integer rate. Offline work identifies both paths. Switching the hardware frame synchronization to the target frequency remains unverified.

**Sensor (read and emulated).** The [drive-parameter emulator](../../../tools/emu/emu_drvparam.py) ran the Sony 6.02 CP calculator with both HMAX/VMAX pairs substituted in each 60 Hz row. All three calculated successfully. The new values appeared at record offsets +0x24/+0x28 and +0x30/+0x34, and the calculator regenerated dependent fields.

| Target | CP mode / timing row address | Stock HMAX × VMAX | Candidate HMAX × VMAX | Assumed effective clock |
|---|---|---:|---:|---:|
| Full-frame 4K 30 | 0x880 / 0xc98b88 | 488 × 2460 | 480 × 2500 | 36 MHz |
| Super 35 4K 60 | 0x821 / 0xc98cd8 | 356 × 3374 | 375 × 3200 | 72 MHz |
| 1080p 120 | 0xae0 / 0xc98bb8 | 357 × 1680 | 375 × 1600 | 72 MHz |

**Clock (inferred).** Effective clock divided by HMAX × VMAX yields the integer targets under those assumptions. The same model applied to the stock rows yields 29.9880, 59.9429, and 120.0480 fps, which differ from 30000/1001, 60000/1001, and 120000/1001. Clock selection or frame synchronization may impose additional constraints. The emulator runs the calculator only. It cannot determine the hardware clock, blanking margin or exposure cadence. Use these candidates as offline probes. [Sony stock rates](https://helpguide.sony.net/ilc/2110/v1/en/contents/TP1000640834.html)

**Recording (disassembled).** Sony 6.02's `libmpr.so+0x2c9378` (`ConvertFrameRateToNumerAndDenom`) returns numerators 30000, 60000 and 120000 with a shared denominator of 1001. PAL 25/50/100 and integer 24 have denominator-1 branches. Integer rationals are representable. Recording call sites, codec timing and MP4 sample durations still need tracing.

**Existing comparison (measured file timings and estimated sensor timing).** The alternate PAL 100p row was estimated at 100.03p. Clips C0809/C0810 still show 10 ms PTS spacing and equal video and audio duration. Actual exposure intervals were unmeasured. RTMD e518 reports readout duration. [Timing experiment](../../pal-100p-readout/README.md) · [Clip verification](../../pal-100p-10bit/log.zh.md#l50)

**Pass criteria.** Establish a stock full-frame 4K 30p optical baseline, then trace the 6.02 drive record to selection of the frame sync source. Measure exposure spacing with an independently clocked optical target and check integer PTS, audio sync and repeated or dropped frames. The integer and fractional rates differ by 0.1%, which accumulates to about 60 ms per minute. Container timings alone cannot establish the exposure cadence.
