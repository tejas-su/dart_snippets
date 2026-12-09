# Lesson 8: Monitoring in Production

Everything so far happened **at your desk**: your phone, your DevTools, problems you can reproduce. This lesson is about the app **after it ships**, on phones you'll never see. You weren't there when it broke, so the app has to collect the evidence for you.

---

## The four signals

| Signal | Answers | Example |
|---|---|---|
| **Crashes** (fatal) | *"Did the app die?"* | The app closed on launch for some Android 11 users |
| **Non-fatal errors** | *"Did something break that the user survived?"* | Saving an estimate failed with a permission error |
| **Performance** | *"Is it slow for real users?"* | App start takes 6 s on budget phones |
| **Analytics** | *"What do people actually do?"* | Many people abandon the sign-up flow at step 3 |

The headline number most teams watch is **crash-free users**: the share of users who had **no crash** in a period ("99.6% crash-free users this week").

---

## Part 1: How an error gets from the phone to you

Errors in Flutter come from **three places**, and each needs its own net:

```
┌───────────────────────────────────────────────────────────────┐
│ 1. Errors inside Flutter's own work (build, layout, paint)    │
│    → caught by FlutterError.onError                           │
│    e.g. a RenderFlex overflow, a null error inside build()    │
├───────────────────────────────────────────────────────────────┤
│ 2. Uncaught async errors (a Future that threw, nobody caught) │
│    → caught by PlatformDispatcher.instance.onError            │
│    e.g. an await in a button handler that threw               │
├───────────────────────────────────────────────────────────────┤
│ 3. Errors in long-lived isolates you spawn yourself           │
│    → caught through the onError port of Isolate.spawn         │
│    (Isolate.run rethrows its error in the caller, so those    │
│     land in your try/catch or in net 2)                       │
└───────────────────────────────────────────────────────────────┘
                              │
                              ▼
                    crashReporter.recordError(...)
                              │
                              ▼
         your crash tool (Crashlytics, Sentry, ...)
```

Setting up the first two nets in `main()`:

```dart
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await initCrashTool(); // whichever vendor you use

  // Net 1: framework errors. The app usually survives these → non-fatal.
  FlutterError.onError = (details) {
    crashReporter.recordError(details.exception, details.stack, fatal: false);
  };

  // Net 2: uncaught async errors.
  PlatformDispatcher.instance.onError = (error, stack) {
    crashReporter.recordError(error, stack, fatal: false);
    return true; // "handled": don't also crash the app
  };

  runApp(const App());
}
```

Two decisions here that beginners often get wrong:

1. **You don't need `runZonedGuarded`.** Many older tutorials wrap `runApp` in it. `PlatformDispatcher.instance.onError` covers the same ground, and creating a new zone *after* `WidgetsFlutterBinding.ensureInitialized()` causes a **zone mismatch** error.
2. **Decide what "fatal" means, and be strict.** A good definition: *fatal* means **"the app could not continue,"** not "this was bad." A layout overflow is ugly, but the app keeps running. Counting those as fatal drags down the crash-free-users number for things that never crashed anything, and the metric stops meaning anything. (Many vendor setup snippets mark everything fatal; think before copying them.)

A crash reporter must also **never throw**. If reporting an error causes an error, that error goes back into the same nets, and you get a loop. Wrap every vendor call in a `try`/`catch` inside your reporter.

---

## Part 2: Reading a crash report

### Anatomy of a report

```
╔════════════════════════════════════════════════════════════════╗
║ ① StateError: Bad state: No element                            ║
║   2,140 events · 318 users · since v2.4.0 (NEW in this version)║
╠════════════════════════════════════════════════════════════════╣
║ ② Stack trace                                                  ║
║   #0  ListBase.firstWhere            (dart:collection)         ║
║   #1  EstimateNotifier._taxRateFor   (estimate_notifier.dart:88)
║   #2  EstimateNotifier._recalculate  (estimate_notifier.dart:61)
║   #3  EstimateNotifier.addLine       (estimate_notifier.dart:34)
╠════════════════════════════════════════════════════════════════╣
║ ③ Keys:        screen = /jobs/:jobId/estimate                  ║
║ ④ Breadcrumbs: opened estimate → added line → changed tax code ║
║ ⑤ Device:      Android 12 · budget phone · app v2.4.0          ║
╚════════════════════════════════════════════════════════════════╝
```

**① What, and how bad.** The error type and message, then **how many users** and **since which version**. "New in v2.4.0" is gold: something in that release caused it.

**② Where.** Read the stack from the top down, **skipping framework and Dart frames until you reach your own code**. `#0` is Dart's `firstWhere`: where it **blew up**. `#1`, `_taxRateFor`, is the first frame that's **yours**: where to look.

> Recognise it? `firstWhere` **throws when nothing matches**. That's the [CPU Case 6](06-cpu-profiler.md#case-6-your-turn-the-estimates-screen) lookup: a user picked a tax code missing from the list. A map lookup returns `null` instead, and **forces** the code to handle "unknown tax code." Performance fixes and crash fixes often turn out to be the same fix.

**③ Keys.** The state at the moment of the crash, for example *which screen*. Most crash tools let you set custom keys. Update a `screen` key on every navigation (a route observer is a good place) and every report tells you where the user was.

**④ Breadcrumbs.** The last few steps before the crash: your trail for reproducing it.

**⑤ Device.** One phone model? One OS version? Old phones only? That tells you which device to profile on.

### Why you need the symbol files

In Lesson 7 the release build used `--obfuscate --split-debug-info=build/symbols`. Obfuscation **renames everything** in the shipped app, so a raw crash from a user's phone looks like this:

```
#0  xk.a                  (unparsed)
#1  Qb.r                  (unparsed)
#2  Qb.k                  (unparsed)
```

The **symbol files** are the dictionary that translates `Qb.r` back to `EstimateNotifier._taxRateFor`. Either:

- **upload** them to the crash tool as part of every release, so it translates automatically, or
- translate a trace by hand: `flutter symbolize -i crash.txt -d build/symbols/app.android-arm64.symbols`

**Delete the symbols → every crash from that release is unreadable, forever.** Symbols only match the exact build they came from, so keep them **per release build**.

### Obfuscation catches a second trap: class names

```dart
reason: '${failure.runtimeType}'   // ❌ in an obfuscated build this says "xk"
```

Under obfuscation, `runtimeType` returns the **renamed** class, and it fails **silently**, only in release builds, which is exactly where you need it. Give each failure a **hand-written, stable name** instead. Pattern matching still works under obfuscation (only names are rewritten), and string literals aren't touched:

```dart
String reportName(AppFailure failure) => switch (failure) {
      NetworkFailure() => 'network',
      PermissionFailure() => 'permission_denied',
      ValidationFailure() => 'validation',
      _ => 'unexpected',
    };
```

---

## Part 3: Handled errors: report less, on purpose

Many apps don't throw across layers; they return `Either<AppFailure, T>`. A `Left` is **handled**: the user sees a message and nothing crashes. Should every `Left` be reported?

**No.** This is one of the most important ideas in monitoring:

```
 A user on a train goes through 50 tunnels → 50 NetworkFailures
 A user mistypes a VIN                     → 1 ValidationFailure
 A permission rule blocks a valid save     → 1 PermissionFailure  ← the real bug

 Report everything → 52 issues; the real bug is buried
 Report precisely  →  1 issue;  the real bug is obvious
```

The test to apply to every failure type:

> ***"Could an engineer change code in response?"*** If the answer is no, it does not belong in the crash console.

Put that decision in **one place**, so call sites don't have to think about it:

```dart
bool isWorthReporting(AppFailure failure) => switch (failure) {
      NetworkFailure() || ValidationFailure() => false, // not actionable
      _ => true,                                        // probably a bug
    };

Future<void> reportFailure(
  AppFailure failure, {
  required String origin,
  required StackTrace stack,
}) async {
  if (!isWorthReporting(failure)) return;
  await crashReporter.recordError(
    '$origin: ${reportName(failure)}',
    stack,
    fatal: false,
  );
}
```

```dart
final result = await repository.saveEstimate(estimate);
result.match(
  (failure) {
    state = EstimateState.error(failure);
    reportFailure(failure, origin: 'EstimateNotifier.save', stack: StackTrace.current);
  },
  (saved) => state = EstimateState.saved(saved),
);
```

Pass the stack from **the caller** (`StackTrace.current` at the call site, or `st` from your own `catch (e, st)`). If the helper captured it internally, the helper would be the top frame of every report and the crash tool couldn't group issues properly.

"How often does the network fail?" is a fair question, but the crash console is the wrong place to answer it. That's a **metric**: an analytics event or a performance-monitoring number, where volume is the point.

> 🧠 **A crash list you've learned to ignore is worse than no crash list.** Precision beats volume.

---

## Part 4: Privacy in monitoring

Crash reports, breadcrumbs and analytics **leave the phone** for a third party. Good rules to adopt:

| Rule | Why / how |
|---|---|
| No IDs or personal data in screen names | Use route **patterns** (`/jobs/:jobId`), never resolved paths (`/jobs/8f3a-...`) |
| Breadcrumbs are short **authored** text, never raw log lines | App logs often contain personal data |
| Analytics event parameters are simple values (strings, numbers) | Never pass whole objects; they get serialised with everything inside |
| No names, messages, phone numbers or tokens anywhere in telemetry | Also covered in [CPU Case 4](06-cpu-profiler.md#case-4-the-cost-hidden-in-a-log-line) |

Write breadcrumbs as **what happened**, not **what the data was**:
```dart
crashReporter.leaveBreadcrumb('estimate: tax code changed');      // ✅
crashReporter.leaveBreadcrumb('tax code changed for John, +91…'); // ❌
```

---

## Part 5: Performance in production

Lessons 2–7 measured performance on **your** phone. In production you want the same numbers from **everyone's** phone:

| Metric | What it tells you |
|---|---|
| **App start time** | Time to the first screen ([CPU Case 5](06-cpu-profiler.md#case-5-the-profiler-says-nothings-happening-but-the-app-is-slow) in the real world) |
| **Slow / frozen frame rate** | The share of janky frames: Lesson 3's red bars, averaged over all users |
| **Network request times** | Lesson 7's Network tab, on real Wi-Fi and mobile data |
| **Custom traces** | Timers around your own operations: "open job → screen ready" |

Look at the **slowest** users, not just the average. Check the slowest 5–10% (the "p90" / "p95"). An average of 1.2 s can hide a tenth of users waiting 8 s on old phones.

---

## Part 6: Keep the vendor behind an interface

Don't call the crash tool's SDK from all over the app. Define a small interface the app depends on, and put the vendor behind it:

```dart
abstract interface class CrashReporter {
  /// fatal = "the app could not continue", not "this was bad".
  Future<void> recordError(Object error, StackTrace? stack, {bool fatal = false});

  /// Short, authored text. Never a raw log line.
  void leaveBreadcrumb(String message);
}
```

```
 your app code                         implementations
 ─────────────                         ───────────────
 CrashReporter (interface)   ◄──────── FirebaseCrashReporter  (the only file
                                                               that imports the SDK)
                             ◄──────── NoopCrashReporter      (debug builds, default)
                             ◄──────── RecordingCrashReporter (tests: records calls)
```

- **Switching vendors** means changing one class, not hunting through the app.
- **Safe defaults:** a no-op implementation means tests and debug builds run without any vendor configured.
- **Testable:** in a test, use the recording version and **assert** that a failure was, or wasn't, reported. Monitoring code gets tests like any other code.
- **Never throws:** the real implementation wraps every SDK call in `try`/`catch` (see Part 1).

The same shape works for analytics (an `AnalyticsSink` interface) and for custom performance traces.

---

## The whole course in one picture

```
            PRODUCTION (Lesson 8)                       YOUR DESK (Lessons 1–7)
 ┌──────────────────────────────────────┐   ┌─────────────────────────────────────┐
 │ 1. DETECT   crash report / slow trace│   │ 4. REPRODUCE  profile mode,         │
 │             / crash-free users drops │   │               real (similar) device │
 │ 2. TRIAGE   most users? new version? │──►│ 5. LOCATE     overlay → Perf tab    │
 │ 3. CONTEXT  stack → first frame of   │   │ 6. DIAGNOSE   CPU / Memory / Network│
 │             YOURS, keys, breadcrumbs,│   │               / rebuilds            │
 │             device                   │   │ 7. FIX        one change at a time  │
 └──────────────────────────────────────┘   │ 8. RE-MEASURE same action, compare  │
                  ▲                          └─────────────────┬───────────────────┘
                  │       9. SHIP → VERIFY the metric improved │
                  └────────────────────────────────────────────┘
```

---

## ✏️ Final check

1. A stack trace shows `#0 Map.[]`, `#1 _InternalLinkedHashMap...`, `#2 JobNotifier._applyFilter`, `#3 JobNotifier.build`. Which frame do you look at first, and why?
2. After a release, crash-free users drops from 99.7% to 97.1%, and all the new crashes are on one Android version. What do you do, step by step?
3. A teammate wants to call `recordError` for **every** `NetworkFailure` "so we can see how often the network fails." Why is that a bad idea, and where should that question be answered instead?

[Answers](answers.md#lesson-8)
