# 原厂 4K 菜单内全画幅 60p/50p（待实机验证） | Stock-menu 4K 60p/50p full frame (planned)

[中文](#中文) · [English](#english)

## 中文

> 状态：待实机验证（仅静态分析与规约）。本目录只包含基于官方 ILCE-7M4 6.02 固件的静态反汇编分析、安全状态机规约与离线地址校验脚本。尚未在相机上运行任何写入、测试或录制。

### 目标

在合入永久自定义固件之前，先以纯 RAM 实验验证在原厂视频菜单 `XAVC S 4K` 与 `XAVC HS 4K` 中直接以无裁切全画幅运行 60p / 50p，由原厂 `APS-C S35 拍摄`（`PRM 0x5aa`）控制全幅或裁切切换：

- `APS-C S35 = 关 (2)`：4K 60p/50p 走全画幅 `0x5002` 管线。
- `APS-C S35 = 自动 (1)` 且安装全画幅镜头（`PRM 0x31e == 1`）：4K 60p/50p 走全画幅 `0x5002` 管线。
- `APS-C S35 = 开 (0)` 或 `自动 (1)` 搭配 APS-C 镜头（`PRM 0x31e == 0`）：保持原厂 APS-C 4K 60p/50p（驱动模式 `0x821`）。

### 前置条件

本实验不能在纯原厂 CP 上独立运行。相机侧的 CP、MPR 与 AVCAM 必须已具备 R359/7.29 全画幅 4K60/50p 数据通路（来自 `sony-a7m4-custom-firmware` 方法 12，或等效的 RAM 载入版本）：

- CP（`CPAPP-B.BIN`）提供 `0x5002`（`3504×2336` 1:1 全幅视频 SGC `0x001113b4`）、双核 `SRC1` 实时缩放（`IMYCO0` `3840×2160` 加 `IMYCO1` `3824×2160` 16 px 右边界）、DMM 延迟释放锁（`0xa329ee`）、Active EIS `UPM` 对齐，以及全幅激活标志 `*(u32*)0x00116ae0`。
- MPR 与 Infra（`libmpr.so`、`libInfraAvbbc.so`）提供 R357 全部 7 组 AVC/HEVC 60p/50p 校验放行与 R333 私有 ACK 通路。
- AVCAM（`av-cam.bin`）提供 R344 LIRO RTOS 帧身份表 CPU 锁，以及 7.00 `FF Proxy SRC0` 4 处分支钩子（独立代理缓冲池 `0x487`）。

原因（静态）。官方 6.02 `CPAPP-B.BIN` 的 IMX510 30 模式表（`0x00c98330`）包含 `0x821`（APS-C 4K 60p/50p）和 `0x5002`，不存在 `0x820` 或 `0x2820` 全画幅 4K 60p/50p 传感器驱动模式。若仅在 AP 侧解除裁切而 CP 侧没有 `0x5002` 加 `SRC1` 数据通路，CP 会立即致命崩溃。

### 已验证边界与待测范围

| 层面 | 证据标签 | 当前结论 |
|---|---|---|
| R359/7.29 底层 `0x5002`+`SRC1`+`FF Proxy` 管线（独立菜单 `0x1606`/`0x1607`） | 实测（外部基线） | 已在 `sony-a7m4-custom-firmware` 方法 12 独立菜单路径实机验证 60p/50p 零丢帧、Active EIS 与真代理。本实验仅复用该数据通路，不将其等价于原厂菜单接入已通过。 |
| 6.02 `appFw.so` `PRM 0x5aa` / `0xe4` / `0x31e`、UI 封装、发送器与 HAITA 规则表 | 静态 | 全部地址、指令、偏移与字符串已由 [scripts/verify_addresses.py](scripts/verify_addresses.py) 离线断言通过。 |
| 6.02 `CPAPP-B.BIN` `0xa1c7d0` 至 `0xa1c8ec` 致命崩溃路径与 `0x00c98330` 缺 `0x820`/`0x2820` | 静态 | 已由 [scripts/verify_addresses.py](scripts/verify_addresses.py) 离线断言通过。 |
| 原厂菜单 `XAVC S 4K` / `XAVC HS 4K` 解禁 `PRM 0x5aa`、安全时序状态机及全矩阵切换 | 待测 | 尚未构建 RAM 补丁，尚未上机运行，尚未产出任何测试片段。 |

### 6.02 已核验地址与机制（静态）

所有 `appFw.so` 地址为 ELF 虚拟地址；所有 `CPAPP-B.BIN` 地址按平铺基址 `0x108000` 计算。以下地址均由 [scripts/verify_addresses.py](scripts/verify_addresses.py) 逐项核验：

#### 1. `appFw.so` 关键参数、UI 与命令发送器

| 模块 / 标识 | 6.02 虚拟地址 | 静态核验事实 |
|---|---|---|
| `PRM 0x5aa`（`setting_super_35mm`）值指针 | `0x28f5290`（`0x7fec918`） | 枚举表 `0x5784830`：`0 = ON`，`1 = AUTO`，`2 = OFF`。PRM 表项 `0x54c53c0`（`0x27ef8c0` 读 `[0x7fec918]`，`0x27ef8d8` 读 `[0x7fec920]`）。 |
| `PRM 0x5aa` 禁用元数据指针 | `0x28f52a4`（`0x7fec920`） | 字节偏移 `+0x14` = 菜单叶子禁用、`+0x15` = `ON (0)` 禁用、`+0x16` = `AUTO (1)` 禁用、`+0x17` = `OFF (2)` 禁用。 |
| `PRM 0x5aa` UI 禁用封装 | `0x1c7b214..0x1c7b2f0` | 4 个加锁读封装：`0x1c7b214`（叶槽 `0x5916030`，读 `+0x14`）、`0x1c7b2bc`（谓词表 `0x510d408[0x23b]` = `0x510e5e0`，读 `+0x15`）、`0x1c7b284`（`[0x23c]` = `0x510e5e8`，读 `+0x16`）、`0x1c7b24c`（`[0x23d]` = `0x510e5f0`，读 `+0x17`）。调度器 `0x1c9f054`。 |
| `toggle_super_35mm`（自定义键） | `0x2598470` | 加锁读 `0x28f5290`，比较 `w21 == 1 (AUTO)` 后分派 `0x2598368`（`0x41da`）或 `0x25983ec`（`0x41db`），并通知 `PRM 0x5aa`（`0x256c714`）。 |
| `set_super_35mm` | `0x25c9f90` | 调 `0x28f5290` 与 `0x28f52a4` 写入新值（`mov w1, #0x5aa`）并经 `0x1ca21a8` 提交。 |
| `PRM 0xe4`（`imager_frame_size`） | `0x28eb458`（`0x7fd7d80`） | 枚举表 `0x5773548`：`0 = FULL`，`1 = APSC`。元数据指针 `0x28eb46c`（`0x7fd7d88`）；PRM 表项 `0x54b6ea0`（`0x27e1fd8`）。 |
| `PRM 0x31e`（`lens_size`） | `0x27e7cdc`（`[0x7fe5838]`） | PRM 表项 `0x54bd980` 槽位 `+0x20`（`0x54bd9a0`）。枚举表 `0x5768350`：`0 = LENS_SIZE_APSC`，`1 = LENS_SIZE_FULL`。 |
| 辅助判定 PRM | `0x28f3ee0` / `0x28f3f58` / `0x28f3f80` / `0x28f5218` / `0x2909cc8` | `PRM 0x52c`（`0x7feaed0`：`6 = XAVC HS 4K`，`7 = XAVC S 4K`，`9 = XAVC S-I 4K`）；`PRM 0x52f`（`0x7feaf48`）与 `PRM 0x530`（`0x7feaf70`：`0 = 60p`，`1 = 50p`，`2 = 30p`，`3 = 25p`，`4 = 24p`）；`PRM 0x5a7` 代理（`0x7fec8b0`）；`exposure_mode`（`0x8002e68`）。 |
| `set_apsc_mode_i`（`CMD 0x40a2` 编码） | `0x35e5474` | 断言串 `0x4c13848` / `0x4c0efb4`：将 `(setting_super_35mm, temp_auto)` 编码为线字节（`0/ON -> 2`，`2/OFF -> 0`，`1/AUTO` 按 `w1` 编码为 `1/2/0`）。批量点 `0x35ee7c8`（`CMD 0x40a2` 构包 `0x35edd8c`）；单发封装 `0x359f74c` 调用 `0x35f86c0`。 |
| `set_imager_frame_size`（`CMD 0x40a3`） | `0x35a1d8c` 调用 `0x35f2dbc` | 断言串 `0x4c0ff58`；在 `0x35f2ddc` 写入 `CMD 0x40a3`，负载 `[x0+8]` 为 `0 = FULL` 或 `1 = APSC`。 |
| `set_setting_load` | `0x35a19f4` 调用 `0x35f3e14` | 退出回放（`mode1 = 0x00`）与 MR1/2/3 召回（`mode1 = 0x04`）的参数重载入口。 |

#### 2. HAITA 规则：为何禁止全局修改 `UE_PRM 0x065`

`appFw.so` 的 `UE_PRM` 名称表位于 `0x575dfe0`（共 3341 项，`0x0..0xd0c`）：

- `UE_PRM 0x065`（`0x575e308`）：`PRM_HAITA_model_diff_apsc_restriction_imager_frame_rate_in_file_format_4k`
- `UE_PRM 0x2c8`（`0x575f620`）：`PRM_HAITA_imager_frame_size_model_diff_apsc_restriction_imager_frame_rate_in_file_format_4k`
- `UE_PRM 0x828..0x82e`（`0x5762120..0x5762150`）：分别对应 `XAVC HS 4K`、`XAVC S 4K`、`XAVC S-I 4K`、`S&Q` 以及 `Timelapse`（HS/S/S-I 4K）在 `setting_super_35mm × frame_rate × file_format × exposure_mode × lens_size` 上的组合互斥规则。

直接全局修改 `UE_PRM 0x065` **不安全**。静态扫描 `0x575dfe0` 证实 `UE_PRM 0x065` 扇出至 **16 条** `PRM_HAITA_*` 规则，且被 `UE_PRM 0x7dd`（HDMI 4K）直接消费：

- **`XAVC S-I 4K` 与 `XAVC S-I DCI 4K`**（`UE_PRM 0x810`、`0x811`）：All-Intra 4K 60p/50p 无 `0x5002` 全幅编码通路，放开后将把 `CMD 0x40a3 = 0` 送入 CP 并触发致命崩溃。
- **S&Q**（`UE_PRM 0x80d`、`0x82b`）：不在 `0x5002` 支持范围内。
- **延时拍摄 Timelapse**（`UE_PRM 0x813`、`0x814`、`0x815`、`0x82c..0x82e`）：不在 `0x5002` 支持范围内。
- **自动构图 Auto Framing**（`UE_PRM 0x3d2`、`0x3d3`、`0x3d6`）：`fixed_camera_framing` 依赖 `0x065` 计算画幅与帧率约束。
- **HDMI 4K 输出限制**（`UE_PRM 0x7dd`，值串 `0x4e00b66` 含 `IMAGER_FRAME_RATE_OVER_60_50`）：无内录的 HDMI 4K60 输出未走 `0x5002` 管线。
- **全局画幅与 HD/曝光模式互斥**（`UE_PRM 0x2c8`、`0x59e`、`0x5a0`、`0x812`）。

因此，本实验不改动 `UE_PRM 0x065`，改为使用定向 UI 与适配器钩子。仅在普通视频模式、`XAVC S 4K (7)` 或 `XAVC HS 4K (6)`、60p/50p 且非录制状态下，在 `0x1c7b214..0x1c7b2f0`、`0x2598470`、`0x25c9f90` 解禁 `PRM 0x5aa`，并在 `0x35e5474`、`0x35ee7c8`、`0x359f74c`、`0x35a1d8c`、`0x35a19f4` 执行受控的 `CMD 0x40a2` 与 `CMD 0x40a3` 覆盖。所有其他模式保持原厂 HAITA 约束。

#### 3. CP 硬崩溃风险（`CPAPP-B.BIN` `0xa1c7d0` 至 `0xa1c8ec`）

在 `CPAPP-B.BIN` 的传感器模式选择函数 `0xa1c7d0` 中（`r5 = r0` 为画幅 `0 = FF, 1 = APSC`；`r4 = r1` 为档位 `3 = 4K 60p/50p`）：

1. 当 `r5 == 1 (APSC)` 且 `r4 == 3`：`0xa1c87a..0xa1c882` 查询模式 `0x821`（`bl 0x898332`），在原厂 IMX510 30 模式表（`0x00c98330`）中命中并正常返回。
2. 当 `r5 == 0 (FF)` 且 `r4 == 3`：`0xa1c8b8..0xa1c8e6` 按 `r8 == 2` 选择 `0x2820`（`0xa1c8c4`）或 `0x820`（`0xa1c8de`），调用 `bl 0x898332`。原厂 IMX510 表不含 `0x820` 也不含 `0x2820`，返回 `0`。
3. 随后 `0xa1c8ea`（`cbnz r0, #0xa1c90c`）不跳转，直接落入 `0xa1c8ec..0xa1c904`，以 `r0 = 0x00e46dbd`（`"FW: FATAL! %s:%d [0x%x,0x%x]"`）、`r1 = 0x00e4bfef`（`"GetInfo.cpp"`）、`r2 = 0x763`（`1891`）、`r3 = r4 (0x3)`、`[sp] = r5 (0x0)` 调用 `0xa32386`，触发 **`FW: FATAL! GetInfo.cpp:1891 [0x3,0x0]`** 硬崩溃。

因此，只要 CP 侧 `*(u32*)0x00116ae0 == 0`（未武装 `0x5002` 全幅通路），AP 在 4K 60p/50p 下向 CP 发送 `CMD 0x40a3 = 0 (FF)` 就会立即触发上述致命错误。

### 安全时序状态机

#### `want_ff` 判定谓词

```c
bool want_ff(void) {
    if (!is_normal_movie_mode()) return false;        // 仅普通视频模式，排除照片/S&Q/延时
    uint32_t fmt = *prm_52c_ptr;                      // 0x7feaed0
    if (fmt != 7u && fmt != 6u) return false;         // 仅 XAVC S 4K (7) / XAVC HS 4K (6)
    uint32_t fps = (fmt == 6u) ? *prm_52f_ptr         // 0x7feaf48
                               : *prm_530_ptr;        // 0x7feaf70
    if (fps > 1u) return false;                       // 仅 60p (0) 或 50p (1)
    uint32_t apsc = *prm_5aa_ptr;                     // 0x7fec918: 0=ON, 1=AUTO, 2=OFF
    if (apsc == 2u) return true;                      // APS-C 关 -> 全幅
    if (apsc == 1u) return (prm_31e_get() == 1u);     // 自动 + 全幅镜头 (1) -> 全幅；APS-C 镜头 (0) -> 裁切
    return false;                                     // apsc == 0 (开) -> 原厂裁切 0x821
}
```

#### 核心安全不变量

1. 进入不变量（ACK 先于 `CMD 0x40a3 = 0`）。在 `want_ff == true` 但尚未收到有效 ACK 确认 CP `*(u32*)0x00116ae0 != 0` 前，所有通往 CP 的裁剪与画幅发送点（`0x35e5474`、`0x35ee7c8`、`0x359f74c`、`0x35a1d8c`、`0x35a19f4`）必须保持 `CMD 0x40a3 = 1 (APSC)`（原厂安全回退 `0x821`）。只有在 ACK 确认后，才放行配对 `CMD 0x40a2 (OFF)` 与 `CMD 0x40a3 = 0 (FF)`。
2. 退出不变量（`CMD 0x40a3 = 1` 先于清除 `0x00116ae0`）。当相机处于 4K 60p/50p 且 `want_ff` 由 `true` 变为 `false`（例如菜单或自定义键切回 `APS-C 开`，或在 `自动` 下换装 APS-C 镜头，或切往 `XAVC S-I 4K`）时，AP 必须先发送 `CMD 0x40a2 (ON/AUTO)` 与 `CMD 0x40a3 = 1 (APSC)` 并等待 CP 落定，再撤销私有会话并将 `0x00116ae0` 归零。
3. 录制、回放与 MR 边界。
   - 录制中或写卡忙时冻结状态迁移，保持原厂对 `PRM 0x5aa` 的录制禁用。
   - 退出回放（`0x35a19f4` `mode1 = 0x00`）或召回 MR1/2/3（`mode1 = 0x04`）时，若 `0x00116ae0` 在离场期间已复位，必须先经 `ARMING_HOLD_APSC` 重新确认 ACK，严禁在未确认 `0x00116ae0 != 0` 前抢先下发 `CMD 0x40a3 = 0`。
   - ACK 超时或收到错误码时进入 `FAULT_SAFE_APSC`，永久退回原厂 `CMD 0x40a3 = 1 (APSC)`，直至下次干净模式切换或冷启动。

```mermaid
stateDiagram-v2
    [*] --> STOCK_IDLE
    STOCK_IDLE --> ARMING_HOLD_APSC : "want_ff == true (not rec)"
    ARMING_HOLD_APSC --> FF_ACTIVE : "CP ACK confirmed (0x00116ae0 != 0) -> send 40a2=0 + 40a3=0"
    ARMING_HOLD_APSC --> STOCK_IDLE : "want_ff == false -> cancel arm"
    ARMING_HOLD_APSC --> FAULT_SAFE_APSC : "ACK timeout or error (hold 40a3=1)"
    FF_ACTIVE --> DISARMING_REVERT_APSC : "want_ff == false at 4K60/50 -> send 40a2 + 40a3=1 first"
    FF_ACTIVE --> DISARMING_REVERT_APSC : "exit 4K60/50 or Playback/MR/Dial -> replay PRM 0xe4"
    DISARMING_REVERT_APSC --> STOCK_IDLE : "CP settled -> revoke session & clear 0x00116ae0=0"
    FAULT_SAFE_APSC --> STOCK_IDLE : "mode exit or cold boot"
```

### 明确排除项

以下模式与组合在本实验中 **严格保持原厂行为**，不得触发 `0x5002` 或解除 `PRM 0x5aa` 禁用：

- **`XAVC S-I 4K`**（`PRM 0x52c == 9`）：保持原厂 4K 60p/50p 强制 APS-C 裁切（`0x821`）。
- **S&Q 慢与快动作**（`UE_PRM 0x80d`、`0x82b`）：保持原厂行为。
- **延时拍摄 Timelapse**（`UE_PRM 0x813..0x815`、`0x82c..0x82e`）：保持原厂行为。
- `APS-C S35 = 自动 (1)` 搭配 APS-C 镜头（`PRM 0x31e == 0`）保持原厂 APS-C 裁切，不在 APS-C 像场镜头上输出全画幅。
- `APS-C S35 = 开 (0)` 遵循用户手动裁切设置，运行原厂 `0x821`。
- 静态照片模式、Auto Framing（`UE_PRM 0x3d2`、`0x3d3`、`0x3d6`）与无内录 HDMI 4K 限制（`UE_PRM 0x7dd`）完全不改动。

### 分步实机通过/失败验收矩阵（待实机验证）

上机前置设置（待构建 RAM 补丁后执行）：
- 确认机身已具备 R359/7.29 `0x5002`+`SRC1`+`FF Proxy` 的 CP/MPR/AVCAM 基线。
- 准备空测试卡、满电电池、1 支全画幅 E 口镜头（`PRM 0x31e == 1`）与 1 支 APS-C E 口镜头（`PRM 0x31e == 0`）。
- 初始配置：普通视频模式、`XAVC S 4K`、NTSC `30p`（PAL 组为 `25p`）、`100M` 或 `200M 4:2:2 10-bit`、`APS-C S35 = 关`、代理关、防抖关。先冷启动（关机取电池 10 秒），再用 CT6 写入本实验 RAM 补丁并核对读回。
- 所有录像类用例均须用 [tools/clip/verify_take.py](../../tools/clip/verify_take.py) 检查帧节奏与冻结帧，并用 RTMD 核对传感器读出时间（全幅 `0x5002` 约 `11.55 ms`，原厂裁切 `0x821` 约 `13.00 ms`）。

| 编号 | 测试场景 | 初始/操作步骤 | 通过标准（PASS） | 失败/中止标准（FAIL） | 状态 |
|---|---|---|---|---|---|
| T01 | NTSC `30p ↔ 60p` 往返 | FF 镜头，`XAVC S 4K`，`APS-C = 关`，在菜单反复切 `30p -> 60p -> 30p` 各录 10 s；重复测试 `XAVC HS 4K` `24p ↔ 60p` | `60p` 保持 1.00× 全画幅无裁切（与 `30p/24p` 视野一致），`verify_take.py` 零冻结帧，RTMD 符合 `0x5002`，切回 `30p/24p` 恢复原厂 7K 超采 | 出现裁切闪变、2:1 横向拉伸、`GetInfo.cpp:1891` 死机重启、或丢/重帧 | 待测 |
| T02 | PAL `25p ↔ 50p` 往返 | 切换机身至 PAL，FF 镜头，`XAVC S 4K` `25p ↔ 50p` 与 `XAVC HS 4K` `24p ↔ 50p` 各录 10 s | `50p` 保持 1.00× 全画幅，成片帧率精确 `50/1`，零冻结帧，切回 `25p/24p` 正常 | 帧率错位（仍按 59.94 计时）、裁切未解除或 CP 崩溃 | 待测 |
| T03 | 菜单 `APS-C 开 ↔ 关 ↔ 自动` | 保持 4K 60p（NTSC）与 50p（PAL），FF 镜头，依次在菜单切换 `关 -> 开 -> 自动 -> 关` 各录 5 s | `PRM 0x5aa` 菜单项不再置灰；`关` 与 `自动` 均为全画幅 `0x5002`，`开` 干净回落至原厂 1.5× 裁切 `0x821`，无崩溃 | 任一选项置灰、`关 -> 开` 触发 `GetInfo.cpp:1891` 崩溃或画面卡死 | 待测 |
| T04 | `自动` + APS-C 镜头排除 | 4K 60p/50p 下设 `APS-C = 自动`，更换 APS-C 镜头（`PRM 0x31e == 0`）并录 5 s | `want_ff` 为假，保持原厂 APS-C 裁切 `0x821`，无暗角全幅强开、无崩溃 | 强行切至全画幅导致黑边暗角或崩溃 | 待测 |
| T05 | 自定义键切换 `toggle_super_35mm` | 将某自定义键映射为 `APS-C S35 拍摄`，在 4K 60p/50p 待机下连续按 6 次，期间穿插启停录制 | 待机下每次按键在全画幅 `0x5002` 与裁切 `0x821` 间干净切换；录制中按键被正确忽略 | 连续快按出现竞态死机、画面拉伸或录制中被错误切换 | 待测 |
| T06 | Active IBIS（增强防抖）`关 / 标准 / 增强` | 4K 60p/50p 全画幅下依次切换防抖 `关 -> 标准 -> 增强 -> 关`，各录 10 s 手持平移 | 三档预览与成片视野对齐（增强档仅叠加原厂级防抖裁切，不叠 1.5× APS-C），无果冻异常或死机 | 增强防抖退回 1.5× APS-C 裁切、视野跳变或 CP 异常 | 待测 |
| T07 | 代理录制 `开 ↔ 关` | 4K 60p/50p 全画幅下切换 `PRM 0x5a7` 代理 `关 -> 开（720p/1080p）-> 关`，各录 15 s | 主码流 4K 60p/50p 与 Proxy 码流同步生成，双流零丢帧、无缓冲争用卡顿 | 代理菜单被误锁、代理写入失败、主码流卡死或丢帧 | 待测 |
| T08 | 回放进入与退出 | 4K 60p/50p 全画幅录完后按回放键播放刚录片段，再半按快门退回待机，重复 5 次 | 回放正常播放；退回待机经 `0x35a19f4`（`mode1=0x00`）重武装后直接恢复全画幅预览，无崩溃、无持久裁切锁死 | 退回待机时闪崩溃（`GetInfo.cpp:1891`）或退回后卡死在 APS-C 裁切 | 待测 |
| T09 | `MR1 / MR2 / MR3` 存储与召回 | 将 `MR1` 存为 `XAVC S 4K 60p FF`、`MR2` 存为 `XAVC S 4K 30p FF`、`MR3` 存为 `XAVC S 4K 60p APS-C 开`，转盘在 `M ↔ MR1 ↔ MR2 ↔ MR3` 间轮切并各录 5 s | 每个槽位准确恢复目标画幅与帧率，`MR1` 不污染 `MR3` 的手动裁切，无崩溃 | 召回 `MR1` 崩溃、`MR3` 被误改全幅或槽位串状态 | 待测 |
| T10 | 排除模式回归 | 依次切入 `XAVC S-I 4K 60p/50p`、S&Q、延时拍摄（Timelapse） | 以上模式全部保持原厂 APS-C 约束与菜单置灰，无异常放行、无崩溃 | 任一排除模式被误解锁全幅或触发崩溃 | 待测 |
| T11 | 冷启动与重启恢复 | 正常关机并取电池 10 秒后重新开机，检查原厂菜单与 RAM 状态 | 纯 RAM 补丁完全消失，原厂 4K 60p/50p 行为 100% 恢复，无残留设置损坏或启动异常 | 开机异常、设置异常持久化或需要初始化机身 | 待测 |

### 离线地址校验

不连相机，在仓库根目录或本目录运行：

```sh
.venv/bin/python experiments/stock-4k60-ff/scripts/verify_addresses.py
```

脚本直接读取 `firmware/appFw.so` 与 `firmware/CPAPP-B.BIN`，逐项反汇编并断言本文列出的全部 PRM 指针、枚举表、UI 禁用封装、`toggle_super_35mm` / `set_super_35mm`、AP 到 CP 命令发送器、HAITA `UE_PRM` 扇出列表、`CPAPP-B.BIN` `0xa1c7d0` 至 `0xa1c8ec` 崩溃路径、`0x00c98330` 驱动模式表与 `0x00116ae0 == 0`。

### 下一步

1. 基于本规约编写纯 RAM CT6 补丁原型（`headers/`、`libs/`、`windows/`）与离线 Unicorn 仿真测试（`emu/`），覆盖 `want_ff` 全部组合与两阶段 ACK 顺序不变量，并将新增离线仿真测试注册进 [tools/selftest.py](../../tools/selftest.py)（`scripts/verify_addresses.py` 已注册）。
2. 在搭载 R359/7.29 基线的 ILCE-7M4 上按 `T01..T11` 完整执行实机矩阵并用 `tools/clip` 留存实测证据，全部通过后再评估合入永久自定义固件。

致谢：CT6 工具包、helper 与 RAM 补丁框架来自 [Arcane Lantern](https://github.com/ArcaneLantern/a7iv-open-gate-test)；`0x5002`+`SRC1`+`FF Proxy` 底层数据通路来自 Erlla 等人的 [sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware)。

---

## English

> Status: planned, untested on camera. This folder contains static disassembly analysis on stock ILCE-7M4 6.02 binaries, a safe sequencing specification, and an offline address verifier. No RAM patch has been built, loaded on a camera, or used to record clips.

### Goal

Validate uncropped full-frame 4K at 60p and 50p directly inside the stock `XAVC S 4K` and `XAVC HS 4K` movie menus in RAM before merging into permanent custom firmware. Instead of forcing APS-C crop at 4K 60p and 50p, the camera follows the stock `APS-C S35 Shooting` setting (`PRM 0x5aa`):

- `APS-C S35 = Off (2)` routes 4K 60p and 50p to the full-frame `0x5002` pipeline.
- `APS-C S35 = Auto (1)` with a full-frame lens (`PRM 0x31e == 1`) routes 4K 60p and 50p to the full-frame `0x5002` pipeline.
- `APS-C S35 = On (0)` or `Auto (1)` with an APS-C lens (`PRM 0x31e == 0`) stays on stock APS-C 4K 60p and 50p (drive mode `0x821`).

### Prerequisite

This experiment cannot run on a stock CP alone. CP, MPR, and AVCAM must carry the R359/7.29 `0x5002` + `SRC1` + `FF Proxy` datapath from `sony-a7m4-custom-firmware` Method 12 or a RAM-loaded equivalent:

- CP (`CPAPP-B.BIN`) supplies `0x5002` (`3504×2336` 1:1 movie SGC table `0x001113b4`), dual-core `SRC1` scaler (`IMYCO0` `3840×2160` and `IMYCO1` `3824×2160` with 16 px right margin), DMM deferred hold (`0xa329ee`), Active EIS `UPM` parity, and FF active flag `*(u32*)0x00116ae0`.
- MPR and Infra (`libmpr.so`, `libInfraAvbbc.so`) supply R357 validation gates admitting all 7 AVC and HEVC 60p and 50p profiles plus the R333 private ACK transport.
- AVCAM (`av-cam.bin`) supplies the R344 LIRO RTOS CPU-locked frame-identity table plus the 7.00 `FF Proxy SRC0` 4-hook branch patch (dedicated `0x487` proxy buffer pool).

Why (read). The stock 6.02 IMX510 30-mode table in `CPAPP-B.BIN` (`0x00c98330`) includes `0x821` (APS-C 4K 60p and 50p) and `0x5002`, and has neither `0x820` nor `0x2820`. Unlocking FF in AP without the `0x5002` + `SRC1` CP datapath triggers an immediate CP fatal crash.

### Verified vs untested scope

| Layer | Label | Current state |
|---|---|---|
| Shipped R359/7.29 `0x5002`+`SRC1`+`FF Proxy` datapath (separate `0x1606`/`0x1607` menus) | Measured (external baseline) | Verified on camera in `sony-a7m4-custom-firmware` Method 12 with zero dropped/duplicated frames, Active EIS, and real proxy. This experiment reuses that datapath; it does not count as proof of stock-menu integration. |
| Stock 6.02 `appFw.so` `PRM 0x5aa` / `0xe4` / `0x31e`, UI wrappers, senders, and HAITA tables | Read | Every cited address, instruction, offset, and string is asserted offline by [scripts/verify_addresses.py](scripts/verify_addresses.py). |
| Stock 6.02 `CPAPP-B.BIN` `0xa1c7d0` to `0xa1c8ec` fatal path and `0x00c98330` missing `0x820`/`0x2820` | Read | Asserted offline by [scripts/verify_addresses.py](scripts/verify_addresses.py). |
| Stock-menu `XAVC S 4K` / `XAVC HS 4K` `PRM 0x5aa` unmasking, safe sequencing state machine, and live matrix | Untested | No RAM patch built yet; no camera run or test clip exists. |

### Verified 6.02 addresses and mechanisms (Read)

`appFw.so` addresses are ELF virtual addresses. `CPAPP-B.BIN` addresses assume flat load base `0x108000`. All entries below are checked by [scripts/verify_addresses.py](scripts/verify_addresses.py).

#### 1. `appFw.so` PRMs, UI wrappers, and command senders

| Component | 6.02 VA | Disassembly fact |
|---|---|---|
| `PRM 0x5aa` (`setting_super_35mm`) value ptr | `0x28f5290` (`0x7fec918`) | Enum table `0x5784830`: `0 = ON`, `1 = AUTO`, `2 = OFF`. PRM dispatch entry `0x54c53c0` (`0x27ef8c0` loads `[0x7fec918]`, `0x27ef8d8` loads `[0x7fec920]`). |
| `PRM 0x5aa` inhibit/meta ptr | `0x28f52a4` (`0x7fec920`) | Inhibit bytes: `+0x14` = menu leaf, `+0x15` = `ON (0)`, `+0x16` = `AUTO (1)`, `+0x17` = `OFF (2)`. |
| `PRM 0x5aa` UI inhibit wrappers | `0x1c7b214..0x1c7b2f0` | Four locked readers: `0x1c7b214` (leaf slot `0x5916030`, `+0x14`), `0x1c7b2bc` (predicate table `0x510d408[0x23b]` = `0x510e5e0`, `+0x15`), `0x1c7b284` (`[0x23c]` = `0x510e5e8`, `+0x16`), `0x1c7b24c` (`[0x23d]` = `0x510e5f0`, `+0x17`). Dispatcher at `0x1c9f054`. |
| `toggle_super_35mm` (custom button) | `0x2598470` | Locks, reads `0x28f5290`, compares `w21 == 1 (AUTO)`, calls `0x2598368` (`0x41da`) or `0x25983ec` (`0x41db`), and notifies `PRM 0x5aa` (`0x256c714`). |
| `set_super_35mm` | `0x25c9f90` | Calls `0x28f5290` and `0x28f52a4`, writes value with `mov w1, #0x5aa`, and commits via `0x1ca21a8`. |
| `PRM 0xe4` (`imager_frame_size`) | `0x28eb458` (`0x7fd7d80`) | Enum table `0x5773548`: `0 = FULL`, `1 = APSC`. Meta ptr `0x28eb46c` (`0x7fd7d88`); PRM entry `0x54b6ea0` (`0x27e1fd8`). |
| `PRM 0x31e` (`lens_size`) | `0x27e7cdc` (`[0x7fe5838]`) | PRM entry `0x54bd980` slot `+0x20` (`0x54bd9a0`). Enum table `0x5768350`: `0 = LENS_SIZE_APSC`, `1 = LENS_SIZE_FULL`. |
| Supporting predicate PRMs | `0x28f3ee0` / `0x28f3f58` / `0x28f3f80` / `0x28f5218` / `0x2909cc8` | `PRM 0x52c` (`0x7feaed0`: `6 = XAVC HS 4K`, `7 = XAVC S 4K`, `9 = XAVC S-I 4K`); `PRM 0x52f` (`0x7feaf48`) and `PRM 0x530` (`0x7feaf70`: `0 = 60p`, `1 = 50p`, `2 = 30p`, `3 = 25p`, `4 = 24p`); `PRM 0x5a7` proxy (`0x7fec8b0`); `exposure_mode` (`0x8002e68`). |
| `set_apsc_mode_i` (`CMD 0x40a2` encoder) | `0x35e5474` | Strings `0x4c13848` / `0x4c0efb4`: encodes `(setting_super_35mm, temp_auto)` to wire byte (`0/ON -> 2`, `2/OFF -> 0`, `1/AUTO` maps to `1/2/0` per `w1`). Batch caller `0x35ee7c8` (`CMD 0x40a2` setup at `0x35edd8c`); single sender `0x359f74c` calling `0x35f86c0`. |
| `set_imager_frame_size` (`CMD 0x40a3`) | `0x35a1d8c` calling `0x35f2dbc` | String `0x4c0ff58`; `0x35f2ddc` loads `CMD 0x40a3`, payload `[x0+8]` is `0 = FULL` or `1 = APSC`. |
| `set_setting_load` | `0x35a19f4` calling `0x35f3e14` | Reload entry for playback exit (`mode1 = 0x00`) and MR1/2/3 recall (`mode1 = 0x04`). |

#### 2. HAITA rules: why patching `UE_PRM 0x065` globally is unsafe

The `UE_PRM` name table at `0x575dfe0` holds 3,341 entries (`0x0..0xd0c`):

- `UE_PRM 0x065` (`0x575e308`): `PRM_HAITA_model_diff_apsc_restriction_imager_frame_rate_in_file_format_4k`
- `UE_PRM 0x2c8` (`0x575f620`): `PRM_HAITA_imager_frame_size_model_diff_apsc_restriction_imager_frame_rate_in_file_format_4k`
- `UE_PRM 0x828..0x82e` (`0x5762120..0x5762150`): `setting_super_35mm × frame_rate × file_format × exposure_mode × lens_size` rules for `XAVC HS 4K`, `XAVC S 4K`, `XAVC S-I 4K`, `S&Q`, and `Timelapse` (HS/S/S-I 4K).

Blindly clearing `UE_PRM 0x065` globally is **unsafe**. Static inspection of `0x575dfe0` shows `UE_PRM 0x065` fans out across **16** `PRM_HAITA_*` rules plus `UE_PRM 0x7dd` (HDMI 4K):

- **`XAVC S-I 4K` and `XAVC S-I DCI 4K`** (`UE_PRM 0x810`, `0x811`): All-Intra 4K 60p/50p has no `0x5002` FF encoder/MPR path and crashes CP if sent `CMD 0x40a3 = 0`.
- **S&Q** (`UE_PRM 0x80d`, `0x82b`): unsupported by the `0x5002` pipeline.
- **Timelapse** (`UE_PRM 0x813`, `0x814`, `0x815`, `0x82c..0x82e`): unsupported by the `0x5002` pipeline.
- **Auto Framing** (`UE_PRM 0x3d2`, `0x3d3`, `0x3d6`): fixed-camera framing crop/rate logic depends on `0x065`.
- **HDMI 4K output restriction** (`UE_PRM 0x7dd`, value string `0x4e00b66` referencing `IMAGER_FRAME_RATE_OVER_60_50`): unrecorded HDMI 4K60 output does not traverse `0x5002`.
- **Global imager/HD/exposure exclusions** (`UE_PRM 0x2c8`, `0x59e`, `0x5a0`, `0x812`).

This experiment leaves `UE_PRM 0x065` untouched and uses targeted UI and adapter hooks. It unmasks `PRM 0x5aa` at `0x1c7b214..0x1c7b2f0`, `0x2598470`, and `0x25c9f90` only in normal Movie `XAVC S 4K (7)` or `XAVC HS 4K (6)` 60p/50p idle state, and gates `CMD 0x40a2` and `CMD 0x40a3` at `0x35e5474`, `0x35ee7c8`, `0x359f74c`, `0x35a1d8c`, and `0x35a19f4`. Every other mode retains stock HAITA behavior.

#### 3. CP hard-crash hazard (`CPAPP-B.BIN` `0xa1c7d0` to `0xa1c8ec`)

In `CPAPP-B.BIN` sensor mode selector `0xa1c7d0` (`r5 = r0` frame size `0 = FF, 1 = APSC`; `r4 = r1` rate class `3 = 4K 60p/50p`):

1. When `r5 == 1 (APSC)` and `r4 == 3`, `0xa1c87a..0xa1c882` queries mode `0x821` via `bl 0x898332`, which succeeds against the 30-mode IMX510 table (`0x00c98330`).
2. When `r5 == 0 (FF)` and `r4 == 3`, `0xa1c8b8..0xa1c8e6` selects `0x2820` (`0xa1c8c4`, when `r8 == 2`) or `0x820` (`0xa1c8de`), then calls `bl 0x898332`. Because stock IMX510 has neither `0x820` nor `0x2820`, `0x898332` returns `0`.
3. `0xa1c8ea` (`cbnz r0, #0xa1c90c`) falls straight into `0xa1c8ec..0xa1c904`, passing `r0 = 0x00e46dbd` (`"FW: FATAL! %s:%d [0x%x,0x%x]"`), `r1 = 0x00e4bfef` (`"GetInfo.cpp"`), `r2 = 0x763` (`1891`), `r3 = r4 (0x3)`, `[sp] = r5 (0x0)` to `bl 0xa32386`, triggering **`FW: FATAL! GetInfo.cpp:1891 [0x3,0x0]`**.

Whenever CP's `*(u32*)0x00116ae0 == 0`, sending `CMD 0x40a3 = 0 (FF)` at 4K 60p/50p triggers this fatal crash immediately.

### Safe sequencing state machine

#### `want_ff` predicate

```c
bool want_ff(void) {
    if (!is_normal_movie_mode()) return false;        // Normal Movie only; never Still, S&Q, or Timelapse
    uint32_t fmt = *prm_52c_ptr;                      // 0x7feaed0
    if (fmt != 7u && fmt != 6u) return false;         // XAVC S 4K (7) or XAVC HS 4K (6) only
    uint32_t fps = (fmt == 6u) ? *prm_52f_ptr         // 0x7feaf48
                               : *prm_530_ptr;        // 0x7feaf70
    if (fps > 1u) return false;                       // 60p (0) or 50p (1) only
    uint32_t apsc = *prm_5aa_ptr;                     // 0x7fec918: 0=ON, 1=AUTO, 2=OFF
    if (apsc == 2u) return true;                      // APS-C Off -> FF
    if (apsc == 1u) return (prm_31e_get() == 1u);     // Auto + FF lens (1) -> FF; APS-C lens (0) -> crop
    return false;                                     // apsc == 0 (On) -> stock crop 0x821
}
```

#### Core safety invariants

1. Entry invariant (ACK before `CMD 0x40a3 = 0`). While `want_ff == true` and valid CP ACK confirming `*(u32*)0x00116ae0 != 0` has not arrived, every AP-to-CP sender (`0x35e5474`, `0x35ee7c8`, `0x359f74c`, `0x35a1d8c`, `0x35a19f4`) holds `CMD 0x40a3 = 1 (APSC)` (stock `0x821`). Paired `CMD 0x40a2 (OFF)` and `CMD 0x40a3 = 0 (FF)` go out only after ACK confirms `0x00116ae0 != 0`.
2. Teardown invariant (`CMD 0x40a3 = 1` before clearing `0x00116ae0`). When `want_ff` drops from `true` to `false` at 4K 60p or 50p (menu or custom-button `Off` to `On`, mounting an APS-C lens in `Auto`, or switching to `XAVC S-I 4K`), AP first sends `CMD 0x40a2 (ON/AUTO)` and `CMD 0x40a3 = 1 (APSC)` and waits for CP to settle before revoking the FF session and clearing `0x00116ae0` to `0`.
3. Recording, playback, and MR boundaries.
   - Freeze all state transitions while recording or writer-busy, keeping stock recording inhibit on `PRM 0x5aa`.
   - On playback exit (`0x35a19f4`, `mode1 = 0x00`) or MR1/2/3 recall (`mode1 = 0x04`), if `0x00116ae0` reset while away, re-enter `ARMING_HOLD_APSC` and confirm ACK before allowing `CMD 0x40a3 = 0`.
   - On ACK timeout or transport error, latch `FAULT_SAFE_APSC` and hold stock `CMD 0x40a3 = 1 (APSC)` until a clean mode exit or cold boot.

```mermaid
stateDiagram-v2
    [*] --> STOCK_IDLE
    STOCK_IDLE --> ARMING_HOLD_APSC : "want_ff == true (not rec)"
    ARMING_HOLD_APSC --> FF_ACTIVE : "CP ACK confirmed (0x00116ae0 != 0) -> send 40a2=0 + 40a3=0"
    ARMING_HOLD_APSC --> STOCK_IDLE : "want_ff == false -> cancel arm"
    ARMING_HOLD_APSC --> FAULT_SAFE_APSC : "ACK timeout or error (hold 40a3=1)"
    FF_ACTIVE --> DISARMING_REVERT_APSC : "want_ff == false at 4K60/50 -> send 40a2 + 40a3=1 first"
    FF_ACTIVE --> DISARMING_REVERT_APSC : "exit 4K60/50 or Playback/MR/Dial -> replay PRM 0xe4"
    DISARMING_REVERT_APSC --> STOCK_IDLE : "CP settled -> revoke session & clear 0x00116ae0=0"
    FAULT_SAFE_APSC --> STOCK_IDLE : "mode exit or cold boot"
```

### Explicit exclusions

The following modes remain **100% stock** and must never arm `0x5002` or unmask `PRM 0x5aa`:

- **`XAVC S-I 4K`** (`PRM 0x52c == 9`): stays on stock forced APS-C crop (`0x821`).
- **S&Q** (`UE_PRM 0x80d`, `0x82b`): stays stock.
- **Timelapse** (`UE_PRM 0x813..0x815`, `0x82c..0x82e`): stays stock.
- `APS-C S35 = Auto (1)` with an APS-C lens (`PRM 0x31e == 0`) stays on stock APS-C `0x821` and never forces FF onto an APS-C image circle.
- `APS-C S35 = On (0)` honors explicit crop selection via stock `0x821`.
- Still mode, Auto Framing (`UE_PRM 0x3d2`, `0x3d3`, `0x3d6`), and HDMI 4K output restriction (`UE_PRM 0x7dd`) remain untouched.

### Step-by-step on-camera pass/fail matrix (planned / unverified)

Pre-test camera setup (once RAM helpers are built):
- Camera already running the R359/7.29 `0x5002`+`SRC1`+`FF Proxy` CP/MPR/AVCAM baseline.
- Empty test SD card, charged battery, one full-frame E-mount lens (`PRM 0x31e == 1`), and one APS-C E-mount lens (`PRM 0x31e == 0`).
- Initial settings: normal Movie mode, `XAVC S 4K`, NTSC `30p` (or PAL `25p` for T02), `100M` or `200M 4:2:2 10-bit`, `APS-C S35 = Off`, Proxy Off, SteadyShot Off. Cold boot (power off + remove battery 10 s), apply RAM patch via CT6, and confirm read-back.
- Verify every recorded clip with [tools/clip/verify_take.py](../../tools/clip/verify_take.py) for cadence and frozen frames, and verify RTMD readout time (~`11.55 ms` for FF `0x5002` vs ~`13.00 ms` for stock APS-C `0x821`).

| ID | Case | Camera steps | Pass criteria (PASS) | Fail / abort criteria (FAIL) | Status |
|---|---|---|---|---|---|
| T01 | NTSC `30p ↔ 60p` | FF lens, `XAVC S 4K`, `APS-C = Off`; cycle `30p -> 60p -> 30p`, record 10 s each; repeat `XAVC HS 4K` `24p ↔ 60p` | `60p` holds 1.00× FF FOV matching `30p/24p`, zero frozen frames in `verify_take.py`, RTMD matches `0x5002`, return to `30p/24p` restores stock 7K oversampling | Crop flash, 2:1 horizontal stretch, `GetInfo.cpp:1891` reboot, or dropped/repeated frames | Untested |
| T02 | PAL `25p ↔ 50p` | Switch camera to PAL; FF lens; `XAVC S 4K` `25p ↔ 50p` and `XAVC HS 4K` `24p ↔ 50p`, record 10 s each | `50p` holds 1.00× FF FOV, exact `50/1` clip cadence, zero frozen frames, clean return to `25p/24p` | Wrong cadence (59.94 clocking), forced crop, or CP crash | Untested |
| T03 | Menu `APS-C On ↔ Off ↔ Auto` | At 4K 60p (NTSC) and 50p (PAL) with FF lens, cycle `Off -> On -> Auto -> Off`, record 5 s each | `PRM 0x5aa` menu is enabled; `Off` and `Auto` run FF `0x5002`; `On` cleanly switches to stock 1.5× crop `0x821` with no crash | Any option greyed out, `Off -> On` triggers `GetInfo.cpp:1891`, or live-view hang | Untested |
| T04 | `Auto` + APS-C lens exclusion | At 4K 60p/50p with `APS-C = Auto`, mount APS-C lens (`PRM 0x31e == 0`), record 5 s | `want_ff` evaluates false; stays on stock APS-C `0x821` with no vignette or crash | Forces FF onto APS-C lens or crashes | Untested |
| T05 | Custom button `toggle_super_35mm` | Assign a custom button to `APS-C S35 Shooting`; press 6 times at 4K 60p/50p idle, plus press while recording | Idle presses toggle cleanly between FF `0x5002` and crop `0x821`; button press during REC is ignored | Rapid toggles race/crash, stretch live view, or mutate readout mid-REC | Untested |
| T06 | Active IBIS `Off / Standard / Active` | At 4K 60p/50p FF, cycle SteadyShot `Off -> Standard -> Active -> Off`, record 10 s handheld pan each | Preview and clip FOV align across all 3 modes (Active applies only standard EIS crop, not 1.5× APS-C), no crash | Active IBIS reverts to 1.5× APS-C, FOV jumps, or CP faults | Untested |
| T07 | Proxy `On ↔ Off` | At 4K 60p/50p FF, toggle `PRM 0x5a7` `Off -> On (720p/1080p) -> Off`, record 15 s each | Main 4K 60p/50p MP4 and Proxy MP4 both record cleanly with zero dropped frames or pool contention | Proxy greyed out, proxy write failure, or main stream stutter/hang | Untested |
| T08 | Playback enter & exit | Record 4K 60p/50p FF clip, enter Playback, play clip, half-press shutter to return to standby; repeat 5× | Clip plays cleanly; return via `0x35a19f4` (`mode1 = 0x00`) re-arms FF without crash or sticky crop | Crash on exit (`GetInfo.cpp:1891`) or stuck in APS-C crop after exit | Untested |
| T09 | `MR1 / MR2 / MR3` save & recall | Save `MR1` = `XAVC S 4K 60p FF`, `MR2` = `XAVC S 4K 30p FF`, `MR3` = `XAVC S 4K 60p APS-C On`; cycle `M ↔ MR1 ↔ MR2 ↔ MR3`, record 5 s each | Each slot restores exact target readout and frame rate; `MR1` does not leak FF into `MR3`; zero crashes | `MR1` recall crashes, `MR3` loses manual crop, or cross-slot contamination | Untested |
| T10 | Excluded modes check | Enter `XAVC S-I 4K 60p/50p`, S&Q, and Timelapse | All three keep stock APS-C crop and stock menu inhibits with no crash | Any excluded mode unlocks FF or crashes | Untested |
| T11 | Cold-boot / reboot recovery | Power off, remove battery for 10 s, boot and inspect stock 4K 60p/50p | RAM patch is gone, stock 4K 60p/50p behavior is 100% restored, no corrupted settings or boot issues | Boot failure, persistent corruption, or factory reset required | Untested |

### Offline address verification

Run offline with no camera attached:

```sh
.venv/bin/python experiments/stock-4k60-ff/scripts/verify_addresses.py
```

The script reads `firmware/appFw.so` and `firmware/CPAPP-B.BIN` and asserts every PRM getter, enum table, UI inhibit wrapper, `toggle_super_35mm`/`set_super_35mm`, AP-to-CP command sender, HAITA `UE_PRM` fan-out list, `CPAPP-B.BIN` `0xa1c7d0` to `0xa1c8ec` fatal path, `0x00c98330` mode table, and `0x00116ae0 == 0`.

### Next steps

1. Implement the RAM-only CT6 patch prototype (`headers/`, `libs/`, `windows/`) and offline Unicorn tests (`emu/`) covering all `want_ff` branches and both ACK-ordering invariants, and register those emulator tests in [tools/selftest.py](../../tools/selftest.py) (`scripts/verify_addresses.py` is already registered).
2. Execute `T01..T11` on an ILCE-7M4 carrying the R359/7.29 baseline, verify all clips with `tools/clip`, and only then consider permanent custom firmware integration.

Credit: CT6 kit, helper, and RAM-patch tooling by [Arcane Lantern](https://github.com/ArcaneLantern/a7iv-open-gate-test); `0x5002`+`SRC1`+`FF Proxy` datapath from Erlla et al.'s [sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware).
