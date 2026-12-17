# A7M4 (IMX510 / v6.02) V-Blanking (VMAX Floor) Data Summary

- INCK: `72,000,000 Hz` (`1 clock = 13.8889 ns`)
- Method: Constant-FPS V-blanking compression (`HMAX = floor(stock_H * stock_V / VMAX)` so `HMAX * VMAX <= stock_H * stock_V`), verified via LV JPEG comparison, VD cadence (`0x11d05d0`), and SLVS-EC counters (`0x012ba690`, requiring `drx0=0, drx1=0`).

## 1. VMAX Floor by Mode (Measured, LV)

| Mode ID | Readout / Bit Depth | Stock `(H, V)` | `v_unit` | Min Clean `V` (`c2`) | First Fail `V` | `HMAX` @ Limit | Line Time (µs) | Failure Mode |
|---|---|---|---:|---:|---:|---:|---:|---|
| `0x0880` | FF 4K 30p (1×1 12-bit) | `(488, 2460)` | 1 | `2063` (`2063`) | `2062` | 581 | 16.139 | Reboot (`e4 == e6+e8`) |
| `0x08c0` | FF 4K 24p (1×1 12-bit) | `(489, 3068)` | 1 | `2063` (`2063`) | `2062` | 727 | 20.194 | Reboot (`e4 == e6+e8`) |
| `0x0b21` | S35 HD 60p (1×1 11-bit) | `(356, 3374)` | 2 | `2650` (`1325`) | `2648` | 453 | 6.292 | Bottom-row glitch (`max_row=15.7`) |
| `0x08c1` | S35 4K 24p (1×1 11-bit) | `(357, 4200)` | 2 | `2650` (`1325`) | `2648` | 565 | 7.847 | Bottom-row glitch (`max_row=15.9`) |
| `0x0b20` | FF HD 60p (3×3 12-bit) | `(488, 2460)` | 2 | `1396` (`698`) | `1394` | 859 | 11.931 | Bottom-row glitch (`max_row=15.7`) |
| `0x0bc0` | FF HD 24p (3×3 12-bit) | `(489, 3068)` | 2 | `1398` (`699`) | `1396` | 1073 | 14.903 | Bottom-row glitch (`max_row=12.3`) |
| `0x5002` | FF LV 60p (2×2 11-bit) | `(356, 3374)` | 2 | `2216` (`1108`) | `2214` | 542 | 7.528 | Bottom-row glitch (`max_row=14.6`) |
| `0x0ae0` (raw) | FF HD 120p (3×3 11-bit) | `(357, 1680)` | 2 | `1680` (`840`) | `1678` | 357 | 4.958 | Black screen (`+0x0cc` SHS clamp) |
| `0x0ae0` (`+0x0cc` locked) | FF HD 120p (3×3 11-bit) | `(357, 1680)` | 2 | `1500` (`750`) | `1440` | 399 | 5.542 | Reboot (`e6+e8 > e4`) |
| `0x0ae1` (raw) | S35 HD 120p (3×3 12-bit) | `(488, 1230)` | 2 | `1220` (`610`) | `1218` | 492 | 6.833 | Black screen (`+0x0cc` SHS clamp) |

## 2. Same-Mode Cross-FPS Comparison (Fixed-Lines Proof)

| Readout Group | High-FPS Mode | Low-FPS Mode | Min Clean `V` (High / Low) | Line Time (High / Low) | Conclusion |
|---|---|---|---:|---:|---|
| FF 1×1 12-bit | `0x0880` (30p) | `0x08c0` (24p) | `2063` / `2063` | `16.14` / `20.19 µs` (+25%) | Exact fixed line floor |
| S35 1×1 11-bit | `0x0b21` (60p) | `0x08c1` (24p) | `2650` / `2650` | `6.29` / `7.85 µs` (+25%) | Exact fixed line floor |
| FF 3×3 12-bit | `0x0b20` (60p) | `0x0bc0` (24p) | `1396` / `1398` | `11.93` / `14.90 µs` (+25%) | Fixed line floor (`Δc2 = 1`) |

- For 24p to 60p live view, the V-blanking floor is a fixed line count independent of frame rate and blanking duration in µs.

## 3. 120p Blackout Investigation (`0x0ae0`, `1/120s` Dark-Room AE)

Measured in `0x0ae0` (stock `H=357, V=1680, +0x0cc=2135467, +0x0e4=2135`). Exposure register `SHS` read from CP RAM `0x01033cd2` (low) / `0x01033cd6` (high).

| Case | `(H, V)` | `rec+0x0cc` | `rec+0x130` | `rec+0x0e4` | Live `SHS` | LV `mean / std` | Result |
|---|---|---:|---:|---:|---:|---|---|
| Stock ref | `(357, 1680)` | `2135467` | `2135467` | `2135` | `0x0002` | `29.2 / 25.47` | Clean |
| Default `V=1678` | `(357, 1678)` | `2132925` | `2132925` | `2133` | `0x0345` (`c2-2`) | `0.0 / 0.08` | Blackout |
| Force `+0x0e4` only | `(357, 1678)` | `2132925` | `2132925` | `2135` | `0x0345` (`c2-2`) | `0.0 / 0.08` | Blackout |
| Force `+0x130` only | `(357, 1678)` | `2132925` | `2135467` | `2133` | `0x0345` (`c2-2`) | `0.0 / 0.08` | Blackout |
| **Force `+0x0cc` only** | `(357, 1678)` | **`2135467`** | `2132925` | `2133` | **`0x0002`** | **`29.2 / 25.45`** | **Clean** |
| Push `V=1600` (`+0x0cc` locked) | `(374, 1600)` | `2135467` | `2135467` | `2131` | `0x0002` | `29.2 / 25.50` | Clean |
| Push `V=1500` (`+0x0cc` locked) | `(399, 1500)` | `2135467` | `2135467` | `2131` | `0x0002` | `29.2 / 25.50` | Clean |
| Push `V=1440` (`+0x0cc` locked) | `(416, 1440)` | `2135467` | `2135467` | `2132` | n/a | n/a | Reboot (`e6+e8 > e4`) |

- Root cause: `rec+0x0cc` stores nominal frame period in `256 MHz` ticks (`frame_s * 256e6`). In `FUN_002dd138`, when requested shutter time (`1/120s ≈ 8333 µs`) exceeds `rec+0x0cc`, CP clamps `SHS` to `c2 - 2` (2-line exposure), producing a pitch-black frame with `drx0=0, drx1=0`.

## 4. CP Firmware Timing Constraints (Reboot / Blackout Rules)

1. External XVS period requires `HMAX * VMAX <= stock_H * stock_V` (strict floor). Exceeding stock `H*V` by even `+0.07%` causes XVS overrun and immediate reboot (observed on `0x0880` at `(540, 2225)` and `0x08c0` at `(727, 2065)`).
2. Exposure period (`rec+0x0cc`) requires `rec+0x0cc >= T_shutter * 256,000,000`, otherwise `SHS` collapses to `c2 - 2` (black screen).
3. LC readout window (`rec+0x0e4 / +0x0e6 / +0x0e8`) requires readout end strictly before frame end (`e6 + e8 < e4`, units `1/256 ms = 3.90625 µs`):

| Mode | `(H, V)` | `e4` (Frame) | `e6` (Start) | `e8` (Active) | `e4 - (e6 + e8)` | Result |
|---|---|---:|---:|---:|---:|---|
| `0x0880` | `(581, 2063)` | 8528 | 376 | 8147 | `+5` | Clean |
| `0x0880` | `(582, 2062)` | 8538 | 377 | 8161 | `0` | Reboot |
| `0x08c0` | `(727, 2063)` | 10671 | 471 | 10195 | `+5` | Clean |
| `0x08c0` | `(727, 2062)` | 10666 | 471 | 10195 | `0` | Reboot |
| `0x0ae0` | `(399, 1500)` | 2131 | 222 | 1866 | `+43` | Clean |
| `0x0ae0` | `(416, 1440)` | 2132 | 231 | 1946 | `-45` | Reboot |

## 5. 200p 720p Timing Budget (`5000 µs` Frame)

| Candidate Base | Bit Depth / Binning | Clean `HMAX` Floor | Line Time (µs) | Max `VMAX` @ 200p | 720p + V-Blank Need | Feasibility |
|---|---|---:|---:|---:|---:|---|
| `0x0ae0` / `r01=25` | 11-bit 3×3 | `352` | `4.889` | `1022` (`c2=511`) | `~780 to 800` | Feasible (`>200L / ~1 ms` margin) |
| `0x0ae1` | 12-bit 3×3 | `484` | `6.722` | `743` (`c2=371`) | `~780 to 800` | Insufficient (max ~190p) |

- Required CP updates for 200p 720p: cap AE/shutter to `<= 1/200s` (below new `rec+0x0cc ≈ 1,280,000`), and update the LC/s7 table so cropped 720p satisfies `e6 + e8 < e4`.

## 6. Key CP RAM / Firmware Addresses (A7 IV v6.02)

| Address | Role |
|---|---|
| `0x01fd1224 + idx*0x15c` | Precomputed drive record (`+0x24` HMAX, `+0x28` VMAX, `+0xc2` `c2 = VMAX/v_unit`) |
| `rec + 0x0cc` (copy `+0x130`) | Frame period in `256 MHz` ticks (`cp_fill_drive_record_base_params_ac` at `0x0012ff68`); read by exposure calc |
| `rec + 0x0e4 / +0x0e6 / +0x0e8` | LC frame / start / active duration in `1/256 ms` (`cp_fill_drive_record_base_lc_params` at `0x00130198`) |
| `0x002dd138` | CP exposure / `SHS` calculator (compares shutter ticks at `256 MHz` against `rec+0x0cc`) |
| `0x01033cd2` / `0x01033cd6` | Live sensor `SHS` exposure register shadow (`cp_ctrl_set_exposure` at `0x003479d0`) |
| `0x011d05d0` | Live VD tick counter (`cpmem t 1500` measures Hz) |
| `0x012ba690` | SLVS-EC error counters (`u16 chk, u32 rx0, u32 rx1`) |
