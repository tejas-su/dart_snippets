# Answer Key

Try each quick check yourself before reading the answer. The reasoning matters more than the one-word answer.

---

## Lesson 1

[Back to Lesson 1](01-big-picture.md)

1. **Was it profile mode, and on which device?** Debug mode is deliberately slow, so lag seen in `flutter run` may not exist in the real app. Ask for a re-test with `flutter run --profile` on a real phone.
2. **Jank.** When the screen refreshes, the new frame isn't ready, so the old one is shown again: a dropped frame. A 25 ms frame misses one 16 ms refresh, and the picture freezes for a moment.
3. **Monitoring.** You weren't there. It happened on their phone, yesterday, in conditions you can't recreate. Only tools already built into the shipped app (crash reporting) could have recorded it, which is why monitoring must be set up *before* problems happen.

## Lesson 3

[Back to Lesson 3](03-performance-tab.md)

1. **No.** A 5 ms UI bar means `build()` is already fast. The cost is in **drawing**: look for widgets that are cheap to build but expensive to draw (`Opacity`, clips, blurs, shadows) and for oversized images (`debugInvertOversizedImages = true` in a debug build).
2. **The 2 ms block that runs 50 times.** 2 × 50 = 100 ms, against 12 ms. It's not obvious because no single copy *looks* wide: the "widest block" rule misleads when something small repeats. Add the copies up (Bottom Up in the CPU Profiler does it for you).
3. **It's lazy.** It builds only the rows on screen plus a small buffer, builds new ones as they scroll in and discards ones that scroll out. `ListView(children:)` builds all 300 up front.

## Lesson 4

[Back to Lesson 4](04-rebuilds.md)

1. The widget rebuilds **every 30 seconds** even though the name didn't change. One-line fix:
   ```dart
   final name = ref.watch(userProvider.select((user) => user.name));
   ```
2. **Not now**: no visible problem, so measure-first says leave it. But it isn't necessarily "optimal." Check on a **cheap phone** before deciding (green on a flagship can be red there), and remember wasted work still costs battery and heat.
3. A `const` widget is created **once, at compile time**. On each rebuild Flutter is handed the **identical object**, recognises it, and skips that widget and everything under it.

## Lesson 5

[Back to Lesson 5](05-memory.md)

1. **Not a leak.** It always drops back to the **same** 150 MB, so the GC is freeing everything. A leak would land higher after each drop (a staircase). It's still fair to ask whether 150 MB is too high for this app; that's a "too much memory" question (often images), not a leak.
2. **Ambiguous, not proof.** Flutter can keep one copy of the last screen briefly. Repeat with 10 visits: still +1 → not a leak; +10 → a leak, so check `dispose()` and read the retaining path.
3. **Ten timers run at once**, each firing every 10 seconds, forever. Memory climbs step by step (a staircase, not one spike), the network is hit ten times as often, battery drains, and each timer tries to update a notifier that's gone; in Riverpod 3 that throws an error about using a disposed `Ref`, so logs and crash reports fill up. Fix: `ref.onDispose(timer.cancel)`.

### Case 5: the voice-note player

[Back to the case](05-memory.md#case-5-your-turn-the-voice-note-player)

1. **The `_StreamSubscription`.** The service and its stream are *meant* to live forever. The subscription is the first thing that should have ended when the screen closed.
2. The subscription isn't **cancelled**, and the `AnimationController` isn't **disposed**. They're not equal: the subscription is the **cause** (it keeps the State alive). The controller appears in the diff only because the State is alive and holds it; it's collateral damage. Cancelling the subscription alone would bring all three lines to +0, but you must still dispose the controller, because an undisposed controller keeps its ticker running (debug builds throw *"...was disposed with an active Ticker"*).
3. ```dart
   @override
   void dispose() {
     _positionSub.cancel();      // the cause: releases the State
     _waveController.dispose();  // hygiene: stops the ticker
     super.dispose();            // always last
   }
   ```

## Lesson 6

[Back to Lesson 6](06-cpu-profiler.md)

1. **Not itself.** Total 500 ms with self 2 ms means it spends almost nothing in its own code; it **calls** something slow. Expand it in the Call Tree (or find its children in Bottom Up) and follow the time down to the function with the high self time.
2. **No.** `Isolate.run` has a fixed cost: starting the worker and **copying** data in and out. For a 200-byte response that costs more than the parsing, so the app gets *slower*. Use it only for work that takes more than about a frame (~16 ms), and measure before and after.
3. A `NumberFormat` is being **created** for every price shown, probably inside `build()` or a helper called per row. Creating one parses its pattern; using one is cheap. Create it **once** (a `final` field or top-level `final`) and reuse it.

### Case 6: the estimates screen

[Back to the case](06-cpu-profiler.md#case-6-your-turn-the-estimates-screen)

1. **Three problems:**
   - **900 ms idle**: the screen is **waiting**, not working. Check the Network tab and look for `await`s that run one after another.
   - **`NumberFormat` created in a loop**: create it once and reuse it.
   - **`firstWhere` scanning 1,200 tax rates** per lookup: quadratic work.
2. 1,800 ÷ 600 = **3**. Each `build` creates **three** formatters (probably price, quantity and total). Comparing a function's count with its caller's count tells you how many times it runs per call, before you open the code.
3. **Use a `Map`**, built **once** in the notifier:
   ```dart
   final taxRatesByCode = {for (final rate in taxRates) rate.code: rate};
   final rate = taxRatesByCode[line.taxCode];   // one step, any list size
   ```
   Bonus: `firstWhere` **throws** when nothing matches, while a map returns `null`, which forces the code to handle an unknown tax code. That exact throw is the crash report in [Lesson 8](08-monitoring-in-production.md#anatomy-of-a-report).

## Lesson 7

[Back to Lesson 7](07-network-and-app-size.md)

1. A **`FutureBuilder` whose future is created in `build()`** (every rebuild while typing starts a new request), or a **Riverpod family parameter without `==`** (each rebuild creates a "new" provider that fetches again).
2. **400 ms** if none depends on another (they run together; the total is the slowest one). **800 ms** if the third needs a field from the first: first → third is a 400 + 400 chain, and the second runs alongside it.
3. **Crash reports from that release become unreadable.** The shipped code is obfuscated, so stack traces arrive as `xk.a`, `Qb.r`. The symbols are the only translation, they only match the exact build they came from, and once deleted they can't be regenerated.

## Lesson 8

[Back to Lesson 8](08-monitoring-in-production.md)

1. **`#2 JobNotifier._applyFilter`**: the first frame that's **your** code. `#0` and `#1` are Dart's map internals, where the error surfaced, not where the mistake is. Start at the first frame you own, then read downward (`#3 build`) for how it got there.
2. Step by step:
   1. **Triage:** confirm the crashes are new in this release, and how many users they affect.
   2. **Context:** read the reports: first frame of yours, the screen key, breadcrumbs, and what that Android version has in common (a platform API behaving differently, a plugin).
   3. **Reproduce:** on a phone running that Android version, following the breadcrumbs.
   4. **Fix** one thing, and add a test for the failing path.
   5. **Ship** the fix and **verify**: crash-free users for that version recovers in the monitoring dashboard. The release's symbols must be uploaded for step 2 to work at all.
3. A network failure on a train **isn't actionable**: no engineer can change code because a user went through a tunnel. Reporting every one floods the crash console and buries real bugs (a list people learn to ignore is worse than none), which is why the reporting helper drops them on purpose. "How often does the network fail?" is a **metric** question: answer it with an analytics event or performance monitoring (request failure rates), where volume is exactly what you want to count.
