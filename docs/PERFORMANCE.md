# Performance

Fast Desktop uses cached static MCP schemas and native Windows APIs to reduce local protocol overhead. In a Windows x64 A/B benchmark of 750 warm sequential tools/list requests per version, the experimental Rust build measured median **0.0778 ms**, against **0.20895 ms** in the previous C# preview (2.69x for this workload). The historical alpha.1 Rust UIA implementation started a fresh worker per request. Alpha.2 retains a bounded read-only worker and reuses COM (no snapshot cache): on the same fixture, warm title-based MCP p50 fell from 112.49 to 41.57 ms and exact HWND/PID p50 from 85.04 to 39.35 ms. Each measurement uses 30 observations; the first cold observation is recorded separately. The actual improvement depends on the application and UIA provider. Input settling improves reliability at a deliberate latency cost.

Do not quote protocol milliseconds as end-to-end agent or GUI latency. Run a comparable benchmark with `python benchmarks/benchmark_protocol.py --exe <candidate.exe>` and see script options. Read [verification](VERIFICATION.md) for scopes and [RUST_GUI_QA](../RUST_GUI_QA.md) for the reviewed experimental baseline. The previous C# binary and new Rust binary must be independently hash-bound for A/B measurements.

To reproduce the warm GUI benchmark, use the explicitly authorized disposable fixture in [tests/README.md](../tests/README.md), including `--exact-selector` and `--check-warm-worker` for alpha.2. Use different evidence paths for each version. No external apps or personal documents are needed.

The alpha.1 vs alpha.2 protocol retest (750 warm listTools requests each) measured p50 0.0791 vs 0.08215 ms, respectively. No protocol improvement is claimed in alpha.2; the measured gain is UIA observation.
