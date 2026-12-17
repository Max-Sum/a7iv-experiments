# AGENTS.md

RAM-patch experiments and offline RE scripts for the Sony A7 IV (`ILCE-7M4`).

## Ground rules

- Camera writes over USB or SSH require per-session user go-ahead. Offline work (emulators, generators, builds, reading `firmware/`) needs none.
- Before a camera step, state required camera settings (NTSC or PAL, movie format, frame rate, bitrate) and batch physical camera steps into one message.
- USB read-back proves RAM contents only. Recording and playback claims require a real clip checked with `tools/clip`. Label findings as measured, emulated, static, or inferred.
- Record general A7 IV firmware and hardware facts in the companion `a7iv-research` repository. Keep `FINDINGS.md` limited to facts established by experiments in this repo.
- Never commit `.so` binaries, Sony firmware byte blocks, local paths, private IPs, or wall-clock timestamps. Commit zero-firmware `.spec.json` specs and rebuild locally with `tools/materialize.py`.

## Verification checks

- `.venv/bin/python tools/check_firmware_overlap.py --require-firmware`
- `.venv/bin/python tools/selftest.py --rebuild`
