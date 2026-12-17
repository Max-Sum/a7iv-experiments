# Modification notice (GPL-3.0-only, section 5(a))

Based on Arcane Lantern's `fx2-open-gate-test` (`https://github.com/ArcaneLantern/fx2-open-gate-test`), GPL-3.0-only with the additional terms in [NOTICE](NOTICE).

Modified in 2026-12: the three design JSON files under `windows/tools/modding/designs/` (`og57n880_fx2_v1.json`, `ogh2560880_fx2_v1.json`, `ogsq880_fx2_v1.json`) were converted into zero-firmware sparse-diff specs (`*.spec.json`) so this repository distributes no Sony firmware byte blocks. Run `tools/materialize.py` from the repository root with your local Sony 6.02 `firmware/CPAPP-B.BIN` to materialize those JSON files locally. All other files, `LICENSE`, and `NOTICE` are unchanged.
