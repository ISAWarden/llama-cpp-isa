# llama-cpp-isa

The official [llama.cpp](https://github.com/ggml-org/llama.cpp) repository as a Git submodule plus selectable local feature patches. Feature code lives in `patches/*.patch`; applying it changes the checkout's working files, never its commits.

```sh
git clone --recurse-submodules <this-repository-url>
cd llama-cpp-isa
./configure.py
```

For an existing clone with an uninitialized submodule, run `git submodule update --init --recursive`.

Requires Python 3 (with curses) and Git on Linux/macOS. The interactive selector supports:

- **↑/↓** to navigate and **Space** to toggle the highlighted patch.
- Type to search names and descriptions; **Backspace** deletes a character and **Ctrl+U** clears the search.
- **Ctrl+A** selects all patches; **Ctrl+N** selects none, including patches hidden by search.
- **Enter** applies the selection; **Esc** cancels without applying it.

The menu automatically selects dependencies and disables dependent features when needed. With `--enable`, supply the complete selection explicitly.

For scripts:

```sh
./configure.py --list
./configure.py --all
./configure.py --enable quant_type_slots turboquant turboquant_vulkan  # exact selection
./configure.py --none                               # back to upstream
```

`--all` enables the complete maintained patch set, including experimental features.

## Build normally

After selecting patches, use upstream's normal build process:

```sh
cmake -S llama.cpp -B llama.cpp/build -DCMAKE_BUILD_TYPE=Release
cmake --build llama.cpp/build -j
```

For Vulkan, add `-DGGML_VULKAN=ON` when configuring CMake. The selector does not select a build backend or change your CMake settings. Rebuild after changing patches; do not switch patches while a build or inference process is running.

## Available patches

| Patch | What it adds | Usage |
| --- | --- | --- |
| `prism` | Prism PTQ1_0/PQ2_0 weights and folded Hadamard models; CPU, CUDA/HIP, Metal, Vulkan and SYCL | `./configure.py --enable quant_type_slots prism`; [usage and validation](docs/prism.md) |
| `quant_type_slots` | Shared private type-table capacity required by Prism and TurboQuant | Selected automatically by the interactive selector; include explicitly with CLI `--enable` |
| `turboquant` | Experimental CPU implementations of 2/3/4-bit KV cache and TQ3_1S/TQ4_1S weight quantization | `-fa on -ctk turbo4_0 -ctv turbo4_0` |
| `turboquant_vulkan` | Vulkan turbo4 KV storage, scalar/CM1 attention, and scaled WHT rotation; requires `turboquant` | Build with Vulkan, use `-ctk turbo4_0 -ctv turbo4_0` |
| `turboquant_metal` | Metal turbo2/3/4 KV writes, turbo4 attention and native WHT; requires `turboquant` | Build with Metal, use `-fa on -ctk turbo4_0 -ctv turbo4_0` |
| `emerald_mtp` | Persistent source-fragment speculation from imported text and verified conversations | `--spec-type emerald-mtp --spec-emerald-mtp-file ./emeraldmtp.bin` |
| `hauhaucs_fastmtp` | HauhauCS FastMTP: Qwen3.5 MTP draft-vocabulary trimming and full-vocabulary logits mapping | `./configure.py --enable hauhaucs_fastmtp`; requires an MTP-only model with `d2t` and trimmed `output.weight` |

Prism and TurboQuant both require `quant_type_slots`. The experimental `turbo3_0` cache uses tensor type ID 48. Upstream uses ID 43 for `f8_e4m3`. Regenerate saved `turbo3_0` KV state created with a build that used ID 43.

TurboQuant provides experimental CPU reference implementations and optional Vulkan and Metal acceleration. Vulkan accelerates turbo4/turbo4 with modern scalar attention and cooperative-matrix (CM1) prefill where device and shape checks permit. A single effective attention row retains the scalar path; grouped-query decode may use CM1. WHT supports 32/64/128-element groups and optional scales; subgroup shuffles accelerate supported devices, with a shared-memory fallback. With `turboquant_metal`, Metal stores turbo2/3/4 caches using 128-element rotation groups and accelerates turbo4/turbo4 attention with equal padded K/V head sizes of 128, 256, or 512. The Metal patch includes native standalone F32 WHT for 32/64/128-element groups and optional scales. It has been run successfully on a Mac Studio. Turbo2/3 attention, mixed cache formats, and other head shapes use CPU fallback. TQ weights use CPU implementations. When a device cannot write the requested TurboQuant cache types, that layer's K/V cache is allocated on CPU. Check startup logs for actual placement; CPU fallback can reduce performance.

CPU TurboQuant dot products use bounded block scratch instead of allocating per key row. SYCL and RPC conservatively reject unsupported TurboQuant operations. HIP/CUDA/MUSA do not yet have a native TurboQuant cache pipeline; AMD ROCm can therefore still place these caches on CPU. See [validation and benchmark limits](docs/turboquant-validation.md) for measured operator results and backend-specific status. `llama-bench` accepts canonical TurboQuant cache names.

The release workflow compiles and links the affected shaders on its Apple Silicon runner as well as building the host code. For operation comparisons on a Mac, build `test-backend-ops` and run `test-backend-ops -b MTL0 -o SET_ROWS -p 'type_dst=turbo'` and `test-backend-ops -b MTL0 -o FLASH_ATTN_EXT -p 'type_K=turbo4_0'`.

Upstream provides an experimental GPU cache for CPU-resident MoE experts. Use `--cpu-moe --moe-cache-mib 1024`. The total MiB budget follows layer placement across GPUs and defaults to 0 (disabled). The cache requires a GPU and a MoE model and does not support tensor parallelism. Once the cache fills, `--moe-cache-cpu-share F` can compute a fraction of eligible misses on the CPU. It defaults to 0. Performance and model quality require workload-specific evaluation. See [the upstream implementation](https://github.com/ggml-org/llama.cpp/pull/29887), [multi-GPU support](https://github.com/ggml-org/llama.cpp/pull/30112), and [CPU miss handling](https://github.com/ggml-org/llama.cpp/pull/30966).

## Experimental MoE SSD paging patches

`moe_expert_prefetch` submits selected host expert ranges to the existing OS prefetch helper before GPU uploads. With the GPU expert cache, it prefetches small-batch cache misses across the layer's projections and leaves hits alone. The uncached transfer path prefetches the selected slices of each projection. Large batches using cache-backed fallback transfers retain upstream behavior. Routing and weight bytes are unchanged. This is OS-assisted read-ahead, not a dedicated direct-I/O engine or predictive next-layer loader.

`moe_mmap_random` applies POSIX random-access advice to mmap-backed routed expert weight tensors. It reduces speculative adjacent-file read-ahead; explicit selected-expert prefetch can still submit reads. It has no effect on Windows or weights loaded without mmap. Neither patch guarantees faster inference; extra requests or reduced read-ahead can also hurt.

Test the two independently, then together. From the project root, select only the experiment being measured (the complete selection is explicit):

```sh
./configure.py --enable moe_expert_prefetch
# Alternative: --enable moe_mmap_random
# Combined: --enable moe_expert_prefetch moe_mmap_random
cmake -S llama.cpp -B llama.cpp/build -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON
cmake --build llama.cpp/build -j4 --target llama-server
```

Run with `--cpu-moe --moe-cache-mib 0 --load-mode mmap --no-repack -ngl all`, and compare the same prompt and generation length against `./configure.py --none` at the same upstream pin. Stop inference before switching patches or rebuilding its libraries. Measure prompt and generation rates separately, SSD bytes read, memory use, and (when enabled) expert-cache hits. Evaluate MTP separately so acceptance and draft memory use do not confound the paging comparison. `--all` includes both experiments. See [local validation and measured limits](docs/moe-ssd-validation.md).

## Strata patch

The experimental `strata` patch uses llama.cpp's decayed expert-use history to predict misses in the next layer. A background worker issues buffered positional reads (`pread`) against the GGUF shards to bring the predicted weights into the OS page cache. It uses at most 16 MiB of expert weight ranges per submission and drops new submissions while busy. Platforms or shards without a usable positional-read handle use the existing advisory prefetch path. Actual routing, cache replacement, and demand fetches follow the existing inference path. The design was inspired by the expert prefetch work of Niko1221 and the Strata contributors. [Strata engine details](https://github.com/Niko1221/Strata/blob/main/docs/DETAILS.md)

```sh
./configure.py --enable moe_expert_prefetch strata
# Rebuild llama-server, then choose an expert cache that fits your GPU.
llama.cpp/build/bin/llama-server --strata -m model.gguf \
  -ngl all --cpu-moe --moe-cache-mib 1024 --fit off --load-mode mmap --no-repack -c 4096
```

Pass `--strata` to enable lookahead at runtime. It requires the GPU MoE cache and file-mapped expert weights. It runs for cache-backed microbatches of at most eight tokens after the next layer has routing history. The optional `moe_mmap_random` patch can be selected alongside it. At verbosity `-lv 4`, the worker reports bytes returned by `pread`, advisory fallback ranges, and busy submissions skipped when the context shuts down. Bytes returned include page-cache hits. A wrong prediction can increase disk reads.

Use `--moe-cache-mib auto` in place of a numeric budget to tune the GPU expert cache before the server becomes ready. Auto uses the configured context size and tests 1024, 2048, 4096, and 8192 MiB where reported GPU memory permits. It warms each candidate with a short fixed token sequence, then times a repeat and keeps the smaller size when a larger one is less than about 5% faster. It logs the probes and selected budget. Startup takes longer, and the result reflects a short, warmed decode workload. For the SSD-backed configuration above, keep the explicit offload and mmap flags.

## Strata expert profile

Select `strata_expert_profile` to learn which experts are used across server runs and preload the GPU cache from those counts. The patch depends on `strata` and takes inspiration from Strata's expert residency profiles. [Strata engine details](https://github.com/Niko1221/Strata/blob/main/docs/DETAILS.md)

```sh
./configure.py --enable moe_expert_prefetch strata strata_expert_profile
# Rebuild llama-server, then add this option to your working Strata command.
# --strata-expert-profile ./strata-experts.bin
```

Use the same profile file on successive launches. The server learns per-layer counts from cache-backed routing during requests, saves periodically and on clean shutdown, and loads the highest-ranked experts that fit before serving requests on the next launch. Use `-ub 8` if you want short prompt chunks to contribute to the profile. A missing file starts with empty counts. The binary snapshot uses an exclusive writer lock and atomic replacement. It stores counts, with shard paths, sizes, and modification times used to identify the checkpoint. Each model needs its own profile file. An invalid, mismatched, or locked profile is skipped with a warning. Preloading moves some expert I/O to startup, and gains depend on how often later requests reuse those experts. Startup auto-tuning probes use their own contexts without the profile.

## EmeraldMTP source-fragment speculation

`emerald_mtp` is an independent experimental patch. It proposes continuations from exact token fragments in imported text and learned conversations. The target model verifies proposals through upstream speculative sampling, including grammar constraints. It does not add files to the model context or train model weights.

```sh
./configure.py --enable emerald_mtp
cmake -S llama.cpp -B llama.cpp/build -DCMAKE_BUILD_TYPE=Release
cmake --build llama.cpp/build -j --target llama-server pretrain-emerald-mtp

llama.cpp/build/bin/pretrain-emerald-mtp \
  -m model.gguf --input ./project --output ./emeraldmtp.bin

llama.cpp/build/bin/llama-server -m model.gguf \
  --spec-type emerald-mtp \
  --spec-emerald-mtp-n-auto \
  --spec-emerald-mtp-file ./emeraldmtp.bin
```

Pretraining is optional: the server creates a missing database at startup and fills it from prompts and verified replies. Its parent directory must exist and be writable.

See [emerald_mtp.md](docs/emerald_mtp.md) for documentation on drafting, learning, and database storage, and [validation results](docs/emerald-mtp-validation.md) for measured performance and validation limits.

## Keeping local work safe

The selector refuses to switch if managed files differ from the recorded selection, if anything is staged inside `llama.cpp`, or if an untracked file would be overwritten. Unrelated untracked files and build directories are preserved. There is no `reset --hard`, `clean`, cherry-pick, or commit step.

Keep `.patch-state/` until you have disabled all patches. It stores the exact applied patch contents so an edited patch file can be replaced or disabled correctly. A lock serializes selector invocations, and a pending selection allows recovery after interruption around application. If interrupted files match neither selection, the script stops for manual recovery.

Before using another Git tool to edit, stash, or update `llama.cpp`, disable patches. If you already made local edits, save them outside the checkout and restore the managed files to the active selection before switching. Plain `git stash` does not include patch-created untracked files by default.

## Maintaining patches

The ordered catalog and exact upstream revision are in `patches/series.json`. The submodule pointer must match its `base`. To add a feature:

1. Start with `./configure.py --none` and a clean checkout.
2. Develop the change in a disposable checkout of the pinned upstream revision. For a dependent feature, apply its dependencies there first.
3. Export a binary-capable Git diff as `patches/<feature_name>.patch`. Include added files (plain `git diff` omits untracked files). Do not commit feature changes inside the upstream checkout.
4. Add its name, description, and any `requires` entries to `series.json`, in dependency order.
5. Test it individually, with its dependencies, and with `--all`. Verify `--none` returns a clean checkout.

To update upstream, first disable all patches, fetch and check out the desired official revision, then update `series.json`'s `base`. Rebase the patch files in a disposable checkout, run the tests/builds, and update the parent repository's submodule pointer with `git add llama.cpp`. An upstream update can require source changes; the selector deliberately refuses to guess at conflicts.

```sh
ctest --test-dir llama.cpp/build -R test-turbo-quant --output-on-failure
```

## GitHub release builds

The **Release** workflow builds all maintained patches on the pinned upstream base. Pushes to `main` or `master` that change the submodule, patches, patch manager, or release automation publish an `isa-<run-number>-<commit>` prerelease after every platform build and packaging job succeeds. In **Actions → Release → Run workflow**, leave `create_release` unchecked for compile verification, or check it to publish. Build-only runs retain a complete `release-bundle` artifact for seven days.

The matrix follows upstream's release recipes: macOS ARM64/Intel, iOS XCFramework, Linux x64/ARM64 CPU and Vulkan, Linux x64 ROCm/OpenVINO/SYCL, Linux x64/ARM64 CUDA, Android ARM64, Android/Linux ARM64 Snapdragon, Windows x64/ARM64 CPU, Windows CUDA/Vulkan/OpenCL/ROCm/OpenVINO/SYCL, and the UI. Upstream's custom s390x runner and disabled openEuler/KleidiAI builds are omitted. GPU jobs compile on hosted runners; they do not establish GPU runtime correctness or performance. All TurboQuant formats remain experimental, and only turbo4 has Vulkan acceleration.

A Linux preparation job uses `configure.py --all`, archives the exact patched tree including added files, and checks that `--none` restores pristine upstream. Every platform consumes that same archive. The release includes upstream-style download links, runtime packages, `SHA256SUMS`, and a manifest with the parent commit, upstream base, enabled features, and patch hashes. Publication uses a draft until all uploads complete. An already published release is left unchanged on retries.

Build recipes and dependency setup actions come from the pinned `llama.cpp/.github/` files. GitHub requires reusable workflows in this parent repository, so `.github/workflows/release-builds.yml` is generated, with a drift check before builds. After updating upstream or changing the adaptation script:

```sh
python3 -m pip install PyYAML==6.0.2
python3 .github/scripts/generate-build-workflow.py
python3 .github/scripts/generate-build-workflow.py --check
```

The matrix downloads substantial SDKs and uses GitHub Actions runner time. GitHub Actions must be enabled and repository policy must allow the publish job's `contents: write` permission; no custom release secret is required. Manual dispatch becomes available once the workflow is on the default branch.

The repository skill at `.agents/skills/compile-verifier/SKILL.md` diagnoses these builds and carries fixes through the patch workflow. It defaults manual verification runs to `create_release=false` and uses existing session authorization for commits and pushes.
