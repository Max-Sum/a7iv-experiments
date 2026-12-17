# Why the A7 IV shows "Unable to display" on wide AVC clips

The goal was to find the first size-dependent refusal on local Play in firmware 6.02 and the smallest change that clears it.

**Measured in Unicorn.** The failing input is the **16-bit width in the MP4 `avc1` visual sample entry**. The AVC profile/level selector at `libmpr.so+0x2256fc` accepts exactly 3840 and 4096 in its 4K branch. A width of 4992, 5248, 5376 or 5760 returns error 3. The separate resolution converter returns 3, the normal 4K enum, for all four. The identical numbers have different meanings.

**Measured in Unicorn.** Two paths reach the same local dialog. A failed property reread leaves the movie format at zero and the application predicate returns reason 1. With a valid cached record the predicate passes, then the movie reader encounters the same width check during open. Its error callback produces reason 1 again. The controller opens **`dlg_ply034`**, screen `0x41e`. The matching English and Chinese resources read **"Unable to display."** and **"无法显示。"**

**Inferred for the camera.** This explains the NTSC results and why the previous stream-only changes did not help. The camera's SIDB record, runtime flag and callback timing were unavailable. The replay establishes both paths under stated conditions. It cannot identify which ran for any individual clip. No camera or other device was accessed. The target MP4s were absent from this workspace. The replay uses their supplied dimensions and synthetic properties.

## Minimal change and its limits

**Measured, byte-checked and emulated.** Each row changes one aligned AArch64 instruction. Addresses are ELF virtual addresses before load bias. For both sites the executable PT_LOAD has file offset equal to VA. Bytes are in file order. The script changes only its Unicorn memory.

| Purpose in `libmpr.so` | ELF VA | File offset | Stock bytes | Replacement | Change |
|---|---:|---:|---|---|---|
| Clear the earlier AVC refusal | `0x22578c` | `0x22578c` | `00 11 00 54` | `02 11 00 54` | `b.eq 0x2259ac` becomes `b.hs 0x2259ac` |
| Optional later 8K stream mapping on a stock classifier | `0x10cda8` | `0x10cda8` | `61 fb ff 54` | `68 fb ff 54` | `b.ne 0x10cd14` becomes `b.hi 0x10cd14` |

**Measured.** The first row alone clears the property error in both paths. The comparison at `0x225788` is against 4096. The new unsigned branch admits every AVC width at least 4096 into the existing 4K profile logic. It preserves 3840, smaller widths, HEVC dispatch, and the remaining checks on rate, GOP, chroma, depth and bitrate. It does not rewrite dimensions. The selector is shared. Both MP4 property routines, record-info reconstruction, and the third caller at `0x225e24` see the change. That third caller still has a separate width check at `0x225e68`. The change admits untested and oversized inputs to profile selection. It does not establish decoder compatibility.

**Measured.** With only the first row, the separate stream classifier still returns 0 for the four wide sizes. The second row changes its comparison against 7680, after the 3840 and 4096 cases. It maps widths 3841 through 7679 except 4096 onto the existing 7680 rate logic. At 29.97p this gives `0x3b`. Native 3840, 4096, 7680 and values above 7680 keep their previous results. This site has no bit-depth or codec filter. Treat it as an alternative to the earlier classifier edits. Its behavior depends on the original neighboring instructions at `0x10cda0` and `0x10cdac`.

**Measured.** Keeping the earlier [pb4992 edit](../pb4992/gen.py) or [pb57map edit](../pb57/expected_mp_pb57map_v1.h.spec.json) and adding only `0x22578c` also clears the earlier check in emulation. The separate classifier returns `0x1c` for that 4992 test and `0x3b` for that 5760 test. Neither prior edit alone cleared the error. See [the last four cases](replay.txt).

**Inferred recommendation.** For the 5760×3840 10-bit test with the existing 5760 mapping, the only new instruction needed for this refusal is the first row. A stock configuration needs a suitable downstream stream mapping too. The [prior decoder analysis](../avcam/REPORT.md) reports that 5760×3840 8-bit 4:2:0 exceeds one buffer under the nominal 8K property. Do not infer successful or safe 8-bit playback from a passing application check. No display, decoder, or camera playback test was performed here.

## Width provenance and experiment

**Measured.** The MP4 video-entry path at `0x1f71c0` calls `0x1eaf28`. At `0x1eaf9c..0x1eafc0` it assembles big-endian width and height from payload offsets `0x18/0x1a`, or `0x20/0x22` from the start of an ordinary eight-byte-header `avc1` box. Stores at `0x1f7208/0x1f7210` put them at entry-node `+0xa/+0xc`. The first video sample description is selected through `0x1cc004` and `0x1f02c4`. The loads and stores at `0x1cc10c..0x1cc118` copy them to `+0xc/+0xe`. Then `0x226508..0x226520` copies them to video info `+0x1c/+0x1e`.

**Measured.** Both property routines call `0x226468`. They copy the dimensions into profile input `+0x2a/+0x28` at `0x228e44..0x228e50` and `0x22911c..0x229128`. The profile calls are `0x228e80` and `0x229158`. FourCC `0x61766331` selects AVC. At `0x225728` the routine loads width alone. Above 1440 it considers 3840, 4096 and 1920 in that order at `0x225780..0x225794`. A miss reaches `mov w0,#3; ret` at `0x225720`. No height, XML, `tkhd`, or SPS level participates in this branch. The replay supplied no XML, `tkhd`, or SPS. It supplied a parsed stream context around the actual emulated visual-entry parser.

**Measured.** The resolution call at `0x228f0c` or `0x2291e4` still runs on a profile failure. Its helper `0x2223a8` maps 1280×720 to 1, 1920×1080 to 2, 3840×2160 to 3, 4096×2160 to 6 and 7680×4320 to 4. Its fallback is 3. The media-profile XML helpers in the brief do not supply this width. The enclosing property wrappers preserve the profile error in `w5` or `w21`.

**Measured in Unicorn.** These are synthetic 29.97p AVC long-GOP inputs. "Decision" uses the MP4 reread path. Zero means continue. The reader column reports the independent file-open property result. The stream column is a separate call with both changes, never a decoded frame.

| Input | Stock resolution | Stock profile / reader error | Stock movie words | Decision before / after first row | Stream with both |
|---|---:|---:|---|---|---:|
| 3840×2560, C0789/C0790 geometry | 3 | 0 | 3, 2 | 0 / 0 | `0x1c` |
| 3840×3328, height control | 3 | 0 | 3, 2 | 0 / 0 | `0x1c` |
| 4095×2560 | 3 | 3 | 0, 0 | 1 / 1 | `0x3b` |
| 4096×2560 | 3 | 0 | 3, 2 | 0 / 0 | `0x29` |
| 4097×2560 | 3 | 3 | 0, 0 | 1 / 0 | `0x3b` |
| 4992×2560, width control | 3 | 3 | 0, 0 | 1 / 0 | `0x3b` |
| 4992×3328, C0791 geometry | 3 | 3 | 0, 0 | 1 / 0 | `0x3b` |
| 5248×3456 or 5376×3584 | 3 | 3 | 0, 0 | 1 / 0 | `0x3b` |
| 5760×3840, 10-bit or 8-bit | 3 | 3 | 0, 0 | 1 / 0 | `0x3b` |

**Measured.** At 140000 kb/s, 10-bit 4:2:2 returns packed profile `0x017a0033` on success. At 301000 kb/s it returns `0x01640033`. The synthetic 100000 kb/s 8-bit 4:2:0 case returns `0x01640033`. These are inputs to the test, not readings of the camera's bitrate field. A useful counterexample is 4096×2160 AVC long-GOP. The profile passes, but resolution 6 has no such app format and produces `(3,0)`, reason 1. The 4096×2560 control falls back to resolution 3 and passes.

## What the application predicate reads

**Measured.** `appFw.so+0x2e2a234` references the full `model::is_movie_playable_content` signature at `0x4b16358` and `model_data_utility.cpp`. Its inputs are selector `w0`, recording-rate setting `w1`, shooting mode `w2`, and a pointer in `x3` to an `0x84`-byte movie record. Unicorn recorded only two four-byte reads by offset, `+0` for frame-rate enum and `+0x14` for movie format. It never reads pixel dimensions. The ordinary NTSC 29.97p AVC 4K pair is `(3,2)`.

| Clip rate enum | NTSC selector 0 | PAL selector 1 | Special mode |
|---|---:|---:|---|
| 0, 3, 6, 7, 9, 11, mask `0xac9` | 0 | 5 | 3 if mode 1 and setting 8 |
| 2, 4, 5, 8, 10, mask `0x534` | 4 | 0 | 3 if mode 1 and setting 8 |
| 1, exact 24.00p | 2 | 2 | 0 if mode is nonzero and setting 8 |
| Greater than 11 unsigned | 1 | 1 | 1 |

**Measured.** Format 0 overrides the result to 1 at `0x2e2a368..0x2e2a36c`. Format 6 also gives 1 when feature `0x87` is off, and format 7 gives 1 when `0x183f9c4` returns zero. Both feature results were varied. With NTSC and ordinary settings, `(0,2)` passes and `(3,0)` fails. Format zero is decisive in the failed-read case. In PAL, valid `(3,2)` instead gives 5.

**Measured.** The local sequence starts at `0x348f824`, calls `start_playback_movie` at `0x348f888` or `0x348f8e0`, then follows `0x348c648`, `0x348ad24`, `0x348ad3c`, and `0x2e2a234`. The result controls `0x348ad44` and `0x348c660`. Success goes to `0x348c760`. The first-frame-pause sequence also calls the predicate at `0x31cae58`.

### How the movie words are populated

**Measured.** The source switch at `0x348c5d4` tests sequence `+0x192c == 1`. Initialization at `0x348aa30..0x348aa38` uses getter `0x28ecd08`. The update at `0x348c9dc` comes from selection output `+0x1200`. That value comes from `sidb::recordInfo+0x61a` at `0x360db6c..0x360db80`. The SIDB unpacker at `libmpr.so+0x28e870..0x28e878` extracts bit 3 of packed record byte 6. **Inferred name.** Parameter ID `0x182` corresponds to `content_info_is_previsional_repair` in the ordered name block at `0x5029c8a`. The script seeds both the sequence and the returned record with the same flag.

- **Measured, flag clear.** `0x348c54c` calls `0x35a958c`, then `0x360d5e0` calls `sidb::Select` at `0x360d634`. The app reads validity byte `+0x26`, rate word `+0x40` through `0x36089cc`, and codec/GOP/resolution at `+0x28/+0x2c/+0x30` through `0x36054dc`. Output `+0xa74/+0xa88` becomes the movie pair. The cached record copy starts at `0x348c750`. A nominal valid record gives `(3,2)` at **every** tested width.
- **Measured, flag set.** At `0x348c5fc` the app clears an `0x88`-byte result. At `0x348c608` it calls `0x35a898c`, then `0x360ca50`, then `mpr::GetMovieProperties` via PLT `0x17165a0`. In libmpr, `0xc45fc` selects the path from SIDB, checks the path-valid byte at `0xc47e8`, and calls `IntegPlayGetRecordInfo` at `0xc4860`. That calls `IntegPlayGetRecordInfoFromMp4` at `0xc32c8`, which calls `0x228d4c` at `0xc31e0`. This route reparses the MP4 even with nominal values in SIDB.

**Measured.** On success, movie-property offsets `+0xc/+0x10/+0x14/+0x24` supply codec, GOP, resolution and rate. They become record offsets `+0x28/+0x2c/+0x30/+0x40` at `0xc32dc..0xc3300`, then MPR output `+4/+8/+0xc/+0x18` at `0xc48a0..0xc48cc`. The app maps AVC/GOP/resolution `(0,0,3)` to format 2 and maps rate `0x1df853` through libmpr `0x2222fc` to enum 3. On error, `0xc4868..0xc489c` returns MPR status 2. The app converts it to `0xbd`, writes only the error word and exits at `0x360cac0`. The caller copies the zeroed payload at `0x348c61c` without checking that status.

## How both failures reach the dialog

**Measured, early refusal.** `0x348ad4c..0x348ad68` forms event `0x010000db` with the reason at packet `+0xc`. The event sender at `0x252fab8` forwards 28 bytes to `0x363f898`. The name table at `0x57c1988` identifies `MODEL_MOVIE_PLAY_START_FAILED`. The sequence also sets parameters `0x1b8c` and `0x2775` to 1. The latter is consistent with `is_movie_playback_failed`. Index-playability state is not an input to this predicate.

**Measured, reader refusal with a valid cache.** The reader-start request at `libmpr.so+0x112ee4` queues `0x10000000`. The worker calls `0x1111cc` at `0x114d04` and schedules `_open_file` through the pointer at `0x301b00` to `0x1166d8`. After successful file open it calls the second property routine `0x228fa8` at `0x116840`. Error 3 calls the error reporter at `0x116880`. With compatible audio, `0x11697c` skips the success call at `0x1169b8`. The queued result is `(0x40000003,3)`. The consumer at `0x114c30..0x114c84` discards nonzero status. A synthetic success reply takes the path at `0x114d38`. The stream classifier call at `0x1142e0` is separate and was never reached during the failed property checks.

**Measured, conditional callback replay.** The replay sets preparation state 1, an active error object, no content change and the registered callback pointers. `SendMovieReaderStart` installs `PlayingMovieErrorCb` at `0x103a38..0x103a48`. The reporter at `0xfe0e8` calls it through `0xfe1c4`. `0x100a90` calls `0x1008d4` and reports start failure status 2 through `MoviePlayer::Callback`, `CallbackPoint`, `RecvPbStartCmp` and `0xc0d78`. The event sent at `0xc0e34` is `0x1010` with status 2 at `+4`.

**Measured.** The app registers `0x361d4e0` at initialization offset `+0xb0` via `0x3609a40..0x3609a48`. Libmpr stores this slot in `gp_evtPbStartFinishedFunc` at `0xb7518..0xb7524`. The app callback copies status to the wait slot at `0x361d52c..0x361d530`. The app consumes it at `0x362499c`, returns `0xbd` to `0x348eac8`, calls PbStop and sends the same event and reason at `0x348ebac..0x348ebd0` and `0x348f1e8`. A status-zero control does not send that failure event.

**Measured, UI replay.** The model dispatcher at `0x1b712c4` uses `0x1b68490` and table `0x3e5e288` to select slot `0xd0`. The member pointer at `0x58d0808` leads to `process_MODEL_MOVIE_PLAY_START_FAILED` at `0x1baa124`. The script supplies the reason at received `ds_event+0x14` across the unmodeled transport. Reason 1 requests screen `0x41e` via `0x1b94cf4` with either value of feature `0x8d`. Reasons 2 through 5 select the two 24p and two region dialogs when that feature is enabled.

**Measured, resources.** The screen-name table labels `0x41e` as `dlg_ply034`. The caution table begins at `0x59b3a88` with stride `0x78`. Entry `0x59b3ce0` contains `0x41e` and pointer `0x4364490`. The actual resource getter at `0x241343c` selects ID `0x0200a052`. The language banks use the same low 24 bits with tag `0x1e`. In `firmware/plain.bin`, key `0x1e00a052` precedes the English string at `0xb9d64d4` and Chinese at `0xbf44ce4`. **Inferred.** The key correspondence is corroborated by all four neighboring reason dialogs. The six `scr711x` and `scr7172` presenters are not the target of this transition. The two suggested log strings are from PTP remote play/pause at `0x34de980`, `0x34dec94` and `0x34e0708`.

## Reproduction and evidence limits

Run from this directory. The scripts use only local files and the existing virtual environment.

```sh
	../../../../.venv/bin/python -B replay.py
	../../../../.venv/bin/python -B inspect_fw.py a dis 2e2a234 140
	../../../../.venv/bin/python -B inspect_fw.py a calls 2e2a234
	../../../../.venv/bin/python -B inspect_fw.py m dis 2256fc a0
	../../../../.venv/bin/python -B inspect_fw.py m calls 2256fc 2223a8 228d4c 228fa8 7b720
```

[Replay](replay.py) verifies SHA-256 for `firmware/appFw.so` and `firmware/libmpr.so`. [ELF inspector](inspect_fw.py) reads addresses, symbols, calls and relocations. [Captured output](replay.txt) includes the predicate matrix, dialog strings, four stock/patch combinations, and the two previous designs. [Decision log](decisions.tsv) records the investigation.

**Scope.** Unicorn executed the AArch64 routines in stages. File open, SIDB selection, thread scheduling, OS event transport, successful unrelated setup, audio parsing, error-object activation and feature results were supplied or stubbed. The test links the parsed sample entry into the synthetic MP4 context and feeds the actual completion bytes across the asynchronous boundary. It stops the successful reader at `0x1169b8`. A separate invocation checks the later stream property. The observed camera behavior comes from the [NTSC retest](../../../og-30p/log.md). Neither the database flag nor the success of the changed code on hardware was measured.
