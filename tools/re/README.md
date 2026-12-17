# Offline reverse-engineering scripts

Static analysis and PyGhidra batch-labeling scripts for Sony A7 IV (`ILCE-7M4`, firmware `6.02`) binaries extracted into `firmware/` by `tools/firmware/extract.py`.

All generated outputs write to `analysis/`, which is gitignored so proprietary firmware symbol tables stay local.

## Pipeline stages

1. RTTI recovery and C++ index (offline, no Ghidra required).
   - `recover_appfw_rtti.py` recovers AArch64 Itanium RTTI typeinfo, vtables, and slots from `firmware/appFw.so` (requires `PYTHONPATH=<prism-research checkout>`).
   - `make_ghidra_rtti_manifest.py` builds a TSV manifest for `tools/ghidra/ApplyAppfwRttiLabels.java` or `apply_ghidra_rtti_pyghidra.py`.
   - `build_appfw_cpp_index.py` builds the combined class, vtable, constructor, and destructor index.
   - `resolve_external_vtables.py` resolves inherited vtable slots against `libObj.so`.
   - `analyze_appfw_stl_and_singletons.py` classifies C++11 singletons and STL helpers.
2. Offline xrefs and metadata extraction (offline).
   - `build_offline_xrefs.py` builds SQLite xref indices for `appFw.so`, `libmpr.so`, and `CPAPP-B.BIN`.
   - `extract_appfw_properties.py`, `scan_appfw_prop_sites.py`, `extract_appfw_ro_tables.py`, and `extract_appfw_pretty_and_files.py` extract Sony property tables, enum catalogs, BKID globals, `__PRETTY_FUNCTION__` strings, and source file lists.
3. PyGhidra batch applicators (optional, requires `GHIDRA_INSTALL_DIR` and `pyghidra`).
   - `apply_ghidra_rtti_pyghidra.py`, `apply_appfw_cpp_enrichment.py`, `enrich_appfw_sizeof_and_logs.py`, `apply_appfw_vtable_and_stl.py`, `apply_appfw_props_and_priv.py`, `apply_appfw_pretty_and_files.py`, `apply_appfw_uibind_and_prm.py`, `apply_appfw_bkid_and_cfw_prm.py`, `apply_appfw_prm_ref_naming.py`, `apply_appfw_vars_and_sigs.py`, and `enrich_mpr_and_cpapp.py`.

## Example

```sh
PYTHONPATH=<prism-research checkout> .venv/bin/python \
	tools/re/recover_appfw_rtti.py firmware/appFw.so \
	--out analysis/appfw-rtti-full

.venv/bin/python tools/re/make_ghidra_rtti_manifest.py \
	analysis/appfw-rtti-full/appfw-rtti.json \
	analysis/appfw-rtti-full/ghidra-rtti.tsv

.venv/bin/python tools/re/build_offline_xrefs.py --only appfw mpr cpapp
```

For PyGhidra applicators, export `GHIDRA_INSTALL_DIR` and pass your local Ghidra project directory explicitly via `--stock-dir`, `--project-dir`, or `--cfw-root`.
