# 在 Sony A7 IV 上部署、写入与撤回回放补丁

本指南说明如何在 Windows 主机上把统一回放补丁部署到 `CT6_memory_read_check`，在离线自检后写入相机内存，以及如何撤回。补丁地址与校验和见 [reference.zh.md](reference.zh.md)，原理解释见 [architecture.zh.md](architecture.zh.md)。

## 前置条件

- 相机固件版本为官方 6.02，且已通过 USB 连接至 Windows 主机（大容量存储模式）。
- Windows 上已存在虚拟环境 `C:\a7iv\a7iv-open-gate-test\windows\.venv\Scripts\python.exe`。
- 如果之前刷过旧版原型补丁（如 `pball_v2` 或 `pb8bit`），先拔电池 10 秒冷启动相机，确保内存为原厂状态。

## 1. 部署文件到 Windows

将以下文件复制到 Windows 工作目录 `C:\a7iv\a7iv-open-gate-test\windows\tools\camera_tests\CT6_memory_read_check\`。

1. 复制 [windows/og_playback.py](../windows/og_playback.py) 到 `CT6_memory_read_check\`。
2. 复制 [libs/](../libs/) 下的全部 10 个 `.so` 文件到 `CT6_memory_read_check\helper\`。

## 2. 运行离线自检

连接相机前先运行离线自检，核对全部 10 个 `.so` 文件的 SHA-256 校验和与会话脚本。

```powershell
	$py = 'C:\a7iv\a7iv-open-gate-test\windows\.venv\Scripts\python.exe'
	Set-Location 'C:\a7iv\a7iv-open-gate-test\windows\tools\camera_tests\CT6_memory_read_check'
	& $py og_playback.py test
```

所有检查项均显示 `0 fail` 后，再继续写入相机。

## 3. 写入补丁到相机内存

保持相机开机并连接 USB，运行以下命令按 `av-cam`、`libmpr.so`、`appFw.so` 的顺序一次性写入全部 4 个设计。

```powershell
	& $py og_playback.py apply
```

确认 `ogpb_fmt_v1`、`ogpb_meta_v1`、`ogpb_lm_v1` 和 `ogpb_reg_v1` 均显示 `completed` 或 `DONE: every site holds the target bytes`，然后断开 USB 进入机内回放。

## 4. 撤回补丁

可以通过以下任一方式恢复原厂状态。

- 命令行撤回（脚本自动按逆序撤回 `appFw.so`、`libmpr.so` 和 `av-cam`）：

```powershell
	& $py og_playback.py undo
```

- 硬件恢复。关闭相机并拔出电池 10 秒，所有内存补丁会自动清除。
