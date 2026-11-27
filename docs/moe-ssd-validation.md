# MoE SSD paging experiments

## Implementation

Pinned upstream: `0ac1a7fd35c127a18c0cbc6c57d12e256a6a385b` (2026-10-29). The previous pin was `45451c366d4256f94fbc8845645e31a6b9155054`. All seven existing selectable features are retained. Upstream now uses a 50/50 segmented-LRU expert cache; its `--moe-cache-mib` interface and total-budget semantics remain unchanged.

- `moe_expert_prefetch` submits selected expert host ranges to `llama_prefetch()` before GPU upload. With the expert cache, small-batch misses across gate/up/down projections are submitted together; cache hits do not fault host copies back in. Uncached transfers prefetch each projection's selected slices. Large-batch cache fallback retains upstream behavior. This uses OS prefetch requests, without a worker pool, direct-I/O engine, or next-layer prediction.
- `moe_mmap_random` applies POSIX random-access advice to mmap-backed routed expert weight tensors. This suppresses speculative filesystem read-ahead into adjacent cold experts. It does not suppress the initial whole-file mmap prefetch. It is a no-op on Windows and for non-mapped weights.

The patches are independent, need no other feature, and activate when selected. Neither changes router decisions, expert count, quantized weight bytes, or sampling. They do not promise bitwise equality across all devices or workloads. Their usefulness depends on storage, memory pressure, workload, and backend. The design targets on-demand SSD expert delivery discussed by [SSD-LLaMA](https://arxiv.org/html/2609.18110v1); it implements a narrow OS-assisted experiment rather than that paper's complete engine.

## Local verification

- Every retained feature with its dependency closure: selector apply/none round trip passed. Both new patches individually, together, and the complete nine-feature selection passed round trips. None restored clean tracked upstream and removed patch-created files in the sandbox.
- CPU Release build: seven tests passed (TurboQuant, argument parsing, quantization functions, EmeraldMTP persistence, Prism model fixture, PTQ element mapping, PQ row shapes).
- Vulkan Release build: server and relevant tests built. Five tests passed (TurboQuant, argument parsing, quantization functions, EmeraldMTP, Prism model fixture).
- Vulkan backend comparisons: 11 supported SET_ROWS cases passed; 12 unsupported cases were skipped. All 21 selected turbo4 FLASH_ATTN_EXT cases passed.
- Release workflow regenerated; drift check and both release-packaging tests passed. The new upstream standalone s390x zDNN job is excluded because it requires a custom runner, consistent with the existing fork policy.
- Final combined build: the five CPU/common tests passed again, and the Prism folded-model fixture passed on Vulkan, including tied embeddings and PTQ1_0/PQ2_0 quantization.
- CUDA/HIP, Metal, and SYCL were ported but not compiled or run locally. Their hardware coverage is not established by the CPU/Vulkan results. No remote build dispatch was performed.

## Exploratory full-model measurements

Hardware: AMD Ryzen AI 9 HX 370 / Radeon 890M, RADV GFX1150 Vulkan, approximately 32 GiB Linux RAM plus 32 GiB reserved GPU memory. Compiler: GCC 14.2, Release. Model: the local two-shard `Qwen3.8-Flash-Next-Uncensored-IQ2_M` (74.6 GiB total), architecture `qwen4exp`, 512 experts per layer, top-10 routing. The logs report 46,200 MiB of host expert weights and about 2,439 MiB of Vulkan-resident model weights.

Settings: `-ngl all --device Vulkan0 --cpu-moe --load-mode mmap --no-repack -c 4096 -np 1 -b 512 -ub 512 -fa on -t 8 --no-warmup --perf`. MTP disabled. Request: prompt `The capital of France is`, five prompt tokens, 16 generated tokens, temperature 0, seed 42, ignore EOS, prompt reuse disabled. Cache runs additionally used `--fit off` and verbosity 4. No task-owned builds or operator tests ran during these requests.

| Selection | Expert cache | Prompt time | Server generation rate | Request-attributed disk reads |
| --- | --- | --- | --- | --- |
| Pristine new upstream | 0 | 28.92 s | 0.422 tokens/s | 39.91 GiB |
| Both experiments only | 0 | 12.86 s | 0.470 tokens/s | 5.46 GiB |
| Pristine new upstream | 4096 MiB | 21.78 s | 1.107 tokens/s | 31.69 GiB |
| Both experiments only | 4096 MiB | 2.18 s | 3.515 tokens/s | 5.09 GiB |
| All nine features (final build) | 4096 MiB | 1.89 s | 2.014 tokens/s | 5.07 GiB |

All five requests produced identical generated token ID sequences. All three 4096 MiB runs reported 5,997 expert-cache hits, 3,618 misses, a 62.37% hit rate, and 6,801.42 MiB uploaded. Rates are the server's reported generation rates; disk reads are `/proc/<pid>/io` deltas around the request, excluding model loading.

These are single short requests, not controlled cold-cache or steady-state benchmarks. Runs were sequential, shared normal background services, and did not flush OS caches; run order and memory pressure can influence the results. The same generated expert trace is useful for comparison, but does not establish performance on unrelated chat, long prompts, or MTP verification. Token parity on one trace is not a general quality evaluation. The baseline cache run followed the experimental cache run; the final all-feature run followed the baseline. The different experimental/full-build rates have not been isolated to a specific feature or environmental cause. Longer repeated trials and separate patch measurements are still needed to attribute and generalize the observed improvement.

On this build/device, a cache-enabled automatic memory-fit trial aborted while scheduling a dummy MoE cache tensor. `--fit off` avoided that startup path for the 4096 MiB run. A 12288 MiB cache trial with fitting disabled failed Vulkan buffer allocation; it is not a recommended setting.

## Trying the patches

The experiments are included in `--all`. To test only the paging changes, stop inference before selecting and rebuilding:

```sh
./configure.py --enable moe_expert_prefetch moe_mmap_random
cmake -S llama.cpp -B llama.cpp/build -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON
cmake --build llama.cpp/build -j4 --target llama-server
```

For the measured cache configuration, use `--cpu-moe --moe-cache-mib 4096 --fit off --load-mode mmap --no-repack -ngl all -c 4096 -np 1 -b 512 -ub 512 -fa on`. Start without MTP; compare it separately using accepted draft tokens and total generation time. Keep the same prompt, generation length, sampling, thread count, and device when comparing selections. A cache budget that worked for this 4K single-slot run may not fit larger contexts, extra slots, or a draft model.

The pre-reconciliation source snapshot and detailed local build/test/measurement logs are retained at `/tmp/isa-upgrade-rhml91m_`. They are temporary local artifacts, not release evidence for other hardware.
