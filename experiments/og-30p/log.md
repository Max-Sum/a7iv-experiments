# A7 IV open gate at 29.97p (NTSC): local test build

Local test work, 2026-12-12. Based on Arcane Lantern's A7 IV open gate kit (https://github.com/ArcaneLantern, GPL-3.0-only with the NOTICE terms): its designs, its helper `readcheck.c` (copied unchanged from the FX2 kit), and its header formats. The designs here are local variants, not Arcane Lantern's. Firmware: ILCE-7M4 6.02 (`CPAPP-B.BIN` sha256 7b9b137d…).

**Status: 4K 29.97p passed through 14 min 4.844 s. 5.7K 29.97p AVC failed the short motion test. Longer runs remain unverified.**

C0789 (15,502,702,154 bytes) decoded as 3840×2560 4:2:2 10-bit AVC at 30000/1001 fps and 139.99 Mb/s. The Sony XML still describes 3840×2160 16:9. All 25,320 frames decoded without errors, with distinct full-plane XXH3-128 hashes and expected presentation times. All 25,320 RTMD samples reported e518 = 31,683 µs. The 48 kHz PCM track contained 40,552,512 samples per channel. All three tracks started at zero, ended at 844.844 s and had no packet timeline gaps or overlaps. A second FFmpeg decode with the C0784 motion check found zero suspected holds across 25,319 transitions (minimum downscaled luma difference 0.419). File checks cannot establish actual body temperature or the reason recording ended.

C0784 (5760×3840 AVC 4:2:0 8-bit, 266.14 Mb/s, 18.018 s) showed visible stutter. All 540 decoded frames had distinct hashes and continuous timestamps, with matching audio duration. Only 446 of 540 RTMD packets contained the expected e518 signature. The first missing signature was at zero-based index 331. Offline analysis on SSD found 13 low-change runs followed by jumps, the longest spanning 28 intervals (0.934 s) before index 534. C0783 had none. Run `verify_take.py` with Python + NumPy, ffmpeg and ffprobe. It flags at least ten consecutive mean absolute luma differences below 0.2 at 384×256 followed by a difference above 0.4. This heuristic can flag deliberate pauses. Use a moving subject for retests. The cause within the capture pipeline is unresolved. Do not infer usable motion from distinct frame hashes alone.

After C0783, L8 confirmed a 7032×4688 sensor window, 7008×4672 crop and 3840×2560 size source. After a cold boot all 14 sensor sites were stock. Windows session `CT6_20261212_one_session_6steps` completed all six 5.7K steps with read-back (4 buffer words, 14 sensor sites, 5 scaler/output words, 437 av-cam and 14 libmpr encoder sites, 7 LCD words and 91 preview sites). For this test use full-frame XAVC S 4K 30p 100M with proxy off. Check the original file with `verify_take.py` before concluding that the encoder sustained 29.97p.

The camera recorded `20261212_C0783.MP4` at 3840×2560 (3:2), H.264 4:2:2 10-bit, 140.53 Mb/s video, 30000/1001 fps for 11.011 s. FFprobe found 330 video samples and 330 RTMD samples. All 329 sorted PTS intervals were 1001 ticks at 30 kHz. FFmpeg decoded all 330 frames with -xerror -vsync 0 and produced 330 distinct framemd5 hashes. Every RTMD e518 value was 0x7bc3 (31,683 µs), below the initial 32.3 ms estimate. This is metadata, not an optical measurement of rolling shutter. The clip confirms the output format and continuous presentation timestamps. A field-of-view reference and a longer moving scene would test sensor coverage and sustained capture.

2026-12-12, Windows session `CT6_20261212_one_session_6steps`. The initial PAL check returned OTHER. After switching to NTSC, L8 reported stock for the stored record and all 13 table sites. The six steps below passed their write and read-back checks (4 buffer words, 14 sensor sites, 1 output word, 149 av-cam and 6 libmpr encoder sites, 7 LCD words and 91 preview sites). Test with full-frame XAVC S 4K 30p. The USB results verify RAM contents only. Check a recorded clip before drawing conclusions about readout, encoding or frame cadence.

## Why 30p needs new builds

- NTSC 29.97p full-frame 4K runs drive mode **0x880**, the mode PAL uses for 25p. The 60 Hz timing row of 0x880 is HMAX 488 / VMAX 2460 (29.97p); the 50 Hz row is 488 / 2950 (25p). 0x8c0 is 23.98p only.
- The existing `og57n880_v1` / `ogsq880_v1` libraries carry the PAL stored drive-parameter record. On an NTSC camera the record differs at +0xb8 and +0xe8/+0xec, so those libraries **refuse** (emulated: "holds neither the stock nor the new bytes; nothing is written").
- The encoder designs (`ogfile57r300m1_v4`, `ogfile2560_hs_s_v2`) change only the 23.98p and 25p descriptors. The 29.97p descriptors were stock, so 30p would record 3840x2160 single-core.

## What was built

| Library | Purpose |
|---|---|
| `og57n880ntsc_v1` L5/L6/L8 | 5.7K sensor side, mode 0x880, NTSC stored record |
| `ogsq880ntsc_v1` L5/L6/L8 | 4K (squeeze) sensor side, mode 0x880, NTSC stored record |
| `ogfile57r300m1_30_v1` L18/L19/L20 | `ogfile57r300m1_v4` plus the 14 29.97p descriptors and profiles (5760x3840, two cores, 300 Mbps on the 100M+ settings, I/P only) |
| `ogfile2560_hs_s_30_v1` L18/L19/L20 | `ogfile2560_hs_s_v2` plus the same 14 descriptors (3840x2560) |

SHA-256 values: `out/SHA256SUMS.json`.

- 29.97p rows: each 25p descriptor that the base design changes has one 29.97p sibling that matches in all 36 words except the rate code and the profile key. Its sites are moved to the same relative offsets. All 141 (5.7K) and 48 (4K) moved stock bytes equal the 25p template's stock bytes.
- Toolchain check: zig 0.13 with the kit flags rebuilds these pinned libraries **byte for byte**: `ogfile57r300m1_v4` L19/L20, `ogfile2560_hs_s_v2` L19/L20, `og57n880_v1` L5/L6 and `ogsq880_v1` L5/L6. The PAL stored record from `emu/emu2.py`, plus the +6/+7 extra, matches the pinned PAL libraries exactly.

## Emulation (`emu/emu_helper.py`, our own Unicorn model)

- `emu/test_l5.py`: 22/22 pass. Covers apply on a model camera of the right family (exactly the design's bytes change), apply again (nothing to do), L8 read-only, L6 put back (byte for byte), the wrong family (refuses), and a lost write (everything put back).
- `emu/test_l19.py`: 20/20 pass. Covers L18 read-only, L19 apply (exactly the design), again, L20 put back, L19 on top of the 24/25p state (only the 30p sites are written), a wrong guard, and a lost write. It also checks the model against the pinned libraries.

## Risks to test on the camera

1. **Readout margin.** The open gate readout is 2382 line periods against a 30p frame of 2460, which leaves 78 lines (about 1.06 ms, 3.2%). Proven so far: 24p NTSC 2382/3068 and 25p PAL 2382/2950. Stock 4K30 is 2011/2460. No stock mode is above about 0.82 of its frame, and this one is 0.968. RTMD tag e518 (readout µs) should read about 32.3 ms.
2. **Encoder load at 5.7K.** 5760x3840x29.97 is 663 Mpx/s, against 498 Mpx/s for stock 4K60 HEVC on two cores.
3. **First-scaler and front-end throughput.** 7008x4688x29.97 is 985 Mpx/s, against 828 Mpx/s for stock 4K30.

## Planned camera sequence (needs the camera on NTSC, cold-booted, after other sessions finish)

4K first, the lower risk:
1. Preset full-frame XAVC S 4K 30p. Apply `dmmwb4688_v1` L13, then `ogsq880ntsc_v1` L5, then `outsz2560_v1` L16, then `ogfile2560_hs_s_30_v1` L19, then `lcdfill_v2` L16 and `lcdcycle_v7` L19. Try a short clip first, then record 1 minute.

5.7K:
1. After a cold boot: `dmmwb4688_v1` L13, then `og57n880ntsc_v1` L5, then `og57cp_v3` L16, then `ogfile57r300m1_30_v1` L19, then the rear-screen steps. Set XAVC HS 4K at 30p, 100M.

Check each clip for 29.97p, the frame size, dropped or duplicated frames, and RTMD e518. Undo: L6/L20, or a battery pull.

## 5088×3392 trial, 2026-12-12

Windows session CT6_20261212_one_session_4steps replaced the active 5.7K output and encoder settings over USB without a power cycle. The existing sensor, raw buffer and LCD stages were retained. The four steps in switch51.py passed read-back. CT6_20261212_level8_run_og57n880ntsc_v1 then reported 7032×4688 readout, 7008×4672 crop, 5760×3840 front end, full second-scaler input and 5088×3392 size source. This configuration was subsequently retired after the fault below.

**Failed on camera. Do not repeat this switch.** The operator reported image corruption. Post-event L8 showed stock sensor and 3840×2160 output. L18 showed all 451 encoder sites stock. The retained coprocessor log records a CAM_VD_SEQUENCE data abort at PC 0x432342. The 6.02 firmware identifies that path as "FW: S-Ele Refresh ng force exception". This is a forced exception after refresh failure. The cause of the refresh failure is unknown. The test changed both the output geometry and the way the mode was switched, so it does not isolate either variable. No additional writes were made to the imaging configuration after the fault.

## 30p load isolation (2026-12-12)

A was applied from verified stock on ILCE-7M4 6.02 (CT6_20261212_one_session_6steps). All six steps passed read-back. L8 confirmed 7032×4688 readout, 7008×4672 crop, 5760×3840 front end, full second-scaler input at (0,0) and 3840×2560 size source. The operator reported smooth motion. No new clip was available in the Windows tests directory for independent verification.

B was applied from stock (L8, L18, CT6_20261212_one_session_6steps). All six steps passed. L8 confirmed 7032×4688 readout, 7008×4672 crop, 4992×3328 front end and size source, full second-scaler input from (0,0). L18 verified all 451 encoder sites at target and all 86 guards. Image quality, motion and endurance await original footage.

Based on [Arcane Lantern](https://github.com/ArcaneLantern), GPL-3.0-only. FX2 source [86f78cec](https://github.com/ArcaneLantern/fx2-open-gate-test/tree/86f78cecdd2665f5b963f5029d15401d198cf8e4/windows/tools/camera_tests/CT6_memory_read_check/og_beyond57k) is under fx2/. A7 IV designs and NOTICE are in the adjacent a7iv-open-gate-test checkout. The adaptations and hypotheses here are local.

- A (out/isolation_A.json) pairs the 5760×3840 front end with the exact output and encoder libraries used by C0789's 3840×2560 plan. Compare to 4K first. The secondary scaler now downsizes both axes by 2/3. Relative to the 5.7K plan the output buffer, split configuration and encoder profile also change. A failure could be in the scaler combination. A pass would show that 5760 input alone does not force stutter under this workload.
- B (out/isolation_B.json) targets 4992×3328 at both stages. Each half has 2496 active columns. The planner gives Q12 steps 5750, pads 8 and 4, 2526×3336 padded output per side and 3552 source columns per side. The candidate preserves the 0x880 NTSC record, A7 IV-specific words and 5.7K output allocation. The output plane at 5/4 bytes per pixel needs 20,766,720 bytes. The nominal picture rate is 497.90 MP/s. A passing B alone cannot distinguish ISP time from encoder time.
- The unmodified FX2 generator stopped on 299 conflicts (evidence/4992.log). fit4992.py and gen4992.py use nine references including the A7 IV anamorphic design with its own observed geometry. Of 283 changed words, 215 have one prediction within the fitted family and 68 use explicit hypotheses. See summary.changes in designs/og4992n880ntsc_v1.json. These include border offsets, history size and right source alignment. Neither the fit nor the emulator proves that these values are accepted by hardware. The B runner is experimental. See the subsequent hardware readback above.
- test_geometry.py reproduced both records for each of five held-out larger designs. These related designs share the 10/6 pad regime and are not independent camera evidence for 8/4. emu/test_isolation.py checks modeled sensor and scaler writes, refusal/rollback paths and all 14 rate descriptors per variant. It does not simulate real-time image processing.
- Reproduce from og-30p with .venv/bin/python gen4992.py, .venv/bin/python test_geometry.py, .venv/bin/python isolation_plans.py and (cd emu && ../.venv/bin/python test_isolation.py). The manifests describe build-time plans. See check4992.py for additional geometry invariants and pack4992.py for the B package.
- For future comparisons start each variant cold, never hot-switch from another design. Use the same continuous-motion reference, XAVC S 4K 30p 100M 4:2:0 8-bit, full frame, proxy off, fixed exposure, card and temperature. Repeat a matched 4K control because C0789 was 10-bit 4:2:2. Measure actual bitrates and GOPs separately. Verify the active front end and second-scaler crop, seam, last rows and motion over 60 seconds before longer runs. Check every RTMD packet, frame cadence and decode, then repeat for 15 and 30 minutes. Stop at corruption, freezes or restarts. Keep the 5088 hot switch disabled.

### 5.7K retest after A and B

C0790 (3840×2560, 375 frames) and C0791 (4992×3328, 210 frames, 300.99 Mb/s) both decoded as AVC 4:2:2 10-bit with no duplicate hashes, bad PTS, missing e518 values or motion holds. Each e518 was 31683 µs. C0791 was 7.007 seconds, shorter than the onset of trouble in C0784. C0784 used 4:2:0 8-bit.

On 2026-12-12 the original 5.7K plan was applied from stock in CT6_20261212_one_session_6steps. All six steps passed. L18 confirmed all 451 encoder sites and 86 guards. L8 confirmed all 14 sensor sites, but the active preview was mode 0x5020, not the target 0x880. Confirm the movie-mode geometry and recording separately.

C0792 confirms the 5.7K motion fault in AVC 4:2:2 10-bit (4.004 s, 287.26 Mb/s). All 120 frame PTS were present and all 120 e518 samples were 31,683 µs. Of 119 adjacent pairs, 60 had mean absolute luma change below 0.2 after area downsampling to 384×256 gray. The first 60 frames contained 22 low-change transitions and the second 60 contained 38. C0785 (8-bit) had 51/104, C0791 (4992 10-bit) had 0/209. C0784, C0785 and C0792 share the first four low-change frame indices 6, 12, 18, 21 (zero based). C0792 I frames occur every 15 frames from 0. These observations indicate a recorded cadence defect independent of player speed. The low-change count is not a dropped-frame count. C0784's first missing e518 at frame 331 follows the onset by several seconds. This test does not identify which processing stage first misses a deadline.

### C, 5376×3584 at 29.97p

Built with gen5376.py using the same inferred geometry rules as B. Q12 steps 5339, pads 8/6, halves of 2688 active columns. check4992.py 5376, test_geometry.py, emu/test_isolation.py and 21 Windows session checks passed. Applied from stock in CT6_20261212_one_session_6steps. Independent L8 showed mode 0x880, 7032×4688 readout, 7008×4672 crop, 5376×3584 front end and output with all rows used. L18 confirmed 451 target sites and 86 guards. Motion and sustained recording remain unverified. Compare with C0792 using XAVC S 4K 30p 140M 4:2:2 10-bit and continuous motion for at least 30 seconds.

### 6.02 XAVC S playback input, 2026-12-12

The camera shows a thumbnail and reports an error on Play. The stock 6.02 input path reproduces a specific error before hardware decode under the conditions below. The event has not been captured on this camera. The separate custom firmware's AP playback guard is not part of the six-step USB plan in [run57.py](windows/run57.py).

Run from this directory with the extracted firmware and the existing Python environment.

```sh
.venv/bin/python ../og-playback/investigation/static/check_playback.py
.venv/bin/python ../og-playback/investigation/static/check_playback_input.py
```

Both binaries are checked against [the local 30p design](designs/ogfile57r300m1_30_v1.spec.json), based on [Arcane Lantern](https://github.com/ArcaneLantern). The first test compares stock and all 14 libmpr edits. The second uses stock av-cam. The 437 av-cam edits begin at file offset 0x381b04, outside the input code and lookup tables below.

1. In `firmware/libmpr.so`, XavcsMovieReader::ConvertLibSizeAndFrameRateToMprStreamProperty at ELF VA 0x10ccec returns zero for 5760 or 4992 columns. The caller at 0x1142e0 stores the byte at PI +0x3f. The probe passes this field to av-cam explicitly. It does not emulate transport between processors.
2. In `firmware/av-cam.carved.bin`, all addresses below are file offsets. The decoder input reads PI +0x3f at 0xdda24. Table 0x307890 names zero UNDEFINED. The status lookup at 0xddbd8 uses table 0x307aa0, whose entry zero is 2. The dimension switch at 0xdde04 uses property minus one and table 0x336860. Zero takes the default branch and writes 0×0. The status and dimensions come from separate lookups.
3. At 0xd0fc0 the caller invokes 0xdd968 and passes its return value to 0xd0ff4. Status 2 selects INPUT_VIDEO_ERROR (string 0x3f4027), factor 0x11 and mc_result 0xf100000a. Emulation stops at 0xd1120 before the callback. PI queue access, timestamps and logging are stubbed. No display, memory allocation or codec hardware is simulated.
4. Both 25p and 29.97p yield the same result. Across 65 property values and both TV flags there is no 5760×3840 entry. Property 0x3b returns success at this stage and supplies nominal 7680×4320 (0xdde6c). Property 0x1c supplies 3840×2160 even for 3840×2560 OG. Nominal size may differ from coded size. Neither success nor mismatch alone establishes decoder compatibility. A real test would need evidence of the selected AVC decoder, actual buffer layout, allocation size, and output scaling before considering any change on camera.

The [DMM check](../og-playback/investigation/static/check_playback_dmm.py) reads the 6.02 plain image at 0x2b192000. Run `.venv/bin/python ../og-playback/investigation/static/check_playback_dmm.py`. The mapping at +0xa33c contains 0x498 and 0x5f2. Three records at +0x5518, +0x552c and +0x5540 each contain 30,824,400 bytes (30.82 MB or 29.40 MiB). The [custom AP guard comment](https://github.com/Erlla/sony-a7m4-custom-firmware/blob/429e65f85e10ba07205b7ecca441559fe46956de/native/open-gate/src/ap/playback_guard.c) uses MiB for the decimal figure. A linear 5760×3840 picture requires 33,177,600 bytes at 12 bits/pixel or 55,296,000 bytes at 20 bits/pixel before padding. This is a conditional capacity comparison. The mapping does not prove which pool the AVC decoder selects, or whether the hardware splits, compresses or scales the picture.

### 6.02 YC output buffer check, 2026-12-12

This section asks whether av-cam would accept a 5760×3840 picture once the input stage passes. Run from this directory:

```sh
.venv/bin/python ../og-playback/investigation/static/check_playback_fmt.py     # emulates OutputFormat selector 0x20fb64
.venv/bin/python ../og-playback/investigation/static/check_playback_stride.py  # emulates stride 0x23532c and compares with the pools
.venv/bin/python ../og-playback/investigation/static/check_playback_pools.py   # dumps the DMM pool records
```

1. 0x20fb64 writes OutputFormat, the start structure's +0x29 byte. 8-bit always gets 0xa. 10-bit gets 0xd only when stream params +0x5c/+0x5e are 7680 or 8192 by 4320, otherwise 0xe. Chroma format is not consulted. These results are emulated.
2. Stride 0x23532c gives align32(w)×1.5 for 0xa and 0xe, and align64(w)×1.25 for 0xd. These results are emulated.
3. For progressive frames, 0x234eb8 requires `dmm0.size >= stride × v_size`, otherwise it reports "YC SIZE_ERR NG". v_size and the width come from decoded picture info (0x2293f4 +0x1c/+0x20), so they are the coded size. dmm1 is the bottom field and is not a chroma plane. One DMM unit holds the whole Y+C frame, as shown by 0x2356bc, the ring at +0x54708/+0x54710 and the pop at 0x232150. The smaller pools match this model exactly: 13,271,040 = 4096×1.5×2160 and 3,317,760 = 2048×1.5×1080. The area thresholds 0x21c001 and 0x870001 are 2048×1080+1 and 4096×2160+1. These points come from static reading.
4. 5760×3840 selects pool 0x498, which has three records of 30,824,400 bytes. With 0xa or 0xe it needs 33,177,600 bytes, 2,353,200 short. With 0xd it needs 27,648,000 bytes, leaving 3,176,400. Stock 8K does not fit 0x498 in any format, and 30,824,400 = 2⁴·3·5²·17·1511 is not a frame size. The pool is therefore not an 8K frame buffer.
5. Two points are open. The first is whether stream params +0x5c/+0x5e carry the nominal property size written at 0xddf1c or the coded size. The trace reached 0x20f878 but not its caller. The second is which entry of the decoder capability table at plain.bin 0x1c64b400+0xbaceb0 applies. Entry 0 is 4096×2160 and entry 3 is 7690×4320, as stored, selected by stream param +0x54. The table read assumes av-cam continues contiguously past the 8 MiB carve.
6. 0x498 asks for 8 buffers, but the config provides 3. Stock 4K has a similar shortfall of 15 asked and 8 provided. [build_og_cp_avcam.py](https://github.com/Erlla/sony-a7m4-custom-firmware/blob/429e65f85e10ba07205b7ecca441559fe46956de/native/open-gate/build_og_cp_avcam.py) lines 103 to 108 also map unit type 0x43f onto the same 0x5f2 records.

The 8-bit verdict does not depend on the open points: C0785-style 8-bit 5.7K fails the size check even if the input stage is fixed. 10-bit 5.7K can pass only through the 0xd path, and only if that path is reachable with nominal 7680×4320 parameters.

### Source of the OutputFormat width, 2026-12-12 (static, partial)

Chain from the selector back toward its source. Each step was read from disassembly:

- 0x20fb64 reads `[msg+0x10]` +0x48/+0x5c/+0x5e. Its only caller is 0x20f8c0 in 0x20f878. The only caller of 0x20f878 is 0x21fd98 in 0x21fc84, the imola_common_handler_wrapper message handler. That handler is reached through the thunk 0x225d3c and the locked wrapper 0x221340.
- 0x221340 is called from 0x22df80 in 0x22deb8. There, `msg+0x10` is `0x228d94(this+0x2860)`, which is the dec-state stream params at this+0x28c0.
- 0x22db68 in the START handler 0x22d494 does `memcpy(this+0x28c0, start_param, 0x60)`. The START handler's state-table entry is 0x239474, and the event type is `resource_video_dec_start_param_t`. The same function logs `picture_width`/`picture_height` from start_param +0x5c/+0x5e (0x22d8c8/0x22d904). It also chooses an initial pool from them (0x22d994).
- After the sequence is parsed, 0x2312d8 chooses the pool again from coded dimensions at +0x551dc/+0x551e0 or +0x5520c. The YC size check uses coded dimensions. Pool choice is therefore effectively coded-size based. Only OutputFormat (0xd vs 0xe) depends on start_param.

Not found: who fills `resource_video_dec_start_param_t` +0x5c/+0x5e. No store in the 8 MiB carve matched the layout. The state-machine vtables are not present as plain pointers in the carve or in plain.bin. Stock 4K OG (3840×2560 coded, property 0x1c nominal 3840×2160) plays in the custom-firmware project with stock decoder pools. That does not decide the question either: 10-bit gets 0xe either way, and the pool is chosen again from coded size.

Cheapest discriminator: while a stock 4K OG clip starts playing, capture the av-cam log line `[IMLDECSTAT]picture_height`. 0xA00 (2560) means start_param carries the coded size, so 10-bit 5.7K would get 0xe and fail. 0x870 (2160) means it carries the nominal size, so property 0x3b would reach 0xd.

### Camera run: libmpr property 0x3b for 5760, 2026-12-12

The local design [pb57map_v1](../og-playback/investigation/pb57/expected_mp_pb57map_v1.h.spec.json) changes one instruction in libmpr. At 0x10cda0, `mov w0,#0x1e00` becomes `mov w0,#0x1680`, so 5760-wide 25p/29.97p clips get stream property 0x3b and 7680 gets 0. The emulated classifier confirmed this. It was built with build/build.sh, using readcheck.c levels 18/19/20 (Arcane Lantern, GPL-3.0-only). Hashes: L18 bc031261…, L19 3ba44886…, L20 85410bc9…. It runs on Windows through `CT6_memory_read_check/pb57.py test|read|apply|undo`.

- L18 READY. L19 DONE (1 site written and read back). L18 APPLIED, so the site still held the target bytes after the play attempts.
- C0792 (5.7K AVC 4:2:2 10-bit 29.97p) and C0785 (5.7K 8-bit) both still show "无法显示" (cannot display). This is the same message as stock.
- L9 (rebuilt from readcheck.c; the hash equals the pinned 02033967…) found nothing about playback. The kernel log and /log (AccessLog only) contain no MPR or av-cam lines.
- The custom firmware's H12 album whitelist (0x10cd68) is inside the same classifier, so there is no separate AP width gate in libmpr.

Not established: whether the patched process is the one that performs playback, and which later stage rejects the clip. Candidates are the 0xe size check, the decoder capability entry, a check comparing nominal and coded size, or the display path. Undo: L20, or a cold boot.

### Reads after failure and the control test, 2026-12-12

- Read-only level 31 dumps were taken after the failed Play, in [pbdump/](../og-playback/investigation/pbdump). They covered av-cam data/BSS (1.0 MB, phys = 0x401000000 + image offset; 96% of 0xb89000 matches the file), one heap hop (1.5 MB) and the app's /dev/stream2 window at 0x410200000 (416 KB). None of them contains 5760, 7680×4320 or 0xf100000a, so the decoder state does not survive the failure at these addresses.
- Control [pb57ctl_v1](../og-playback/investigation/pbctl/expected_mp_pb57ctl_v1.h.spec.json): libmpr 0x10cd50 `cmp w1,#0xf00` becomes `#0xf01`, so emulation gives 3840-wide clips property 0. Applied through `pbctl.py` (L18 READY, L19 DONE). An ordinary 4K clip then showed "无法显示" (cannot display) too.
- Conclusion: the patched libmpr classifier is the one used for playback. With pb57map_v1 the 5.7K clips do get property 0x3b, and playback still fails later, in av-cam or the display path. Candidates are the 0xe YC size check (if start_param carries the coded size), the decoder capability entry, a check comparing nominal and coded size, and the 8K output configuration.

## av-cam decoder and display path for 5.7K with property 0x3b (offline, 2026-12-12)

Full analysis in [avcam/REPORT.md](../og-playback/investigation/avcam/REPORT.md). Both replays were rerun locally and reproduced the numbers: `avcam/replay_av.py`, `avcam/replay_display.py`.

- Measured: START +0x5c/+0x5e carry the nominal size from the property (7680×4320 for 0x3b), not the SPS size. START +0x54 is an update interval (1). The capability row is chosen at OPEN from the SA use case. Ordinary playback uses row 3 (7690×4320, depth 1, chroma 2).
- Measured: C0785 (4:2:0 8-bit) gets format 0xa and needs 33,177,600 B per YC unit, 2,353,200 B more than unit 0x498 holds. It fails at 0x234ec0 with 0xe0000004. Changing the size check would overrun a real buffer, so the only real fix is larger DMM records.
- Measured: C0792 (4:2:2 10-bit) gets format 0xd and needs 27,648,000 B, which fits with 3,176,400 B spare. In emulation it passes every host check and reaches DecFmcTx. Three units are enough to submit frames.
- Measured: the display request becomes clip size 2 (8K 16:9). On the CP, PbResize class 4 needs mode mask 0x100, which only descriptor 32 satisfies. 4K (clip 0x10) uses descriptors 26/27.
- Guess: C0792 fails either in Imola decoding (an unobserved hardware reply) or in the 8K display/resize setup. One av-cam code site separates the two: 0x1108a8 `e8 03 1f 32` (clip 2) to `e8 03 1c 32` (clip 0x10, QFHD). With it, the display builds a 4K request while the decoder keeps 0xd. The CT6 helper only maps av-cam 0x381000+0x3000 today, so this site needs a design with MP_AV_FIRST 0x110000 and a code-page write.

## The refusal is in the application, not in libmpr (camera, 2026-12-12)

The earlier playback runs were all made with the camera in PAL mode, which cannot play 29.97p clips, so their results say nothing. Redone in NTSC:

- 3840x2560 10-bit 4:2:2 (C0789, C0790) PLAYS in camera, stock. So a frame larger than 4096x2160 and taller than nominal is not itself a limit.
- 4992x3328 (C0791) shows "无法显示", and still does with pb4992_v1 (libmpr 0x10cda0/0x10cdac: width 4992 takes the 3840 branch, verified in emulation to give exactly the 3840 properties for every rate). og-30p/pb4992.
- 5760x3840 shows "无法显示" with pb57map_v1, with pb57map_v1 + pb57disp_v1 (av-cam 0x1108a8 clip size 2 changed to 0x10, the first level-29 kernel-text write on this camera; og-30p/pbdisp), and with the SPS level byte changed from 6.1 to 5.1 in the file. 4992 with level 5.1 also fails.
- Control: with pb57ctl_v1 applied in NTSC, a normal 3840x2560 clip FROZE the user interface. It did not show "无法显示". So libmpr's classifier does run in playback, and its failure looks different from the message these clips produce.
- Conclusion: the wide clips are refused before that classifier, by the application. appFw.so holds the message screens as scr7110_0007 / scr7110_0008 / scr7111_0008 / scr7111_0009 / scr7172_0001 / scr7172_0002_unabletodisplay_presenter. The cut is between 3840 and 4992 wide, so a 4096 limit is the suspect. Being traced in og-30p/appgate. Later analysis moved the refusal to libmpr: see [appgate/REPORT.md](../og-playback/investigation/appgate/REPORT.md).

## Codec matrix plan for the custom-firmware merge, 2026-12-13

The custom firmware will offer open gate 29.97p in every XAVC S and XAVC HS codec the menu allows. Only AVC 4:2:2 10-bit has a camera clip so far (C0789/C0790 at 3840, C0791 at 4992). Both encoder designs carry all four 29.97p codec rows (read from the design JSON): AVC 4:2:0 8-bit, AVC 4:2:2 10-bit, HEVC 4:2:0 10-bit, HEVC 4:2:2 10-bit. This plan records the three missing codecs per size with the libraries already pinned (no new builds, no flash).

Camera: NTSC, movie mode, full frame, proxy off, SteadyShot off, USB connection Mass Storage. Cold boot before each session.

| Session | Runner | Clips (10 s each, change only the menu between clips) |
|---|---|---|
| A | `run4k.py` (3840×2560) | XAVC S 4K 30p 100M 4:2:0 8-bit; XAVC HS 4K 30p 4:2:0 10-bit; XAVC HS 4K 30p 4:2:2 10-bit |
| B | `run_isolation_B.py` (4992×3328) | the same three |

Pass: `tools/clip/verify_take.py <clip> --width <w> --seconds 10` reports the expected size, 30000/1001, no duplicate frames, e518 = 31683 µs. Undo: cold boot.

### Session A result, 2026-12-13 (3840×2560, run4k.py)

Apply: all 6 steps DONE in one connection; every site read stock before writing, so the cold boot had cleared the earlier stack. Measured with `verify_take.py --width 3840` (Windows kit venv, numpy added):

| Clip | Codec | Mb/s | Frames | Bad intervals | e518 µs | Holds | Verdict |
|---|---|---:|---:|---:|---|---:|---|
| C0833 | AVC 4:2:2 10-bit (`yuv422p10le`) | 139.6 | 345 | 0 | 31683 ×345 | 0 | pass |
| C0834 | AVC 4:2:0 8-bit (`yuv420p`) | 96.8 | 360 | 0 | 31683 ×360 | 0 | pass (new codec) |

XAVC HS 4K offered only 60p in the frame-rate menu with this stack applied, so the two HEVC clips were not recorded. Not yet known whether stock 6.02 offers HS 30p in the same settings.

Stock check after the cold boot: XAVC HS 4K offers only 60p with stock 6.02 in the user's current settings too, so the missing HS 30p is not caused by the patches. HEVC at 29.97p stays untested.

### Session B result, 2026-12-13 (4992×3328, run_isolation_B.py)

Apply: all 6 steps DONE; level 16 og4992cp_v1 found 1 of 5 words already at target in stock, every other site read stock first.

| Clip | Codec | Mb/s | Frames | Bad intervals | e518 µs | Holds | Verdict |
|---|---|---:|---:|---:|---|---:|---|
| C0835 | AVC 4:2:2 10-bit (`yuv422p10le`) | 300.1 | 735 | 0 | 31683 ×735 | 0 | pass |
| C0836 | AVC 4:2:0 8-bit (`yuv420p`) | 297.8 | 300 | 0 | 31683 ×300 | 0 | pass (new codec) |

C0836 came out at about 300 Mb/s for the 8-bit row, like the 10-bit row (the encoder design derives from ogfile57r300m1). Undo: cold boot.

### Bit-rate menu decision, 2026-12-13

Read from the design JSON: each stock XAVC S/HS 4K 30p record-setting item is its own encoder profile. ogfile4992_30_v1 raises only the top profile of each codec to 300 Mb/s (keys 2, 102500, 102408, 101900, 101608); the other rows (keys 5, 102502, 102908, 102910, 102602, 101606, 101906, 101904, 101610) keep stock bit rates. ogfile2560_hs_s_30_v1 changes no bit rate. User choice: keep two tiers (top 300M, lower rows stock) and make the custom-firmware menu label show the real rate while 5K OG is active. Still to record on the test flash: one 4992 clip on a lower stock row (e.g. 60M) to confirm it holds that rate.

## 5184×3456 open gate and unequal 4-stripe test, 2026-12-16

This test checked strict 3:2 open gate at 5184×3456 and 29.97p, where width modulo 128 equals 64 and pixel throughput is 536.9 Mpx/s. The camera ran NTSC movie mode 0x0880 on firmware 6.02 with RAM-only patches.

### Pass 1 with unpatched CP `ispParallel`

Unicorn confirmed that the runtime SplitEE builder at 0x6ccdbf succeeds for 5184×3456 on 7008×4672 with symmetric 2592 plus 2592 halves, `L_read = 3584`, `R_read_start = 3392`, `R_read_w = 3648`, and `hstep = vstep = 5537`.

On live hardware without a CP planner patch, setting output size class 3 at 0x143c7bc to 5184×3456 and 0x143c9b8 to 3 wrote `TZ_ERR_CODE = 0x01000005` at 0x14512e0 and left the live stripe table at 0x1450d70 stale. Starting from a 4992 state left 0x1450d70 at four 1248-pixel stripes. Recording in that state produced clip C0840 with 375 frames in 12.5125 s at 300.2 Mb/s AVC High L6.1 `yuv420p` and 5184×3456. Decoding C0840 reported 0 decode errors, 0 PTS gaps, 0.000000 s A/V drift, 375 RTMD e518 values of 31,683 µs, 0 SLVS-EC errors at 0x12ba690, and 0 repeated frames across 374 transitions on a 60 fps moving target. Only the rightmost 192 columns, x from 4992 to 5183, held uninitialized DRAM because CP rendered only 4992 columns.

### Root cause of 0x01000005 and 2-byte CP fix

Disassembly and Unicorn replay of `cp_isp_parallel_plan_entry` at 0x464ce8 established these facts:

- The stripe selector at 0x430d5c and `ispParallel` at 0x460894 support only 1, 2, or 4 stripes. There is no 3-stripe mode.
- The 4-stripe planner at 0x460920 and the downstream DDL drivers for TDL, DST, MBL, SPC, VFX4B, and SRC0 through SRC3 support unequal stripe widths. For 5184, 0x460920 computes 1312, 1280, 1280, and 1312.
- The failure at 0x14512e0 is a firmware bug in movie entry 0x447100. That function sets `src_on[1]` through `src_on[3]` to 1 and copies output 0 into unused slots, while alignment helper 0xa27698 loops only up to `num_output`. When `num_output` is 2 or 3, unused SRC2 or SRC3 keeps an unaligned quarter-width of 1296 and fails `Isp::calc_i2o` at 0x45eb80 on Isp0 with 0x01000005 or 0x02000005. The still-capture caller at 0x412264 avoids this bug by setting `src_on[2]` and `src_on[3]` to 0.

Patching two bytes in 0x447100, changing 0x44718a from 0x02 to 0x04 and 0x4471a6 from 0x03 to 0x04, sets `num_output` to 4 so all four populated movie slots align to 32 pixels without changing the still path. In Unicorn, widths from 4928 to 5760 in steps of 32 return 0 with distortion correction, MBL, and SPC enabled.

### Pass 2 with the 2-byte CP fix

The RAM test applied the 0x6ccdbf symmetric 2592 plus 2592 SplitEE descriptors, the 2-byte CP patch at 0x44718a and 0x4471a6, and the 5184×3456 `av-cam` and `libmpr.so` tables, then re-entered movie live view on mode 0x0880 at 59.944 Hz VD.

- `TZ_ERR_CODE` at 0x14512e0 read 0x00000000, and SLVS-EC error counters at 0x12ba690 read 0.
- Live 0x1450d70 updated to unequal 4-stripe `vfx_out` widths of 1312, 1280, 1280, and 1312 at offsets 0, 1312, 2592, and 3872.
- Clip C0841 recorded 195 frames in 6.506500 s at 5184×3456, SAR 1:1, DAR 3:2, `yuv420p`, 30000/1001, and 300.01 Mb/s. Audio and video drift measured 0.000000 s, every PTS interval equaled 1001, and all 195 RTMD e518 values equaled 31,683 µs.
- A full `ffmpeg -xerror` decode returned 0 with 195 unique frame hashes and 0 repeated frames across 194 transitions. The moving target band had a minimum MAE of 51.271 and a median MAE of 55.149.
- A 1:1 inspection of frame 60 confirmed clean image content through pixel x = 5183, with no visible seams at x = 1312, 2592, 3872, or y = 1728.
