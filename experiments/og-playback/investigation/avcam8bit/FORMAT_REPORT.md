# Sony A7 IV 6.02 · 5760×3840 AVC playback

**Finding.** For C0785, 0x9 is the strongest compressed 8-bit candidate. It passes the emulated host path with 3,176,400 bytes spare. Its 8-bit interpretation is inferred. Neither Imola acceptance nor correct display is established. The reported clean C0792 playback establishes a different case, 10-bit 4:2:2 with 0xd.

## Measured · complete stride table

All addresses are hex file offsets. av-cam VA = offset + 0xffffffc001000000, plain.bin offset = offset + 0x1c64b400. CP Thumb image base = 0x108000. Each row is four little-endian uint32 words, shown below in hex. For example `09 05 04 40` expands to four `u32` values `(0x09, 0x05, 0x04, 0x40)`. The next word at 3de380 is 0x100. Unicorn ran 23532c for every ID. It aligns width up to A, then up to D, then multiplies by N and divides by D (235374..235390). Zero coefficients take the error path at 235398. Fit covers only stride × 3840 against 30,824,400 bytes. Unknown formats may require additional planes.

|Offset|ID N D A|Stride|Bytes|Fits|Interpretation (* inferred)|
|---|---|---:|---:|---|---|
|3de280|00 01 01 01|5760|22,118,400|yes|unknown|
|3de290|01 01 01 01|5760|22,118,400|yes|unknown|
|3de2a0|02 05 04 01|7200|27,648,000|yes|10 bits/pixel of row storage, layout unknown|
|3de2b0|03 01 01 01|5760|22,118,400|yes|unknown|
|3de2c0|04 02 01 08|11520|44,236,800|no|uncompressed 422/8|
|3de2d0|05 05 02 20|14400|55,296,000|no|uncompressed 422/10|
|3de2e0|06 01 01 10|5760|22,118,400|yes|unknown|
|3de2f0|07 00 00 01|0|n/a|invalid|unsupported by helper|
|3de300|08 01 01 20|5760|22,118,400|yes|422/8 COMP_4BIT*|
|3de310|09 05 04 40|7200|27,648,000|yes|422/8 COMP_5BIT*|
|3de320|0a 06 04 20|8640|33,177,600|no|8-bit movie, 422 COMP_6BIT*|
|3de330|0b 00 00 01|0|n/a|invalid|unsupported by helper|
|3de340|0c 00 00 01|0|n/a|invalid|unsupported by helper|
|3de350|0d 05 04 40|7200|27,648,000|yes|422/10 compression 5|
|3de360|0e 06 04 20|8640|33,177,600|no|422/10 compression 6|
|3de370|0f 08 04 20|11520|44,236,800|no|422/10 COMP_8BIT*|

## Measured · format evidence and control flow

- Encoder 217584..2176dc reads depth, compression, and chroma at +f4, +f8, and +fc. For chroma 1, compression 0 selects 4 or 5 by depth (2176ac, 2175ec). Compression 5 or 6 requires depth 1 and selects d or e at 2175b8 (`a9 01 80 52`) and 21761c (`e9 0b 1f 32`). Other combinations reach the diagnostic at 42374c. The separate 689-row table at 38393c (stride 90 hex, mapping +14/+18 to +82/+83) maps 391 420/8, 115 420/10, and 183 422/10 sources to Imola depth and chroma 00 01, 01 01, and 01 02. Those fields describe samples, not OutputFormat.
- CP has no byte-identical 256-byte table or paired 9/a records. CP pointer table a8cd70..a8cd80 points to cdd65f, cdd669, cdd676, cdd683, and cdd690 naming YC_UNCOMP and YC_COMP_{4,5,6,8}BIT. Separate YC_BIT_10/12/8 strings follow. These names support the rate interpretation but supply no Imola ID mapping.
- 20f878 zeroes the parameter blocks and calls 20fb64 at 20f8c0. HEIF selects 5. Movie depth +48 zero selects a at 20fc08 (`48 01 80 52`). Depth 1 selects d at 20fc00 (`a8 01 80 52`) for nominal 7680 or 8192 × 4320, otherwise e at 20fc48. Other depths log an error. No chroma test here. 20fc4c (`c8 a6 00 39`) writes +29. DecStart call 20fb04 into 266148 precedes cache copy 20fb20 to handler +268f0.
- 234984 reads cached +29. 234a20..234a2c uses returned width +34 for stride. 234eb8..234ec4 compares actual allocation against stride × returned height (`5f 01 08 6b 82 0f 00 54` at 234ec0). 232804..232808 passes the transfer block in x2 to 22149c, stride at +28. 233144..233154 also indexes alignment by +29. Still decoder 24eab4..24eadc shares the table.
- Replayed display path 110978..110bbc gives SET_PB_FORMAT `02 02 01 03 01 00 00` for both clips, including YC422. CP a699c..a69e0 expands the fields. VDF a12fe..a1338 emits 7680×4320, aspect 1, format 3, accepted at 51c8f6..51c900. VEF 548e20..548e34 maps size 2 through a7d570 to class 4. Conditional PbResize 53eba6..53ebc6 via abf198 selects mode 2, function 400108, mask 100 at 982f16..982f54, descriptor 32 only. This command does not convey the Imola format byte.

## Measured · Unicorn controls

Ran both original replay scripts with Python -B. In fresh replay_av machines, used open_channel(m,0), Clip("C0785",1,8), start, sequence, picture and transfer with three successful DMM replies of eight. Before START, replaced only the emulated instruction at 20fc08 with `28 01 80 52` for 9 or `a8 01 80 52` for d. Both cached the intended byte, reached 22149c at stock capacity and at 27,648,000, and failed at 27,647,999. Stock a failed by 2,353,200 bytes. Separate cache-only controls 2 and 8 also reached submission. Supplying synthetic 2880×1920 at VLD +34/+36 with stock a gave stride 4320 and reached submission. Codec replies were simulated. No device or firmware file was changed.

## Inferred and unknown

The parallel 9/a and d/e ratios, depth branch, and CP names favor 9 over d for 8-bit input. The encoder rejects compression 5 with depth 0 in this builder, so it supplies no positive validation for 9. No dedicated compressed 420 output was identified. A 420 bitstream and a YC422 display description can coexist. Equal stride does not establish interchangeable packing. The DecStart diagnostics at 420630..4207e8 name input crop, input dimensions, DecodeMode, and OutputMode. No verified half-resolution request or matching downstream compression switch was found. Injecting smaller returned dimensions tests bookkeeping only. Actual codec output, downstream unpacking, and display correctness for 9 remain unknown.
