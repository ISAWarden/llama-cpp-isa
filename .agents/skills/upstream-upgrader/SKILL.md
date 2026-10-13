---
name: upstream-upgrader
description: Upgrade llama-cpp-isa's official llama.cpp pin, port selectable patches, identify upstream replacements, and validate patch combinations and affected builds. Use for requested upstream revision updates.
---

# Upstream Upgrader

Deliver an official upstream gitlink and matching catalog base, independently selectable patches, current usage documentation, and validation evidence. Read root `AGENTS.md`, `README.md`, and `patches/series.json`; root instructions govern disposable upstream checkouts too. Use the sibling [patch-maker](../patch-maker/SKILL.md) for dependency-baseline development and binary-capable exports.

## Establish and audit

Record parent changes, the original enabled selection, and the full old/new commit IDs. Check for builds and inference using the managed checkout. Preserve user edits and running processes; use disposable checkouts when the managed tree cannot safely switch. Fetch the requested official commit narrowly (avoid fetching every upstream branch and tag), verify its identity, and inspect the commit range and diffs touching patch surfaces.

Audit functionality before resolving textual conflicts. Search for the actual feature implementation, public options, type IDs, model metadata, and backend coverage; a matching name or clean application does not establish equivalence. A patch may be only partly obsolete. Remove upstream-owned portions while retaining unique kernels, formats, or tests.

**A competing upstream implementation may be incompatible with our previous implementation, even when it implements the same feature. This is acceptable when retiring the local feature in favor of upstream.** Do not preserve a second implementation or add compatibility aliases just to keep the old interface. Verify the upstream replacement's scope and report changed flags, defaults, memory-budget semantics, model contracts, or backend restrictions explicitly in the final answer. Do not remove unique functionality on name similarity alone.

## Port and integrate

Disable patches through the manager before changing the managed upstream revision. Preserve `.patch-state/` so the exact previous patch contents can be reversed. Develop each feature at the new base with only its transitive dependencies applied, in catalog order. Export against that dependency baseline; do not commit features inside upstream or export against the entire combined selection.

A three-way apply can recover moved context when old blobs are available. It changes the temporary index and may report success on individual files while failing the overall application. Inspect actual status and conflicts before continuing; unstage the disposable index before using the exporter. Resolve behavior and upstream API changes, not just markers. Check all retained code for removed names and changed signatures, even after a clean three-way merge.

Pay particular attention to refactors that move registrations or split kernels into per-type libraries. Adapt shader instantiations, library discovery, build source lists and operation dispatch together. Keep official quantization IDs unchanged and coordinate private capacity through shared dependencies. Preserve unrelated upstream fixes rather than replacing whole files with old patched versions.

Remove retired catalog entries and patch files, update usage and dependencies, and revise stale maintenance references. Regenerate the parent release-build workflow and run its drift check. Inspect upstream release and UI workflows plus packaging inputs: packaging may move to another workflow even when build-job generation succeeds. Run `.github/scripts/test-release.py` after adapting packaging.

## Verify and finish

In a selector sandbox, test each retained feature with its dependency closure, the combined selection, and a none round trip. None must restore pristine upstream, including removal of patch-created files. Repeat affected combinations after relevant final fixes. Restore the original retained selection in the managed checkout when it is safe; report any retired features.

Build CPU and affected available GPU backends using separate build directories. Run relevant quantization, argument, persistence, model-fixture and backend operation tests. Check each executable's help before choosing filters. A CPU build does not validate GPU kernels; a shader build does not validate runtime. Use canonical cache names for inference smoke tests. Validate speculation learning/rejection paths where affected. MoE cache validation requires host-resident experts and real cache activity; dense inference proves neither hits nor speedup.

Do not switch selections while builds or inference are active. After fixes, export, apply through the manager, and verify the final exported sources. Check whitespace, catalog/gitlink agreement, packaging, and final selection. Report exact coverage, replacement incompatibilities and remaining hardware/model limits without claiming unmeasured quality or performance. Updating upstream does not authorize commits, pushes, remote dispatch or publication; use the sibling compile-verifier only when remote verification is requested.
