# Profiling & Monitoring Cheat Sheet

Keep this open while you work. Each row links to the lesson that explains it.

## Before you measure anything

- **Profile mode:** `flutter run --profile`. Debug-mode timings mean nothing.
- **A real phone.** For decisions, a cheap or old one.
- **Measure → change one thing → measure again.**

## Symptom → tool → usual cause

| Symptom | Tool | Usual causes | Lesson |
|---|---|---|---|
| Stutter / jank | Performance overlay → Performance tab | Tall UI bar: work in `build()`, `ListView(children:)`, rebuild storms. Tall raster bar: `Opacity`, clips, blurs, oversized images | [3](03-performance-tab.md) |
| One tap / keystroke rebuilds a lot | Rebuild stats, `debugPrintRebuildDirtyWidgets` | `ref.watch` of a whole state, watch too high in the tree, missing `const` | [4](04-rebuilds.md) |
| Memory climbs and doesn't come back | Memory tab: snapshot diff + retaining path | Undisposed controllers, uncancelled subscriptions/timers, unremoved listeners, `keepAlive` families, caches with no limit | [5](05-memory.md) |
| A screen is slow to open | CPU Profiler → Bottom Up | Big JSON on the UI thread, formatters/regexes created in loops, quadratic lookups | [6](06-cpu-profiler.md) |
| Slow, but the profiler is mostly idle | Network tab, timeline, `Stopwatch` | Sequential `await`s, slow or repeated requests | [6](06-cpu-profiler.md#case-5-the-profiler-says-nothings-happening-but-the-app-is-slow), [7](07-network-and-app-size.md) |
| Big download | `--analyze-size` → App Size tab (Diff mode) | Bundled media, packages with native code, unused font weights | [7](07-network-and-app-size.md#part-b-app-size) |
| Problems on users' phones | Crash reports, performance monitoring, analytics | Read the report: first frame of **yours**, keys, breadcrumbs, device | [8](08-monitoring-in-production.md) |

## Frame chart: which bar is tall?

| Tall **UI** bar | Tall **raster** bar |
|---|---|
| "What is my code **doing**?" | "What am I asking the GPU to **draw**?" |
| Look at `build()`, rebuilds, parsing | Look at `Opacity`, clips, shadows, blurs, image sizes |

## Rebuild cost = how often × how much × how expensive

Shrink any one: `select`, push `ref.watch` down, `const`, move work to the notifier.

## Memory: the open-close test

```
GC + snapshot → open/close the screen N times → GC + snapshot → Diff
count matches N → leak · +1 → repeat with a bigger N
sort by RETAINED size · read the retaining path from the root down
the first link that shouldn't exist is the bug
```

| Root of the path | Usual cause |
|---|---|
| Static field / singleton | Listener never removed; cache with no limit |
| `ProviderContainer` | `keepAlive` (often a family) that should auto-dispose |
| `Timer` / `StreamController` | Never cancelled |
| `NavigatorState` | Usually not a leak; a navigation bug (`push` vs `go`) |

**Every "start" needs a matching "stop":** `dispose()`, `cancel()`, `removeListener` with the **same** function reference, `ref.onDispose`.

## CPU Profiler: reading Bottom Up

- **Self time** = the function's own work. **Total** = plus everything it called.
- High total, low self → look inside it.
- Compare **counts** with the caller's count: 600 builds, 1,800 constructions = 3 per build.

| Signature | Likely cause |
|---|---|
| Huge self time | Heavy work on the UI thread → reuse, cache, `Isolate.run` (only when it's > ~16 ms) |
| A constructor with a huge count | Formatter / regex created repeatedly → create once |
| `where` / `indexOf` / `firstWhere`, count = rows × list size | Quadratic work → precompute in the notifier, use a `Map` |
| `==` / `props` / `hashCode` with a huge count | Big lists in `Equatable.props` → split the state |
| Framework layout/text at the top | Call Tree, walk up to your widget (`IntrinsicHeight`, `shrinkWrap`) |
| `toString` / `StringBuffer` / interpolation | Log strings built in a hot path → log small, no personal data |
| Mostly idle | **Waiting**, not working → parallelise, defer, check the network |

## Network shapes

| Shape | Problem | Fix |
|---|---|---|
| Staircase | Waterfall | Parallel (`Future.wait`, `(a, b).wait`) or one joined query |
| Same URL repeating | `Future` created in `build()`, or a family param without `==` | Provider / value equality |
| Huge responses | Over-fetching | Select needed columns, paginate |
| Burst differing only by ID | N+1 | Fetch with the list, or one batched request |

## Release builds

```bash
flutter build appbundle --obfuscate --split-debug-info=build/symbols
```

**Keep the symbols for every release** (upload them to the crash tool). Without them, crash traces are unreadable. Translate one by hand with `flutter symbolize -i crash.txt -d <symbols file>`.

## Monitoring rules

- Install the error nets in `main()`: `FlutterError.onError` and `PlatformDispatcher.instance.onError`. No `runZonedGuarded` needed.
- **Fatal** = the app could not continue. Framework errors are non-fatal.
- Route every handled failure through one helper that drops the non-actionable ones. "Could an engineer change code in response?"
- Never `runtimeType` in reports (obfuscation renames it); use hand-written names.
- No personal data in breadcrumbs, screen names, event parameters or logs.
- Keep the vendor SDK behind an interface; a reporter must never throw.
- Look at the slowest users (p90/p95), not just the average.
