# A7M4 (IMX510 / v6.02) HMAX & Sensor Mode Data Summary

- INCK: `72,000,000 Hz` (`1 clock = 13.8889 ns`)

## 1. HMAX Floor by Mode (Measured)

| Mode ID | Readout / Bit Depth | Stock HMAX | Min Clean HMAX | First Fail HMAX | Min Line Time (µs) |
|---|---|---:|---:|---:|---:|
| `0x0880` | 7008px 1×1 12-bit (FF 4K 30p) | 488 | 483 | 482 | 6.7083 |
| `0x08c0` | 7008px 1×1 12-bit (FF 4K 24p) | 489 | 483 | 482 | 6.7083 |
| `0x0b20` | 2334px 3×3 12-bit (FF HD 60p) | 488 | 483 | 482 | 6.7083 |
| `0x0bc0` | 2334px 3×3 12-bit (FF HD 24p) | 489 | 483 | 482 | 6.7083 |
| `0x0ae1` | 1556px 3×3 12-bit (S35 HD 120p) | 488 | 484 | 483 | 6.7222 |
| `0x5002` (mod) | 3504px 2×2 12-bit | 356 | 486 | 485 | 6.7500 |
| `0x0821` | 4672px 1×1 11-bit (S35 4K 60p) | 356 | 351 | 350 | 4.8750 |
| `0x0b21` | 4672px 1×1 11-bit (S35 HD 60p) | 356 | 351 | 350 | 4.8750 |
| `0x0ae0` | 2334px 3×3 11-bit (FF HD 120p) | 357 | 352 | 351 | 4.8889 |
| `0x5002` | 3504px 2×2 11-bit | 356 | 351 | 350 | 4.8750 |
| `0x5020` | 2334px 3×3 11-bit (Still LV) | 356 | 351 | 350 | 4.8750 |
| `0x08c1` | 4672px 1×1 11-bit (S35 4K 24p) | 357 | 356 | 355 | 4.9444 |
| `0x0bc1` | 4672px 1×1 11-bit (S35 HD 24p) | 357 | 356 | 355 | 4.9444 |
| `0x0880` (`r01=3/17`) | 7008px 1×1 11-bit | 488 | 440 | 436 (6960px) | 6.1111 |
| `0x0880` (`r01=20`) | S35 16:9 1×1 12-bit | 488 | 483 | 482 | 6.7083 |
| `0x0880` (`r01=4`, `r40=3`) | 7008px 1×1 10-bit | 488 | 401 | 400 (right edge dots) | 5.5694 |
| `0x0821` (`r01=22`, `r40=3`) | S35 16:9 1×1 10-bit | 356 | 350 | 348 (black) | 4.8611 |

## 2. 11-bit width vs HMAX transmission wall (`0x0880` + 11-bit timing, `drx0=0, drx1=0`)

| HMAX | Line Time (µs) | Clean Width (px) | % of 7008px |
|---:|---:|---:|---:|
| 440 | 6.1111 | 7008 | 100.0% |
| 436 | 6.0556 | 6960 | 99.3% |
| 410 | 5.6944 | 6577 | 93.8% |
| 400 | 5.5556 | 6344 | 90.5% |
| 390 | 5.4167 | 6166 | 88.0% |
| 380 | 5.2778 | 6009 | 85.7% |
| 370 | 5.1389 | 5810 | 82.9% |
| 360 | 5.0000 | 5619 | 80.2% |
| 352 | 4.8889 | 5482 | 78.2% |

## 3. 10-bit ADC Digital Timing Compression (`0x0821`, `r01=22`, `rec+0x40=3`, `0xf3490054=0x50`)

Linear scaling of digital timing regs in `0xfb33ec`: `v = v11A - k * (v12 - v11A)` (bias regs untouched).

| `k` | HMAX | Status | `drx0/drx1` | `mae` / `chroma` |
|---:|---:|---|---:|---|
| 0.000 (stock 11A) | 356..350 | Clean | 0 / 0 | `1.35 / 0.33` (@350) |
| 0.000 (stock 11A) | 348 | Black (`std=0`) | 0 / 0 | `42.92 / 17.72` |
| 0.125 | 356 | Clean | 0 / 0 | `1.36 / 0.30` |
| 0.125 | 349, 346 | Sharp image, lifted black level (magenta) | 0 / 0 | `82.8 / 91.7` |
| 0.250 | 356 | Vertical color split (left 1/6 normal, right 5/6 green) | 0 / 0 | `7.97 / 16.33` |

## 4. `reg 0x0001` (`r01 = 1..31`) Scan in `0x0880` (`7008×3966` window)

| `r01` | Active Area vs `7008×3966` | Bit Depth | Readout / Aspect | Stock / Discovered |
|---:|---|---:|---|---|
| 1 | n/a | 14-bit | FF 3:2 1×1 | Stock (`0xa000`) |
| 2 | 100% × 100% | 12-bit | FF 3:2 1×1 | Stock (`0xa100`) |
| 3 | 100% × 100% | 11-bit | FF 3:2 1×1 | Stock |
| 4 | 100% × 100% (with `r40=3`) | 10-bit | FF 1×1 | Discovered |
| 5 | n/a | 14-bit | S35 3:2 1×1 | Stock (`0xa030`) |
| 6 | 68.8% × 83.0% | 12-bit | S35 3:2 1×1 | Stock (`0xa130`) |
| 7 | 68.8% × 83.0% | 11-bit | S35 3:2 1×1 | Discovered |
| 8 | 50.0% × 60.2% | 11-bit | FF 3:2 2×2 | Stock (`0x5002`) |
| 9 | 31.2% × 37.8% | 11-bit | FF 3:2 3×3 | Stock (`0x5020`) |
| 10, 11 | 31.2% × ~16% | 11-bit | FF 3×6 | `10` Discovered, `11` Stock (`0x5000`) |
| 12, 13, 14, 30 | 31.2% × 8.2% | 11-bit | FF 3×9 / 3×12 | `13` Stock (`0x5400`), others Discovered |
| 15 | n/a | 12-bit | FF 1×6 | Stock (`0xe000`) |
| 16 | 100% × 100% | 12-bit | FF 16:9 1×1 | Stock (`0x0880`) |
| 17 | 100% × 100% | 11-bit | FF 16:9 1×1 | Discovered |
| 18, 19 | 31.3% × 31.2% | 12 / 11-bit | FF 16:9 3×3 | Stock (`0x0b20` / `0x0ae0`) |
| 20 | 74.4% × 71.2% | 12-bit | S35 16:9 1×1 | Discovered |
| 21 | ~72% × 67% | 11-bit | S35 16:9 1×1 | Stock (`0x0821`) |
| 22 | ~67% × 69% (with `r40=3`) | 10-bit | S35 16:9 1×1 | Discovered |
| 23 | ~54% × 56% (with `r40=3`) | 10-bit | ~1.8× crop 1×1 | Discovered |
| 24, 25 | 21.9% × 22.0% | 12 / 11-bit | S35 16:9 3×3 | `24` Stock (`0x0ae1`), `25` Discovered |
| 26..29, 31 | n/a | n/a | Undefined or reserved | n/a |

## 5. Key CP RAM / Hardware Addresses (A7 IV v6.02)

| Address | Role |
|---|---|
| `0x00fb33ec` | Sensor register matrix (130 rows × 24B, 18 cols; row 0 = `r01`) |
| `0x01fd1224 + idx*0x15c` | Precomputed driver record (`+0x24` HMAX, `+0x28` VMAX, `+0x40` SLVS-EC unpack fmt) |
| `0x00c98948 + idx*12 + 4` | Source table for `rec+0x40` (`1=14-bit`, `2=12/11-bit`, `3=10-bit`) |
| `0xf3490054` | SLVS-EC RX format register (`0x60=12/11-bit`, `0x50=10-bit`) |
| `0x012ba690` | SLVS-EC error counters (`u16 chk, u32 rx0, u32 rx1`) |
| `0x00c12a40 + 0x13c` | ZAF line threshold (`(HMAX * 11) // 2` for `0x0880`) |
