# 静态分析结论（官方 6.02）

## 1. 设置层：帧率是绝对值，NTSC 限制是一条互斥规则

- `setting_movie_rec_frame_rate_xavc_s_4k` 等枚举同时含 60/50/30/25/24/120/100P（`appFw.str` 第 48477 行起）。
- 菜单限制来自 HAITA 互斥：`PRM_HAITA_setting_ntsc_pal_selector_frame_rate_XXXk_XXXfps_availability`。
- 已有挂钩可参考：可见性谓词 `0x1C9F0C4`（方法 11/12）。

## 2. 下层接口：50p = “6050P 类别” + 制式标志

- 往下层的值是 `EXTERN_VAL_FRAMERATE_6050P / 3025P / 120100P / 240200P`、`EXTERN_VAL_IMAGE_FRAMERATE_60_50` 等，50/60 靠制式区分。
- NTSC/PAL 设置只有一个读入口，getter `0x290a420` 指向 `.bss` 槽位 VA `0x8003548`（0 为 NTSC，1 为 PAL）。
  - 58 个 `bl` 调用点（见 `work/ntsc_callers.txt`），没有发现内联直接读该槽位。
  - 52 处是 `ldr w, [x0]` 立即读值；6 处先保存指针（`0x262b954 0x276c414 0x2c26684 0x2e70e80 0x2ffddfc 0x302bf04`），未见写回。
- 关键读者：
  - `0x32e507c` `infra_wrapper_mpr::mpr_SetMovieRecParam_in_t_builder::determine_frame_rate_and_movie_quality…`：把制式抄进快照 `[builder+0x23c]`。
  - `0x32f15c4` / `0x32f2ca0` `sequence_mode_transition`：抄进 `[seq+0xa00]`、`[seq+0x3c4]`。
  - `0x2107fe8` `rep_boot_controller::init`（开机 NTSC/PAL 提示，方法 13 已处理）。
  - `0x262b950` boot_factor；`0x276c3d4/0x276c410` `set_ntsc_pal_selector`；`0x27c9c68` 恢复出厂；`0x2f1c26c/0x2f1f114/0x27dc0a4` 设置文件头/MR 文件路径；`0x348c628`/`0x34afd48` 回放；`0x1c19e3c`/`0x1cdd6c4` 菜单。
  - 其余多为无字符串的小函数，待逐个归类。
- 结论：都是“每个序列开始时拍快照”，所以按需覆盖（只在录制/切模式快照里报 PAL）在结构上可行。

## 3. CP：PAL 是每次切模式的参数

- `0x44a1f4` 日志 `FW: chg_cnt:%d fr:%d->%d pal:%d->%d cfr:%d->%d ctl:%d`：状态结构 `*(0x11de450+4)` 中 fr 从 `+0x14` 复制到 `+0x3c`，pal 从 `+0x11` 复制到 `+0x38`，cfr 从 `+0x18` 复制到 `+0x40`。
- `0x44edd6` 日志 `[tgt] Size IsPal Fr Asp`：上下文 `*(0x11de45c)` 中 IsPal `+0x3ce`（u8）、Fr `+0x3d0`。同类目标描述表在 `0x7527c0…0x758bd2` 按输出逐项初始化，每项各有 IsPal/Fr。
- `0x3042e8`：处理带 `SystemFrequency` 字段（`[req+9]`，0..9）的运行时请求，和全局 `0x10fe5d0` 比较后下发；非法值打印 `SET_SYSTEM_FREQUENCY Invalid param`。
- 传感器：60p/50p 共用 drive mode（如 S35 4K `0x821`），记录里带 NTSC/PAL 两份（open-gate 工具的 MULTI_REC 说明）；24p/25p 则是不同 drive mode（`0x08c0`/`0x0880`）。

## 4. 只在开机时读的部分（风险点）

- VDF：`[VDF]BootExit upm_get_boot_factor()`、`[VDF]SusResRestore upm_get_boot_factor()`。
- CP LIRO：`Liro Start. IsPALMenu=%x, system_delay=%dus(NTSC)/%dus(PAL)`。
- libInfraAvbbc：`UPM_BOOT_FACTOR.nt_pal`。
- 这些正好是希望保持 NTSC 的显示侧。未知数是 VDF 在 59.94Hz 面板下能否消化 50 帧输入（24p 已能消化 24 到 60）。这一点只能上机验证。

## 5. 编码器

- libmpr 帧率是绝对编码：60p `(7,5)`，50p `(5,4)`（方法 12 `mpr_r357.S`）。预计不是障碍。

## 6. 其它

- 时间码：NTSC 下 30 帧基准，50p 需单独处理或接受时间码不准。
- HDMI：最多 59.94 加重复帧，外录 50p 不可能。

## 实验计划

### E0（只读）

相机 NTSC、动态影像模式待机，root shell 执行 `sh ntsc_flag.sh read`，应输出 0。

### E1（全应用层报 PAL，显示仍是开机的 NTSC）

1. 用空卡；记下当前帧率设置。
2. `sh ntsc_flag.sh pal`。
3. 观察：取景是否继续；进帧率菜单看是否出现 25/50/100p。
4. 选 50p，录 10 秒；看是否开录、取景是否流畅、HDMI 状态。
5. 拷出文件用 ffprobe 看 `r_frame_rate` / `avg_frame_rate`、时长和时间码。
6. 再试 100p（若菜单给出）。
7. `sh ntsc_flag.sh ntsc` 写回；关机前务必写回，否则可能被备份成 PAL（可在菜单改回）。之后冷启动。

判读规则如下：
- 如果取景正常且文件是 50p，说明方案 A 原理成立，下一步把覆盖收窄到录制和切模式快照，UI 保持 NTSC。
- 如果取景黑屏、报错或卡死，说明 VDF 不接受 50 帧输入，要看是否能只在录制期间牺牲取景，否则方案 A 基本到头。
- 如果文件仍是 59.94，说明还有别的下层用开机制式，回到 CP 和 UPM 继续找。

## 2026-12-12 实际执行（改用 USB 内存补丁，不用 SSH）

- 相机为原厂 6.02，通过 open-gate 工具的 USB 服务模式加载 helper（Arcane Lantern 的 readcheck.c，未改动）level 18、19、20。
- level 19 只能写 appFw 代码映射范围，`.bss` 里的设置槽位写不到，所以改成补 getter，将 `0x290a420` 的 adrp 从 `00b602f0` 改为 `00aa0090`，让它返回只读常量 `0x3e80548`（值为 1）。
  - 效果：所有 appFw 读者看到 PAL；设置本身仍是 NTSC，关机不会把 PAL 存进去。
  - 设计文件：`design/expected_mp_ntscpal_v1.h`、`design/ntscpal_v1.json`，生成脚本 `tools/gen_ntscpal.py`。Windows 构建目录 `C:\a7iv\ntscpal_build`。
- 08:42Z 先用 ae0c8pal_v1 level 6 还原之前的 PAL100p 12-bit 补丁；08:43Z level 18 READY，level 19 DONE（写入并读回）。
- 撤销：ntscpal_v1 level 20，或拔电池 10 秒。
