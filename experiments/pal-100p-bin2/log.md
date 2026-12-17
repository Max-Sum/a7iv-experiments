# Log

## 2026-12-13

- Emulated: 2x2 modes 0x5002 (col 2, 3504x2336) and 0x5004 (col 10, centred 2304x1536), ADC 11, HMAX 356.
- Emulated: HD 100p image record 0xbfa518 via selector 0x255988 (mode 0xae0, sub 3).
- Built ae0bin2c_v1 (25 sites, 44 record bytes). test_l5.py 6/6, kit selftest 21/21 per preset on Mac and Windows.
- Deployed bin2.py, bin2probe.py, bin2pins.json and libs to the Windows kit; launchers 06/07/08 in hd100switch.

## 2026-12-13 ae0bin2w_v1 (full-width 2x2)

- Measured (C0828, ae0bin2c_v1): left 480 output columns black, then the sensor's left edge. The movie receiver's 0x18 f4 delays the line; it does not crop. H crop must happen in the image record.
- Read: Erlla's sony-a7m4-custom-firmware v0.1.5 BODYDATA.DAT (sha256 d10a7e63...) decoded; its CP (firmware/CPAPP-B.cfw015.BIN, d01de832...) holds the full-width record at 0x1113b4. It is 1:1 (3504x2336 in and out, steps 4096). Its front-end words match stock 0x5002 (0xc01a48).
- Read: selector 0x255988 gives 0xae1 -> 0xbfb0d0 (1558x878 -> 1920x1080) and 0xb20/0xbc0 -> 0xbfbc88 (-> 2160x1214). Both join 0xbfa518 and 0x1113b4 as fit samples.
- Read: 0x2b6 of the record = PDAF rows (table 0x38 f13) + 69 in 2x2 modes, + 63 in 3x3. 0x33c = table 0x18 f3 + f4. 0x95e = table 0x14 f3. 0x3b8/0x328 track HMAX.
- Emulated: scripts/sgc.py builds the record (one-stripe FX2 planner checked on three stock samples; fitted words plus hand rules). scripts/gen2.py: 0xae0 on column 2 (0x5002), receiver as 0x5002, 3504x1746 rows at V offset 294, readout (1746+54)/2 = 900. 30 sites, 54 stored-record bytes. scripts/test_l5w.py: ALL PASS 6/6.
- Picture is squeezed 1.129 horizontally (H step 7475, V step 6622). H crop to 16:9 is the next step.
- Libraries: L5 46970ac2..., L6 77ae23c8..., L8 daa85f3e.... Deployed to the Windows kit; bin2.py test: 5 presets x 21 checks pass. Launchers 09/10/11 in hd100switch.

## 2026-12-13 ae0bin2w_v1 on camera, v2 built

- Measured: session CT6_20261213_one_session_2steps wrote all 31 sites of ae0bin2w_v1 (incl. stored record 0x01fd2118) and hd100pal422_v2 L19. 50p recorded normally. Switching to 100p garbled the screen and the camera hung, then rebooted itself to stock.
- Inferred cause, not proven: one-stripe throughput. 3516 x 1754 x 100 = 617 Mpx/s through one stripe; stock peaks at HD 120p (2338 x 1322 x 120 = 371 Mpx/s); the custom firmware's 3.5K HD runs 3504 x 1972 at 60p (~418 Mpx/s) and hides 100p/120p. Its og_cp_branch.c also notes a one-stripe TDL limit of 2464 px (applies after the scaler here: output 1924).
- Read: the wide records (cfw, 0x880 L, 0x821 L) agree with the v1 record wherever they agree with each other, except +0x5ac (4096, v1 had 4092). +0x460 is 880 in cfw and 881 in 0x880 L; v1 had 440 from the two-partition rule. Both fixed in sgc.py.
- Built ae0bin2w_v2: same design at 3504 x 1190 rows (V offset 572, readout 622, PDAF 50): 3516 x 1198 x 100 = 421 Mpx/s, the custom firmware's 60p load. Diagnostic only (squeezed 1.66). test_l5w.py ae0bin2w_v2: ALL PASS 6/6. L5 effa8421..., L6 9326d396..., L8 c4cc7e44.... Deployed; launcher 09 now applies v2.

## 2026-12-13 v2 on camera: reboots too; bisect build

- Measured: C0831 (100p after the first v2 write) is 4:2:0 8-bit with stock geometry, e518 6503: recorded on stock after a reboot. The second v2 session (CT6_20261213) found all 31 sites stock before writing, so the first v2 write had been lost to a reboot.
- Measured: right after the second v2 write the user felt the camera restart. Level 8 (CT6_20261213) reads stored record stock and all 30 table sites stock. ae0bin2w_v2 (421 Mpx/s) reboots the camera as well, so one-stripe throughput alone is not the cause.
- ae0bin2c_v1 (column 10 tables, stock record) recorded at 100p without a reboot. Built ae0bin2ws_v1: the v2 tables with the stock record 0xbfa518 (29 sites). Emulated ALL PASS 6/6. L5 a2ec4c3b..., L6 7402d068..., L8 9240d64c.... Launchers 12 (apply B) and 13 (undo BS). Design JSONs copied to the kit's modding/designs so level 8 can report.

## 2026-12-13 bisect: sensor side works, new image record crashes

- Measured: ae0bin2ws_v1 (W tables, stock record; session CT6_20261213) records 100p without a reboot. C0832: 1920x1080 100p yuv422p10le, 48 frames. Picture whole but magenta, showing the left part of the full-width 2x2 line (stock record reads 2338 px from x 80 of the 3528 line).
- So column 2 (0x5002) with the V window runs at 100p, and the reboot comes from the new 3000-byte record. It also shows that a record whose line is narrower than the sensor line just crops: H crop can be done by moving the read rect instead of colpad.
- Built ae0bin2wa_v1 (new record words below +0x400 only, 170 words) and ae0bin2wb_v1 (from +0x400, 258 words). Emulated ALL PASS each. Launchers 14 (HA) and 15 (HB).
