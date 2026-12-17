# 双制式帧率菜单 | Frame rate switching

[中文](#中文) · [English](#english)

## 中文

### v2 在关机前设置帧率

相机在 PAL 25p 下分别选择 60p 和 24p。两次重启后，机内菜单均显示所选的 NTSC 帧率。每轮测试前重新加载 v2。成片帧率尚未核验。

- 实测。v1 选择 50p 后，相机重启并显示 PAL 25p，随后读回 36 个位置全部为原厂值。双制式菜单需要重新加载。
- 静态。v2 通过调用栈传递目标。仅当调用来自帧率菜单、新制式已生效且格式仍是 XAVC S 4K 时，在 0x276c48c 原厂关机请求前调用 0x2649eb0。无开机钩子。异制式置灰仍参考对应项，没有独立验证目标码率。请只用下述测试组合。
- 仿真。`test_v2.py` 与 `test_shutdown.py` 重放原厂设置路径，在关机入口核对目标值。保存和重启未仿真。全仓已提交库重建一致。
- 从下方 v1 命令改用 `expected_mp_fpsswitch_v2.h`、`test_v2.py` 和 `fps_switch_v2.py`，不要叠加。PAL、普通视频、XAVC S 4K、25p、100M 4:2:0 8-bit，空测试卡。选 60p 会直接请求重启，记录制式、帧率和码率。仅在仍有补丁时运行 `python fps_switch_v2.py undo`。关机取电池 10 秒也可撤销。制式和帧率手动还原。

### v1 历史设计

`fpsswitch_v1` 仅适用于 ILCE-7M4 6.02 普通电影 XAVC S 4K。目标是在同一菜单选 60p、50p、30p、25p 或 24p。同制式走原厂帧率操作，跨制式提交直接请求原厂重启，**没有额外确认框**。暂不支持 S&Q、延时、MR 和遥控。

- 静态。菜单行 0x40579f0 起，提交点 0x1cd71b8，开机回调 0x2107f78。保留原厂制式 getter。异制式置灰参考当前制式的 60/50、30/25 对应项。PAL 下 24p 参考 25p。这只是近似，目标制式的限制可能不同。
- 仿真。已执行补丁机器码、320 组菜单标志及 CT6 写入、回滚和撤销。原厂 API 用桩函数代替。
- 推断。若代码、可写段末页空隙 0x8f5fff0 的请求和开机回调都保留，回调会先清请求，再检查制式、格式、当前帧率和原厂禁用标志，最多提交一次。开机路径不会请求重启。若请求丢失、回调未执行或设置尚未就绪，可能保留原厂帧率。实机结果见上。

### 构建与离线测试

在仓库根目录按[环境说明](../../README.md)准备固件与工具包。以下命令生成设计、头文件和三个库。重新构建后核对运行脚本中的 SHA-256。

```sh
python experiments/fps-switch/scripts/gen.py
python tools/helper/build.py experiments/fps-switch/headers/expected_mp_fpsswitch_v1.h --out experiments/fps-switch/libs
python experiments/fps-switch/scripts/test_switch.py
python tools/selftest.py --rebuild
```

### 实机与撤销

关机取电池 10 秒，勿叠加 ntscmix、ntscpal、lcdcycle 或其他补丁。备份设置，用空测试卡和充足电量。设 NTSC、普通电影、XAVC S 4K、24p、100M 4:2:0 8-bit，停止录制并退出菜单。先从仓库根目录部署，再进入工具包 CT6 目录。只在 read 显示 READY 时首次写入。

```bat
python tools/deploy.py experiments/fps-switch/windows/fps_switch.py --kit C:\path\to\a7iv-open-gate-test
cd /d C:\path\to\a7iv-open-gate-test\windows\tools\camera_tests\CT6_memory_read_check
python fps_switch.py test
python fps_switch.py read
python fps_switch.py apply
```

1. 正常退出 USB。检查五项，滚动及取消应无重启。选 30p 应无重启，再选 50p 应只重启一次。若仅滚动就重启，停止测试并冷启动。拒绝格式化提示。
2. 先记下实际制式、帧率、码率和双菜单是否仍在。再用 read 检查代码，APPLIED 只证明代码还在。若仍在且正常，设 PAL 25p、100M，再选 60p，检查 NTSC 60p。若未自动恢复，手动设置并单独记录。下一步各录 10 秒，用 [check_tracks.py](../../tools/clip/check_tracks.py) 和 ffprobe 核对帧间隔及平均帧率 50/1、60000/1001。
3. 在待机时运行 `python fps_switch.py undo` 或关机取电池 10 秒。若切换异常或有未完成请求，使用冷启动。撤销代码不会还原原厂保存的制式和帧率，需从菜单改回。

基于 [ntscmix_v2](../ntsc-50p) 的菜单研究。工具包、CT6 helper 和表格式来自 [Arcane Lantern](https://github.com/ArcaneLantern/a7iv-open-gate-test)。

## English

### v2 sets the frame rate before shutdown

The camera started in PAL 25p for both tests. After selecting 60p or 24p and restarting, the menu showed the requested NTSC rate. Each test started with a fresh load of v2. Clip frame rates remain unverified.

- Measured. After selecting 50p with v1, the camera restarted in PAL 25p. All 36 sites then read back as stock. The mixed menu needs reloading.
- Read. v2 carries the target on the stack. Only a rate-menu caller with matching new region and XAVC S 4K invokes 0x2649eb0 before the stock shutdown request at 0x276c48c. There is no boot hook. Foreign rows still borrow local flags. Target bitrate remains unchecked. Use only the test combination below.
- Emulated. `test_v2.py` and `test_shutdown.py` replay stock setting paths to shutdown with the requested value. Persistence and restart are outside the emulator. All committed libraries rebuild byte for byte.
- Substitute `expected_mp_fpsswitch_v2.h`, `test_v2.py` and `fps_switch_v2.py` in the v1 commands above. Do not stack versions. Use PAL, normal movie, XAVC S 4K, 25p, 100M 4:2:0 8-bit and an empty card. Selecting 60p requests an immediate restart. Record region, rate and bitrate. Run `python fps_switch_v2.py undo` only if still applied, or power off and remove the battery for 10 seconds. Restore region and rate manually.

### v1 historical design

`fpsswitch_v1` targets normal movie mode, XAVC S 4K on ILCE-7M4 6.02 only. The menu offers 60p, 50p, 30p, 25p and 24p. Selecting a frame rate in the current system applies it directly. Selecting a frame rate in the other system requests an immediate restart. S&Q, time lapse, MR and remote control are outside this test.

- Read. Rows start at 0x40579f0. The submit and boot hooks are at 0x1cd71b8 and 0x2107f78. The region getter stays stock. Foreign rows borrow local 60/50 or 30/25 disabled flags. On PAL, 24p borrows 25p. Target restrictions can differ.
- Emulated. Tests execute the patch instructions, 320 menu flag combinations and CT6 apply, rollback and undo. Sony APIs are stubbed.
- Inferred. If the code and request in writable page padding at 0x8f5fff0 survive and the boot callback runs, it consumes the request before checking region, format, current rate and stock disabled flags. It submits at most once and cannot request a restart. A lost request, skipped callback or early initialization may leave the stock rate. See the v2 section for the camera result.

### Build and test offline

Follow the [setup instructions](../../README.md) for firmware and the kit. Run the four commands in the first block above from the repository root to generate the design, header and three libraries and run both tests. Check rebuilt SHA-256 values against the runner.

### Run and undo

Power off and remove the battery for 10 seconds. Do not stack with ntscmix, ntscpal, lcdcycle or other patches. Back up settings, use an empty test card and a charged battery. Select NTSC, normal movie, XAVC S 4K, 24p, 100M 4:2:0 8-bit. Stop recording and close the menu. Use the Windows block above to deploy from the repository root and run from CT6. Only apply on READY.

1. Exit USB normally. Check all five entries. Scrolling, cancelling and choosing 30p should cause no restart. Choosing 50p should restart once. Stop and cold boot if scrolling restarts the camera. Decline formatting prompts.
2. Note region, rate, bitrate and menu contents before running read. APPLIED only verifies code retention. If retained and stable, select PAL 25p at 100M then choose 60p and check for NTSC 60p. Log any manual correction separately. Next, record 10 seconds each and check timestamps and average rates of 50/1 and 60000/1001 with [check_tracks.py](../../tools/clip/check_tracks.py) and ffprobe.
3. Run `python fps_switch.py undo` at idle or power off and remove the battery for 10 seconds. Cold boot after an abnormal switch or pending request. Restore saved region and rate manually.

Based on the [ntscmix_v2](../ntsc-50p) menu investigation. Kit, CT6 helper and table format by [Arcane Lantern](https://github.com/ArcaneLantern/a7iv-open-gate-test).
