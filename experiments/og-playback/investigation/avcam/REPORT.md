# Why the A7 IV rejects two 5760×3840 AVC movies

The goal is to explain "无法显示" on firmware 6.02 after the reader reports property `0x3b`. The two clips take different decoder output paths.

**Measured.** The first reproducible size failure is **C0785's progressive YC frame check** at `0x234ec0`. C0792 passes that same check. The display code constructs a valid 8K request for both. No observed error from the camera identifies C0792's first failing check.

| Synthetic AVC output at 5760×3840 | C0785 | C0792 |
|---|---:|---:|
| Recorded samples, as supplied | 4:2:0, 8-bit | 4:2:2, 10-bit |
| START dimensions | 7680×4320 | 7680×4320 |
| OutputFormat | `0xa` | `0xd` |
| YC stride, bytes per row | 8,640 | 7,200 |
| Bytes required by av-cam | 33,177,600 | 27,648,000 |
| Bytes per configured unit | 30,824,400 | 30,824,400 |
| Bytes left per unit | **−2,353,200** | **+3,176,400** |
| Result with three successful allocations | `0xe0000004`, YC SIZE_ERR | Reaches DecFmcTx submission |

**Measured** means a read of firmware bytes, a cited prior observation, or a Unicorn result for stated inputs. **Inferred** means a conclusion from those results. **Guess** means a ranked possibility that needs an unavailable runtime value. **Inferred.** The two processors run asynchronously. The order of the tables below does not establish which reply arrived first.

**Scope.** The [camera observations](../../../og-30p/log.md#camera-run-libmpr-property-0x3b-for-5760-2026-12-12) and [4K control](../../../og-30p/log.md#reads-after-failure-and-the-control-test-2026-12-12) establish that the classifier matters and that both mapped clips failed. The clip formats come from the task and [the retest](../../../og-30p/log.md#57k-retest-after-a-and-b). No MP4 for either clip was present in this workspace. I supplied their dimensions and sample formats, and simulated successful codec replies unless testing an error. I used no device, changed no firmware, and did not decode an actual frame.

Addresses without a prefix are av-cam offsets, equal to VA minus `0xffffffc001000000` and to `firmware/plain.bin` offset minus `0x1c64b400`. Library addresses are ELF VAs. CP addresses are `firmware/CPAPP-B.BIN` file offsets, with Thumb VA equal to offset plus `0x108000`. Byte strings are in file order.

## What most likely stops each clip

### C0785

1. **Inferred, high confidence if the decoder returns a full-size picture.** One YC allocation is too small. **Measured.** `0x234eb8` loads `dmm0.size`, `0x234ebc` multiplies stride by height, `0x234ec0` compares them, and `0x234ec4` accepts unsigned greater than or equal. The failure reaches the log at `0x234ef8` and the error event at `0x234e94`. The replay received event `0x219` with result `0xe0000004`. The exact threshold was 33,177,600 bytes. One byte less failed.
2. **Guess.** An earlier Imola parse or picture failure could mask the size error. The display resource and startup conditions below are also shared with C0792. Neither possibility removes the measured capacity problem.

**Measured, value that would have to differ.** The three stock size words in plain.bin at `0x2b197520`, `0x2b197534`, and `0x2b197548` contain `d0 57 d6 01` each. A full-size `0xa` frame needs a real allocation of at least 33,177,600 bytes, encoded as `00 40 fa 01`. Three such allocations need 99,532,800 bytes, **7,059,600 more** than the three configured records combined. The value tested is the size in the allocation reply, copied into the ring. Changing a reported size or skipping the comparison would leave the allocation short. Selecting the 10-bit format for 8-bit samples has no demonstrated support.

### C0792

1. **Guess, low confidence.** I rank an Imola AVC parse or picture rejection first. Those are the first unobserved codec results that can reject the actual 5760×3840 AVC 4:2:2 stream even when the host accepts the channel dimensions. The replay finds no host rejection specific to 4:2:2. No actual SPS profile, level, reference count, or hardware result was captured. An unconditional "AVC stops at 4K" conclusion is unsupported.
2. **Guess.** Next is failure to complete 8K display or resize setup, or to process the 5760×3840 output as that nominal class. The command parsers accept it. The playback resize implementation has one eligible 8K resource in the initial configuration. Its live availability, the selected display path and the final reply are unknown.
3. **Guess.** A different returned picture size, a smaller allocation, no available unit, or a later queue stall would also explain failure. The configured unit count alone does not stop first-frame submission. The 4096×2160 channel row would be decisive if the camera used a streaming use case. Ordinary local playback points to the larger row.

**Measured, conditional value for the first hypothesis.** In the parse case the byte at decoder state `+0x551c8` would have to be a success result, normally `00`, instead of failure `01`. The load at `0x230598` is `88 02 40 39`, the compare at `0x23059c` is `1f 05 00 71`, and `0x2305a0` branches past the error for a value other than 1. The picture equivalent is state `+0x55488` at `0x2306c4/0x2306c8`, with the same load and compare bytes. Injecting `01` at either produced `0xe0000005`. Injecting `00` with a valid skip field continued. **The current runtime byte is unknown.** The instruction bytes are known. There is no justified static replacement for a failed hardware decode. A successful 5760×3840 `0xd` picture fits by 3,176,400 bytes.

**Measured, independent display control.** At `0x1108a8`, `e8 03 1f 32` supplies clip size `02` for 7680×4320. The existing QFHD case at `0x1108e4`, `e8 03 1c 32`, supplies `10`. Changing only the synthetic display dimensions to 3840×2160 changed only that request byte and retained cached `0xd`. The receiver chose its 4K resources. This isolates the display hypothesis without changing the YC requirement. It does not prove the resulting picture would scale correctly. Changing the **reader** to `0x1c` instead selected `0xe` and failed at 33,177,600 bytes.

## Where START and channel creation get their values

**Measured.** There are two different fields at `+0x54`. The START sender writes an interval. The channel creator writes a use-case enum before START. Neither field is an SPS width.

| Record | Source and destination | Result |
|---|---|---|
| Picture information, or PI | `firmware/libmpr.so` `0x1142e0/0x1142e4` store the property at PI `+0x3f`. `0x114304/0x114308` and `0x114318/0x11431c` use `0x10d5b8` and `0x10d5d4` for PI `+0x41/+0x42`. | With mapped property `3b`, the chroma and depth bytes are `00 00` and `02 01` respectively. |
| Video input result | `0xdd744` sets `x1 = video + 0x188` at `0xdd784` and calls `0xdd968` at `0xdd78c`. PI `+0x3f` is read at `0xdda24`. The property switch at `0xdde04` uses `0x336860` and lands at `0xdde6c`. Stores at `0xddf1c/0xddf20` write result `+0x24/+0x26`. | Video `+0x1ac/+0x1ae` contain `00 1e e0 10`, or 7680×4320. |
| START, 96 bytes at `sp+0x70` | `0xdd880/0xdd884` copy depth into `+0x48`. `0xdd894/0xdd89c` write 1 at `sp+0xc4`. `0xdd8b4..0xdd8c0` copy video `+0x1ac/+0x1ae` to `sp+0xcc/+0xce`. `0xde478/0xde49c` name the interval `update_interval_vfc`. | START `+0x54 = 01 00 00 00`. START `+0x5c/+0x5e = 7680/4320`. The SPS has not been parsed. |
| Event and consumer | `0xdd8cc` calls the parameter logger. `0xdd8d0..0xdd900` build and send `2103/0201/0068` with a 0x60-byte payload via `0xdca98`. `0x239474` calls `0x22d494`. `0x22db68` calls the copy at `0x228d80` to state `+0x28c0`. | The receiver logs width and height at `0x22d8c8/0x22d904`. The replay compared all 96 bytes at sender and destination. Transport was modeled by copying the event payload. |
| Decoder format | `0x22deb8` gets START via `0x228d94`, stores its pointer at message `+0x10` at `0x22df0c`, then calls `0x221340` at `0x22df80`. `0x225d3c` leads to `0x21fc84`, `0x20f878`, and `0x20fb64`. | The copy at `0x20fb20` caches the result at handler `+0x268f0`. Its byte `+0x29` drives stride at `0x234984`. |
| Display timing | `0x10f068` supplies timing `+0x108`. `0xd0fbc/0xd0fc0` pass another `+0x10` to the same PI reader. `0x10b5e4/0x10b5e8` read timing `+0x13e/+0x13c`. Separately `0xdd8ac` calls `0xe7098` and `0xf54e8` to cache the dimensions for video output. | Both consumers receive nominal size. `0x22dc08..0x22dc14` also forward it to `0x2795f8`, which only stores it. |

### The capability row comes from OPEN

**Measured.** In `firmware/libInfraAvbbc.so`, the Astra movie OPEN builder calls `GetSaUseCase` at `0xe8ebc` and stores its return at host OPEN `+0x76` at `0xe8ed4`. `0x13ecd8` selects state 4 for `RcvDecOpenHD`. `0x13e3b8` maps it to SA 0. `RcvDecOpenPbStreaming` at `0x13ee78` selects state `0x26`, mapped to SA `0x26`. The separate libmpr `sb_pbStreaming` choice at `0x1017b8..0x1017d0` writes host `+0x70`.

**Measured.** av-cam `0x101328/0x10134c` log host `+0x76` as usecase. `0xdd08c/0xdd0c8` put it in resource OPEN `+0x0c`. `0x22cf24` saves OPEN at state `+0x2870`. `0x22d008/0x22d02c` place the 0x50-byte copy at channel message `+0xa8`. `0x224c48..0x224c94` unpack it. `0x21f9ac..0x21fa24` write the internal use case at create record `+0x54` and core at `+0x58`. The row selection at `0x20e75c..0x20e798` precedes the 20-byte lookup at `0x20e7d0..0x20e838`.

| OPEN input | Create `+0x54` | Row and bytes at its start | Consequence for both clips |
|---|---:|---|---|
| XAVC S, ordinary SA 0 | `0xa`, DEC | 3 at `0xbaceec`, `0a 1e e0 10 01 02` | 7690×4320, both nominal and 5760×3840 within bounds |
| XAVC S, SA `0xf` | `0xb` | 3 | Same bounds |
| XAVC S, SA `0x26` or `0x27` | `0xe` | 0 at `0xbaceb0`, `00 10 70 08 01 02` | Both dimensions exceed 4096×2160 |
| Stream type `0x11`, HEIF | separate case | Area above `0x1fe000` selects row 1, 4096×2160. Otherwise row 2, 1920×1088. | Inapplicable to AVC |

**Measured.** All 80 bytes of the four rows exactly match the [saved camera RAM span](../pbdump) at span offset `0x23eb0`. Row 3 really says **7690**. At `0x20ef30..0x20ef5c` the code passes the packed values to ImolaCreateCh. This is a channel configuration. I found no host comparison of SPS width against that row. **Inferred.** Ordinary local playback most likely uses row 3. The actual OPEN message and the hardware's interpretation of its dimensions are unobserved.

### Does this path support 4:2:2?

**Measured.** Yes at the host interface. The capability rows all carry depth 1 and chroma 2, logged at `0x20ea44/0x20ea78`. The separate encoder table at `0x38393c` supplies a cross-check on the Imola encoding. `0x21b8fc..0x21b918` match source chroma and depth at row `+0x14/+0x18`. Names come from `0x2730e0/0x273104`. `0x214740..0x214764` copy Imola depth and chroma from `+0x82/+0x83`. All 183 rows for 4:2:2 10-bit map to `01 02`. All 506 4:2:0 rows map to chroma 1. The encoder's `0x217584..0x2176dc` also maps 4:2:2 10-bit with YC compression 5 to `0xd` and compression 6 to `0xe`, using the same stride table.

**Inferred.** The decoder config allows 10-bit 4:2:2. Its `0xd` layout is consistent with compressed YC. The 55,296,000 bytes for linear packed 4:2:2 10-bit do not describe the allocation check. The evidence does not establish that Imola accepts every AVC profile, level or reference-frame requirement at this resolution.

## Validation map

Each **M** row is measured in firmware or emulation. **I** marks an inference. **Unknown** means the firmware consumes a response that the offline replay cannot establish. Pass means the supplied values clear the stated local condition.

| Check and address | Condition or action | C0785 | C0792 |
|---|---|---|---|
| M. PI status `0xddbd8..0xddbe8`, names `0x307890`, status `0x307aa0`, dimensions `0xdde04` | Property 0 gives status 2 and 0×0. `0xd0ff4` reports input error `0x11/0xf100000a`. Property `0x3b` gives status 0. | Pass mapped | Pass mapped |
| M. OPEN `0xcfca4`, `0x228c74..0x228cf8` | File enum 5 becomes XAVCS_MP4 type 4. Mask `0x43e08` rejects types 3, 9 through 13 and 18. ES address and size must both be nonzero. | Type passes, ES assumed valid | Same |
| M. Channel memory `0x20e3d8..0x20e4f4`, `0x20e704`, `0x21fa48/0x21fa8c` | On a fresh ordinary channel, allocate `0x47c/0x47e` for internal frame and ES storage. Streaming uses `0x47d/0x47f`. Allocation failure logs at `0x20e744`. Channel object must exist and returned ID must be below 8. | Unknown, ordinary row fits | Same |
| M. Initial extent `0x22d95c..0x22da54`, completion `0x22ac8c..0x22acfc` | With OPEN `+0x38 == 0`, query extent for the nominal area. A nonzero query result enters the error path. Completion stores ready/address/size at state `+0x55a30/+0x55a38/+0x55a40`. | `0x498`, target 8, reply unknown | Same |
| M. START guards `0x22dad8..0x22db08` | Incoming AUGI and picture-info pointers must be nonzero. The depth check reads the **previously stored** START `+0x48` before `0x22db68` copies the new event. Accept 0 or 1. | Pass with valid pointers and zero initial depth | Same |
| M. Format `0x20fbb0..0x20fc4c` | HEIF gets 5. Movie depth 0 gets `0xa`. Depth 1 gets `0xd` only for 7680 or 8192 by 4320, else `0xe`. Other depths log illegal BitDepth. No chroma branch. | Pass, `0xa` | Pass, `0xd` |
| M. Start and mapping `0x20f99c/0x20f9e8/0x20fb04`, `0x230d74..0x230dc8`, `0x22ec40/0x22ec98` | Parameter allocations and DecStart must succeed. Wait for extent, YC map and result ID 4. Result retrieval error or result byte 1 signals an error. | Unknown | Unknown |
| M. Parse `0x231068/0x23106c`, `0x231100..0x231120`, `0x230560..0x230640` | Parse submission must return zero. ID `0x12` waits, `0xa` handles parse done. Get-result error or byte 1 emits `0xe0000005`. AVC profile, level, chroma and depths are logged at `0x22ef08/0x22ef48/0x22f004/0x22f204/0x22f244`. No host whitelist in that block. | Unknown, synthetic success passes | Same |
| M. AVC dimensions `0x228dc0`, `0x31e200`, `0x2311e8..0x231324` | Type 4 yields codec selector 1. AVC takes parse output `+0x2c/+0x2e` at state `+0x551f4/+0x551f6`. Area selects the pool. No nominal equality check here. | `0x498`, target 8 | Same |
| M. EBC mode `0x231190..0x2311c0`, `0x2313a0..0x2313bc`, `0x212dc8..0x212e44` | Compare mode computed by `0x20f0a4` to cached handler `+0x268ec`. Mismatch requests internal stop and reopen. | Mismatch for all three tested SEI categories | Match for 1 and 2, reopen for 0 |
| M. Picture submission `0x234038`, `0x231af4/0x231b48`, `0x2314d4..0x2314f4` | Require an available decoder command, valid input and space in the 16-result queue. Nonzero DecAPicture result enters the error path. | Unknown | Unknown |
| M. DecVldDone `0x230688..0x2306cc`, `0x230778..0x2307a4` | Reject retrieval failure, result byte 1, or skip reason at `+0xa` equal to 1 or above 3. Reasons 0, 2 and 3 continue. Nonzero conceal reason here is logged. | Synthetic success passes | Same |
| M. Picture metadata `0x232ff8..0x2330f8`, `0x2353ec`, `0x233168..0x23319c` | AVC copies VLD `+0x34/+0x36`. Unsupported aspect logs at `0x23551c` and returns 6 at `0x235528`. Caller stores it and continues. Metadata byte `+0x28` uses START depth and nominal size. | Aspect 6, byte 6 | Aspect 6, byte 5 |
| M. YC readiness `0x23574c`, `0x235664`, `0x232008..0x232154` | Require a free transfer command, one queued progressive picture and one successful DMM reply. Empty ring waits. Interlaced AVC needs two entries. | Pass with one or three | Same |
| M. Geometry `0x234a20..0x234a40`, `0x234da4..0x234dbc` | Width and height must be even. Stride must be a multiple of 16. Odd width or height triggers `0xe0000004` before the byte comparison. | Pass | Pass |
| M. YC capacity `0x234eb8..0x234ec4` | One unit must cover the entire progressive output. Separate interlaced checks are at `0x234fac` and `0x235148`. | **Fail** | **Pass** |
| M. Transfer `0x232808/0x232848`, `0x2308a0/0x2308f8/0x23099c` | DecFmcTx submission must return zero. Retrieval failure, result byte 1 and nonzero transfer conceal reason have error paths. | Unreachable with stock size | Reaches call, reply unknown |

**Measured.** The frequently cited `+0x551dc/+0x551e0` and VLD `+0x1c/+0x20` are the selector-0 path at `0x2312b0` and `0x234d78`. Selector 2 uses `+0x5520c` and VLD `+0x4c/+0x4e`. The AVC probes leave the alternate size fields zero. At `0x22f594/0x22f5d0` the parse fields are explicitly logged as OutputFrameWidth and OutputFrameHight. **Inferred.** A full-resolution, uncropped 5760×3840 result is reasonable. It is not a measured hardware response. Injecting 7680×4320 at VLD instead requires 41,472,000 bytes even in `0xd` and fails.

**Measured.** The EBC comparison uses category 2 absent the `0x494d4944` signature, otherwise 1 for the following word equal to 3 and 0 for other values. For categories 0, 1, 2 respectively, the requested modes are 5, 1, 1 for C0785 and 4, 0, 0 for C0792. The initial mode is 0. State entries `0x36cba0/0x36ca08/0x36c6d8/0x36c540/0x36ca20` lead through INTERNAL_STOP, INTERNAL_CLOSE, INTERNAL_OPEN, INTERNAL_START and DECODING. Actions `0x235e0c/0x235e64/0x235ec8/0x235f1c` stop, remove, reopen and restart the channel. **Inferred.** This is a recovery path. Its completion is unknown. The YC test runs independently after a simulated successful decode.

## Buffer counts and sizing

**Measured.** Both `0x22d9a0..0x22d9ec` and `0x2312d8..0x231324` select by area. The second writes unit type at state `+0x55168` and target count at `+0x55a44`. DMM offsets below are relative to plain.bin `0x2b192000`.

| Pixels | Unit | Map offset and key | Target | Configured records |
|---|---|---|---:|---:|
| Up to `0x21c000` | `0x36a` | `0x9dcc`, `0x4ac` | 20 | 8 × 3,317,760 |
| Above that through `0x870000` | `0x369` | `0x9dbc`, `0x4ab` | 15 | 8 × 13,271,040 |
| Above `0x870000` | `0x498` | `0xa33c`, `0x5f2` | 8 | 3 × 30,824,400 |

**Measured.** `0x22e7e8` refills to the target, at most ten submissions per call, with a 32-entry ring. `0x2356bc` asks for one unit per call. `0x235894` reads signed status at reply `+2`. Zero queues address, size and handle. Negative replies log an allocation error and decrement the outstanding count at `0x2359b4`. Positive replies also decrement it. `0x232008` does not test the refill return before checking the ring. At `0x2320ec` zero entries wait. With three successes and five negative replies the progressive path consumed one. With just one success the same comparison ran. The stock 4K control reached submission with eight successes against a target of fifteen. **Inferred.** Eight is a refill target. The data do not show a minimum of eight simultaneous units or guarantee sustained playback with three.

**Measured.** `0x23532c` indexes 16-byte records at `0x3de280`. The numerator, divisor and alignment must be nonzero, else it logs illegal YC format and returns zero. The used entries give `align32(width) × 6 / 4` for `0xa/0xe` and `align64(width) × 5 / 4` for `0xd`. C0792 passed at exactly 27,648,000 bytes and failed at 27,647,999. With 3840×2160 nominal and 3840×2560 returned, the control switched from `0x369` to `0x498`, logged aspect 6, and reached transfer. This rules out a mandatory equality check in the exercised host code.

## Display setup on both processors

**Measured.** Both clips with mapped property `0x3b` produce the same video request. These are separate messages from the decoder's frame request.

| Stage | Condition and result for both clips |
|---|---|
| av-cam timing `0x10b590..0x10b608`, `0x11051c..0x110568` | Nominal dimensions reach the video builder `0x110830`. At `0x11088c..0x1108ac`, 7680×4320 chooses clip size 2. Supplying raw 5760×3840 instead takes "Unexpected picture size" at `0x110d30` and returns false. The caller prepares `0xf100000a` at `0x10b60c`. |
| av-cam format `0x110978..0x110bbc` | Rate index 4, scan 0 and file type 5 are accepted. Invalid rate, scan or file enums fail. Chroma must be below 4. PI 0 and 2 both map to color 1. Video bytes `+8..+0xe` are `02 02 01 03 01 00 00`, meaning 8K 16:9, 30 Hz, progressive, AVC_L_MP4, YC422, unspecified conversion, internal codec. The format name lookup subtracts one at `0x1110bc`. |
| av-cam dispatch `0x110d74`, `0x110674/0x110678` | A separate audio builder checks channel and audio enums. Valid synthetic defaults and a successful send were supplied. Actual audio and transport results are unknown. |
| CP InfraBB `0xa699c..0xa69e0`, `0x9d2a4`, `0xa545c`, `0xa564e` | The receiver copies the seven bytes to 32-bit fields at `+0x1f0..+0x208`. Normal update mode with successful sync yields both video commands. The VEF switch at `0x9d314` preserves 2 and stores it at `0x9d434`. |
| CP VDF `0xa1170..0xa117c`, `0xa12a6`, `0xa12fe..0xa1338` | The switch accepts clip size 2. It explicitly sends **7680×4320**, source aspect 1 and format 3. The receiver at `0x51c8f6..0x51c900` checks aspect below 7 and format below 4. Both pass. |
| CP VEF `0x548da8..0x548db4`, `0x548e20..0x548e34` | In processing states `0x11/0xf`, the size enum must be below `0x23`. Size 2 passes and maps to class 4 through `0xa7d570`. A size of `0x10` maps to class 2. |
| CP playback resize, conditional on PbResize | `0x53eba6..0x53ebc6` maps class 4 through `0xabf198` to mode 2. `0x53ec58..0x53ec64` requests function `0x400108`. The selector at `0x982f16..0x982f54` requires mode mask `0x100`. Of 33 initialized descriptors only ID 32 qualifies. The control class 2 requests mode 1, mask `0x30`, with IDs 26 and 27. No actual acquisition was attempted. |
| av-cam completion | SET_PB_FORMAT completion checks `+8 == 0` at `0x10c4a8`, `0x10c5ac` or `0x10c888`. REQUEST_PLAY_START sends at `0x10d1fc` and checks the send at `0x10d200`. Completion needs `+8 == 0` at `0x10cb30`. All live replies are unknown. |

**Measured.** `0xf6744..0xf67b0` separately recognizes nominal 7680 or 8192 by 4320 and, if the flag at output `+0xe8a7c` is set, subtracts four from a 24-bit timing counter via `0x274e4c`. It does not reject dimensions. No actual panel scanout or scaling was reproduced.

## Reproduce offline

Run from this directory. The existing Python environment has Unicorn 2.1.4 and Capstone 5.0.7.

```sh
	../../../../.venv/bin/python -B replay_av.py
	../../../../.venv/bin/python -B replay_display.py
	../../../../.venv/bin/python -B inspect_av.py dd744-dd908 21f98c-21fa28 2349f0-234a44 234eb8-234ec8
```

- [replay_av.py](replay_av.py) checks the 8 MiB carve against plain.bin and all four capability rows against saved RAM. It runs OPEN, the PI reader, START sender and receiver, format selection, synthetic parse and picture results, DMM replies and the frame comparison. It verifies the failure event, exact byte boundaries, odd dimensions, empty and partial pools, the two SA cases and 4K controls.
- [replay_display.py](replay_display.py) verifies the CP image against plain.bin at `0x2b3a6000`, passes the av-cam video payload to the Thumb receiver, and runs the VEF and VDF checks. It initializes the firmware's resource descriptors and stops before the selected resource's activation call.
- [inspect_av.py](inspect_av.py) is the pre-existing disassembler. The scripts rebase absolute dispatch pointers only in emulator RAM. They replace logging, locks, timing, queue setup, selected object lookups, hardware APIs and message transport with controlled inputs. No live allocation, codec, CPU-to-CPU timing or display completion is implied.

**Inferred.** The first error event and its call site would distinguish the leading cases. YC capacity or alignment emits `0xe0000004`. Parse and VLD failures can emit `0xe0000005` with a result-info halfword at reply `+2`. Display failures instead have nonzero completion words. The existing post-failure snapshot establishes the capability bytes but contains no attributable trace of those replies.
