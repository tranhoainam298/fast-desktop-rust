# Rust verification: 2.5.0-alpha.2 and historical alpha.1


## Alpha.2 released candidate â€” warm Rust observer

Native Windows x64 executable SHA-256:
`2bfc55ad8c125bd7f89f2866088f151852ac7c0d0139b8c4a62a96982cf89ed9`
(1,353,728 bytes). Alpha.1 baseline executable:
`53b88be6a8af088364d6e836122b7bc535c5bb86e4216d1c121ee0321a3ad5c1`.

Same Windows computer and disposable WinForms fixture, 30 warm MCP round trips
per condition, distinct fresh fixture runs. Exact HWND/PID and title runs are
reported separately. Cold is one first observation, not a population median.

| UIA workload | Alpha.1 p50/p95 | Alpha.2 p50/p95 | Speedup p50 |
|---|---:|---:|---:|
| Warm title | 112.49 / 139.13 ms | 41.57 / 56.63 ms | 2.71x |
| Warm HWND/PID | 85.04 / 91.02 ms | 39.35 / 49.62 ms | 2.16x |
| Cold title (single) | 118.94 ms | 115.68 ms | â€” |
| Cold HWND/PID (single) | 110.17 ms | 136.41 ms | â€” |

Warm observer checks: 15/15 (including actual process reuse, request-count
recycle, killed worker recovery, timeout termination, fresh observation after
timeout, cross-client effect and no worker left after daemon exit). A
deliberately suspended **owned** child returned observation unavailable in
308.15 ms with a 300 ms deadline, and the following fresh request worked.
The separate title-based smoke passed 9/9. Both tests excluded synthetic
password/edit canaries, rejected minimized/background targets, and verified
exactly one control invocation. No tree or window-state caching.

Non-GUI exact candidate: 14/14 source unit tests, 24/24 MCP contracts,
316/316 invalid arguments, 840/840 isolated IPC assertions, 3 SDK smoke
checks and 800/800 SDK concurrent list requests. Native PE and embedded-path
privacy tests passed. Three fresh owned WinForms gesture runs passed 66/66
checks (same fixture source compiled for locally installed .NET 9 for QA only).
Chrome and Edge disposable loopback browser checks passed 5/5 each;
Notepad and Explorer independent scratch state, Word and Excel independent
document checks passed; Calculator screenshot independently showed 78.
No personal browser profile or original document was used for these tests.

Warm local MCP protocol A/B, 750 timed requests each (three alternating runs):
alpha.1 tools/list p50/p95 0.0791/0.1217 ms; alpha.2 0.08215/0.1306 ms.
Ping p50/p95 0.0379/0.0663 ms versus 0.0391/0.0638 ms. No meaningful protocol
speedup is claimed for the change: the new optimization targets UIA.
Actual user/app and end-to-end latency vary.

## Reviewed experimental build (desktop benchmarks)

The native Rust preview was exercised on Windows x64 with authorized fresh scratch windows and documents. Exact experimental executable SHA-256: `0ddbaeacd49e6737d7f92f4140ecd70282fc14608dbec49ad02f532ee61b460e`. The subsequent release build differs by version metadata and privacy-remapped compiler paths; its results are separated below. No raw screen captures, usernames, private app data or per-user logs are published.

| Test group | Result |
|---|---:|
| Rust unit tests | 13/13 |
| MCP contracts | 24/24 |
| Invalid request matrix, both MCP eras | 316/316 |
| Isolated IPC self-tests, 40 repetitions | 840/840 assertions |
| SDK smoke | 3/3 |
| 8 clients / SDK stress | 800/800 requests |
| 3 new gesture fixtures / wrong-PID target refusal | 66/66 checks |
| UIA 2-client observation and effect | 9/9 |
| Chrome and Edge independent loopback load | 5/5 each |
| Native app scratch tests | Notepad, Explorer, Calculator, Word, Excel, VS Code verified |
| Public browsing | Six site visits, inspection and scroll dispatched; actual scroll verified on YouTube and TikTok via before/after visual review |

### Improvements found during testing

- Modern Notepad initially dropped or duplicated rapid Unicode input. A measured per-app settling interval restored exact saved Vietnamese/emoji text; other apps retain the faster cadence.
- Fixture runs initially showed intermittent focus/drag delivery. Move and cursor verification are now separated from physical click/drag, with bounded settling and no automatic replay of uncertain outcomes. Three consecutive final experiment fixture runs passed.
- Multiple windows with identical names now support an explicit HWND/PID selector. The fixture rejected a wrong PID without clicking; Calculator's exact window was selected and the value 78 visually verified. This is not a claim that all UIA providers support all controls.

### Performance

Warm sequential tools/list, 750 timed requests per version, three alternating runs with excluded warm-ups: C# p50 0.20895 ms, Rust p50 0.0778 ms (**2.69x**); C# p95 0.3248 ms, Rust p95 0.1283 ms. Local SDK stress completed 800/800. Two live Rust UIA observation payloads were 2,426 and 2,435 UTF-8 bytes; size depends on the app. Thirty fixture UIA observations measured ~91.65 ms native p50 and 93.3 ms MCP p50. The one-shot Rust worker is slower than the earlier warmed C# worker; this is not a simultaneous GUI A/B benchmark. Pointer settling prioritizes correctness over raw key or mouse dispatch speed. No claim of lower end-to-end agent latency, guaranteed token reduction, or universal app compatibility.

## Privacy-remapped release build

Version `2.5.0-alpha.1`, 1,317,376-byte native Win64 executable, SHA-256 `53b88be6a8af088364d6e836122b7bc535c5bb86e4216d1c121ee0321a3ad5c1`.

- Rust source unit tests: 13/13; new release binary: 24/24 MCP contracts, 316/316 invalid inputs, 840/840 isolated IPC assertions, SDK smoke 3/3 and stress 800/800. Native PE and embedded-path/privacy scan passed.
- Exact release GUI: 66/66 over three new owned fixture runs, including wrong-PID refusal. Edge loopback and independent Word/Excel scratch save passed. Separate Chrome, Notepad/Explorer/Calculator and UIA observation attempts were blocked by Windows foreground activation policy with no input sent; intentionally not bypassed. Their successful earlier results above are tied to the experimental hash, not the release executable.
- All 72 locked crates' cached package hashes matched Cargo.lock. Official OSV query returned zero matching advisories at review time (not a claim of no unknown vulnerability). Rust std and crate notices included.

Full cross-account/session/elevation/remote ACL, multi-monitor and adversarial user-interference certification, independent production security review and full UI provider coverage remain open. Do not claim zero defects. GitHub CI runs non-GUI tests only. See [releasing](docs/RELEASING.md) to reproduce with a fresh locally authorized fixture.
