# Lesson 7: Network & App Size

The CPU Profiler shows when the app is **working**. [CPU Case 5](06-cpu-profiler.md#case-5-the-profiler-says-nothings-happening-but-the-app-is-slow) showed it can't see **waiting**. This lesson covers a big source of waiting (the network) and something that happens before the app even runs (the download size).

---

## Part A: The Network tab

**Open it:** DevTools → **Network**, then use the app. Requests appear live.

```
 Method  URL                              Status  Duration  Size
 ─────────────────────────────────────────────────────────────────
 GET     /rest/v1/jobs?select=*            200     840 ms    2.1 MB
 GET     /rest/v1/customers?id=eq.17       200     120 ms    1.2 KB
 POST    /functions/v1/assistant           200   3,200 ms    4.0 KB
```

Each row shows **what** was requested, **how long** it took and **how big** the response was. Click a row for headers, the request body and the response.

⚠️ **Limitation:** the Network tab sees traffic that goes through **Dart's HTTP stack** (which, for example, the Supabase Dart client uses on mobile). Traffic a plugin makes **natively** (some Firebase SDK calls, for example) or over **WebSockets** (such as Supabase Realtime) may not appear, or may appear differently. "I don't see it" doesn't mean "it didn't happen."

Four problems come up again and again, each with a recognisable **shape** in the request list. The examples use Supabase-style URLs, but the shapes are the same with any backend.

### Case 1: The waterfall: requests waiting for each other

```
 Time →   0ms        500ms       1000ms      1500ms
 /jobs/42     ████████
 /customers/17         ██████
 /vehicles/9                 ██████
 /estimates?job=42                 ████████
                                   total ≈ 1.6 s
```

```dart
final job      = await jobRepo.fetch(42);
final customer = await customerRepo.fetch(job.customerId);
final vehicle  = await vehicleRepo.fetch(job.vehicleId);
final estimate = await estimateRepo.forJob(42);
```

Each request starts **only after the previous one finishes**, but the last three only need the job's IDs, not each other.

**Fix 1: run the independent ones together.**
```dart
final job = await jobRepo.fetch(42);
final (customer, vehicle, estimate) = await (
  customerRepo.fetch(job.customerId),
  vehicleRepo.fetch(job.vehicleId),
  estimateRepo.forJob(42),
).wait;
```
```
 /jobs/42     ████████
 /customers/17         ██████
 /vehicles/9           ██████
 /estimates?job=42     ████████
                       total ≈ 0.8 s ✅
```

**The rule:** requests that don't depend on each other take as long as the **slowest one**. A chain of dependent requests takes the **sum** of that chain. Three 400 ms requests, all independent: 400 ms. If the third needs a field from the first: first → third is 800 ms, and the second runs alongside, so 800 ms total, not 1,200.

**Fix 2 (often better): one request.** Supabase (like most backends) can return related rows in **one** query with an embedded select, so the database does the joining:
```dart
.from('jobs').select('*, customer:customers(name, phone), vehicle:vehicles(make, model)')
```
*(This query belongs in the data layer, never in a widget.)*

> 🧠 **Shape:** a **staircase**. Ask: does each request really need the result of the one before?

### Case 2: The same request, again and again

While just **sitting** on the job screen:
```
 GET /rest/v1/jobs?id=eq.42    200   180 ms
 GET /rest/v1/jobs?id=eq.42    200   175 ms
 GET /rest/v1/jobs?id=eq.42    200   190 ms   ← every time anything rebuilds
```

**Cause A, the classic Flutter bug:** creating the `Future` **inside `build()`**.
```dart
// ❌ every rebuild creates a NEW future → a NEW request
FutureBuilder(
  future: jobRepo.fetch(42),
  builder: ...,
)
```
Lesson 4 said rebuilds are cheap. That's true, **unless** `build()` starts a network request.

**Cause B, the Riverpod version:** a family parameter that isn't equal to itself across rebuilds.
```dart
// ❌ JobFilter has no == → each build creates a "different" filter
//    → Riverpod sees a new family member → a brand-new fetch
final jobs = ref.watch(jobsProvider(JobFilter(status: 'open')));
```
Riverpod identifies each family member by its parameter, using `==`. A class without `==` is equal only to **the exact same object**, so a freshly created filter is a new provider every time. **Fix:** give the parameter value equality (`Equatable`) or pass simple values (a `String`, an `int`, a record).

> 🧠 **Shape:** **identical URLs repeating** while the user does nothing.

### Case 3: Over-fetching: a truck to deliver a letter

```
 GET /rest/v1/jobs?select=*     200   840 ms   2.1 MB   ← for a list showing 3 fields
```

The list shows **title, status, date**, but `select=*` downloads every column of every job. On weak Wi-Fi or mobile data, that's slow.

```dart
.from('jobs').select('id, title, status, created_at').range(0, 49)
```
```
 GET /rest/v1/jobs?select=id,title,status,created_at   200   95 ms   14 KB ✅
```

> 🧠 **Shape:** **large responses** for screens that show little. Compare the Size column with what's on screen.

### Case 4: N+1: one extra request per row

```
 GET /rest/v1/jobs?select=...          ← 1 request for the list
 GET /rest/v1/customers?id=eq.3        ← then 1 per row…
 GET /rest/v1/customers?id=eq.8
 GET /rest/v1/customers?id=eq.11
 ... one for every row
```

Each row widget fetches its own customer. 50 rows = 51 requests: "1 for the list, plus N for the rows."

**Fix:** fetch the names **with** the list (the embedded select from Case 1), or **all in one** request: `customers?id=in.(3,8,11,...)`.

> 🧠 **Shape:** a **burst** of near-identical URLs that differ only by an ID. It's the network version of [CPU Case 1](06-cpu-profiler.md#case-1-the-list-that-gets-slower-the-longer-it-is) (work per row).

### Network cheat sheet

| Shape | Problem | Fix |
|---|---|---|
| Staircase | Waterfall | Parallel requests / one joined query |
| Same URL repeating | Request created in `build()` / unequal family param | Move it into a provider / give the param `==` |
| Huge sizes, small screens | Over-fetching | Select only needed columns, paginate |
| Burst differing only by ID | N+1 | Fetch with the list, or one `in.(...)` request |

---

## Part B: App size

App size isn't about speed while the app runs. It's about whether people **install it at all**. A bigger download means more people who give up, especially on mobile data or with a nearly full phone.

### Measuring it

```bash
flutter build apk --analyze-size --target-platform android-arm64
# or: flutter build appbundle --analyze-size
# or: flutter build ios --analyze-size
```

This prints a summary and saves a `*-code-size-analysis_*.json` file. Open it in **DevTools → App Size** to get a **treemap**: boxes sized by how much space each part takes.

```
┌──────────────────────────────────────┬──────────────────┐
│                                      │  Dart code       │
│   assets/                            │  (your app +     │
│   ┌────────────────┬──────────┐      │   packages)      │
│   │ onboarding.mp4 │ lottie/  │      ├──────────────────┤
│   │       ❗       │          │      │ native libraries │
│   └────────────────┴──────────┘      │ (Flutter engine  │
│                                      │  + plugins)      │
└──────────────────────────────────────┴──────────────────┘
```

**Big boxes = big wins.** Start with the largest and ask "do we need this, in this form, in the download?"

### Case: "Why did the app grow from 18 MB to 31 MB?"

The App Size tab has a **Diff** mode: load the analysis files from the old and new builds and it shows what grew.

```
 Item                                Change
 ───────────────────────────────────────────
 assets/videos/onboarding.mp4        +9.2 MB   ← someone added a video
 lib/arm64-v8a/libsome_plugin.so     +3.1 MB   ← a new package brought native code
 assets/images/ (PNGs)               +0.9 MB
```

| What grew | Fix |
|---|---|
| **Big media** (videos, huge PNGs) | Compress, convert to WebP, or **download on demand** instead of bundling |
| **A package with native code** | Is the whole package needed for one small feature? Look for a lighter option |
| **Fonts** | Bundle only the weights you use |
| **Icons** | Release builds already **tree-shake** icon fonts (drop unused icons). Don't turn that off with `--no-tree-shake-icons` |

### Free wins for every release build

```bash
flutter build appbundle --obfuscate --split-debug-info=build/symbols
```

- **`appbundle`** instead of one big APK: the Play Store sends each phone only the code for **its** CPU type.
- **`--obfuscate`** renames classes and functions in the shipped code (smaller, harder to reverse-engineer).
- **`--split-debug-info`** moves debug symbols **out** of the app into a separate folder. **Keep that folder for every release.** Without it, crash reports from that build are unreadable. [Lesson 8](08-monitoring-in-production.md#why-you-need-the-symbol-files) explains why.

---

## ✏️ Quick check

1. The **same** `/estimates?job=42` request appears 6 times while you type a note on the job screen. What are the two most likely causes?
2. A screen makes 3 requests of 400 ms each, one after another. What's the best total if none depends on another? And if the third needs a field from the first?
3. You build with `--split-debug-info` and then **delete** the symbols folder because "it's not part of the app anyway." What goes wrong later?

[Answers](answers.md#lesson-7)
