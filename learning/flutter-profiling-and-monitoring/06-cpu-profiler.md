# Lesson 6: The CPU Profiler ("Which Function Is Slow?")

The Performance tab ([Lesson 3](03-performance-tab.md)) answers *"which **frame** was slow, and was it build, layout or paint?"* The CPU Profiler goes one level deeper: *"which **function** used up the time?"*

---

## Part 1: The basics

### How it works: sampling

The profiler **doesn't** time every function. It's like a photographer taking a picture of your app **thousands of times per second**, each time noting *"which function is running right now?"*

```
Sample 1: loadJobs → parseJobs → jsonDecode
Sample 2: loadJobs → parseJobs → jsonDecode
Sample 3: loadJobs → parseJobs → Job.fromJson
Sample 4: loadJobs → parseJobs → jsonDecode
...
```

If `jsonDecode` appears in **half** the pictures, it used about **half** the time.

### Recording

1. Profile mode, real device. DevTools → **CPU Profiler**.
2. Press **Record**.
3. Do the slow thing (open the screen, tap the button).
4. Press **Stop**.

Keep the recording **short and focused**: only the slow action, not a minute of clicking around.

### The key concept: self time vs total time

| | Meaning | Analogy |
|---|---|---|
| **Total time** | Time in this function **plus everything it called** | A manager's whole team's hours |
| **Self time** | Time in **this function's own code only** | The manager's own hours |

```
loadJobs             total: 800 ms   self:   2 ms   ← busy team, does little itself
 └─ parseJobs        total: 600 ms   self:  20 ms
     ├─ jsonDecode   total: 400 ms   self: 400 ms   ← doing the actual work
     └─ Job.fromJson total: 180 ms   self: 180 ms
 └─ formatDates      total: 198 ms   self: 198 ms
```

- **High total, low self** → not the culprit itself. It *calls* something slow. Look **inside** it.
- **High self** → **this is where the time actually goes.**

### The three views

| View | Reads as | Answers |
|---|---|---|
| **Bottom Up** | Functions sorted by **self time**, worst first | *"What's the single most expensive thing?"* ← **start here** |
| **Call Tree** | Top-down, like the tree above | *"How did we get there? Who called it?"* |
| **CPU Flame Chart** | Time on the x-axis, in order | *"What happened in what order?"* |

**Bottom Up** also **adds up repeated calls**: a 2 ms function called 50 times becomes one 100 ms row.

**Filters:** the profiler shows everything, including Flutter's and Dart's internals. Use the filter options to hide core libraries and native code so **your own code** stands out, then search for your app's package name.

**Compare counts.** If a function's **count** is a multiple of its caller's count, you learn how many times it runs **per call** before you even open the code: `build` × 600 and a constructor × 1,800 means 3 constructions per build.

---

## Part 2: The worked example: the screen that freezes on open

> *"When I open the Jobs list, the app freezes for almost a second."*

**Bottom Up:**

```
 Function                     Self time    Count
 ────────────────────────────────────────────────
 jsonDecode                    410 ms         1    ← #1
 DateFormat.<constructor>      170 ms     2,400    ← #2: 2,400 calls?!
 RegExp.<constructor>           65 ms     2,400    ← #3: same count
 Job.fromJson                   60 ms     1,200
```

### Problem 1: big JSON parsed on the UI thread

Dart runs your code on **one thread** (one "isolate"). While `jsonDecode` chews on a 3 MB response for 410 ms, **nothing else can happen**: no frames, no taps, no animation.

```dart
// ❌ blocks the UI thread
final jobs = parseJobs(responseBody);

// ✅ runs on a background isolate; the UI thread stays free
final jobs = await Isolate.run(() => parseJobs(responseBody));
```

⚠️ **Isolates aren't free.** The data is **copied** into the worker and the result copied back. For a small payload (say a 200-byte response), the copying and start-up cost more than the parsing and make things *slower*. A rough rule: it's worth it when the work takes **more than a frame (~16 ms)**. Measure before and after.

*(Architecturally, this parsing belongs in the data layer (the repository), never in a widget, so that's where the `Isolate.run` goes.)*

### Problem 2: the same object created 2,400 times

1,200 jobs × 2 dates = 2,400 `DateFormat`s:

```dart
// ❌ a new formatter for every date
String label(DateTime d) => DateFormat('dd MMM yyyy').format(d);

// ✅ create once, reuse
final _jobDateFormat = DateFormat('dd MMM yyyy');
String label(DateTime d) => _jobDateFormat.format(d);
```

Creating a `DateFormat` **parses the pattern**, which is expensive. Using one is cheap.

### Problem 3: the same pattern again

```dart
// ❌ compiles the regular expression on every call
bool isVin(String s) => RegExp(r'^[A-HJ-NPR-Z0-9]{17}$').hasMatch(s);

// ✅ compile once
final _vinPattern = RegExp(r'^[A-HJ-NPR-Z0-9]{17}$');
bool isVin(String s) => _vinPattern.hasMatch(s);
```

> 🧠 A **constructor** with a count in the thousands → look for an object that could be **created once and reused**. Formatters (`DateFormat`, `NumberFormat`), regexes and text styles are the usual suspects.

### Re-measure

```
 Before: ~800 ms freeze on open
 After:  ~30 ms on the UI thread (JSON parsed in the background)
```

---

## Part 3: Detective cases

Real cases are rarely "one function with a big self time." Often the top function is **framework code you didn't write**, or the profiler shows **nothing** while the app is clearly slow.

### Case 1: The list that gets slower the longer it is

**Symptom:** the parts inventory scrolls smoothly with 50 parts and badly with 2,000.

**Bottom Up** (3 seconds of scrolling):
```
 Function                       Self time     Count
 ─────────────────────────────────────────────────────
 _GrowableList.indexOf            820 ms        310
 Iterable.where (closure)         290 ms    620,000   ← !!
 PartRow.build                     12 ms        310
```

`PartRow.build` is cheap. But the `where` closure ran 620,000 times for 310 rows, about **2,000 per row**. Every row scans the **whole list**.

```dart
itemBuilder: (context, i) {
  final part = parts[i];
  final position = parts.indexOf(part);                    // scans the list
  final lowStock = parts.where((p) => p.qty < 5).length;   // scans the list
  return PartRow(part: part, index: position);
}
```

**Diagnosis:** each row does work proportional to the **whole list**: **quadratic** (O(n²)) work. Fine with 50 items in testing, terrible with real data.

```
 items      work per scroll
 ─────      ───────────────
    50              2,500    ← "works on my machine"
 2,000          4,000,000    ← a real customer's data
```

**Fix:** compute it **once**, in the notifier, when the data changes.
```dart
// In the notifier:
final lowStockCount = parts.where((p) => p.qty < 5).length;   // once
state = PartsState(parts: parts, lowStockCount: lowStockCount);

// In the widget:
itemBuilder: (context, i) => PartRow(part: state.parts[i], index: i), // i IS the index
```

> 🧠 **Signature:** `where`, `indexOf`, `contains`, `firstWhere` with a **count that's a multiple of the list length**. Always test with realistic data sizes.

### Case 2: Typing is slow, and it's not the rebuilds

**Symptom:** typing in a long chat lags. [Lesson 4](04-rebuilds.md) is already applied (`select`, watches pushed down), and rebuild stats look clean.

**Bottom Up** (typing 10 characters):
```
 Function                           Self time      Count
 ───────────────────────────────────────────────────────
 Equatable.==  (+ props helpers)      380 ms     24,000
 ChatMessage.props                     95 ms     24,000
 ChatState.copyWith                     1 ms         10
```

10 keystrokes → 10 `copyWith`s, as expected. But 24,000 equality checks? **Call Tree:**
```
ChatNotifier.updateDraft
 └─ (Riverpod: "did the state change? should I notify?")
     └─ ChatState.==                       ← Riverpod compares old vs new with ==
         └─ compares props: [messages, draft, isSending]
             └─ messages: List of 2,400 ChatMessages
                 └─ ChatMessage.== × 2,400 per keystroke
```

```dart
class ChatState extends Equatable {
  final List<ChatMessage> messages;   // 2,400 items
  final String draft;
  final bool isSending;

  @override
  List<Object?> get props => [messages, draft, isSending];
}
```

**Diagnosis:** `Equatable` compares lists **element by element**. Riverpod uses `==` to decide whether to notify listeners, and `select` uses `==` on what it selected. So each keystroke compares the 2,400-message list item by item, **even though only `draft` changed**. The rebuilds are fine; the **comparison before the rebuild** is the expensive part.

**Fix:** separate fast-changing state from big, slow-changing state.
```dart
// Messages: their own provider. Changes when a message arrives.
@riverpod
class ChatMessages extends _$ChatMessages { ... }

// Draft: its own small provider. Changes every keystroke, cheap to compare.
@riverpod
class ChatDraft extends _$ChatDraft {
  @override
  String build() => '';
  void update(String text) => state = text;
}
```

> 🧠 **Signature:** `==` / `props` / `hashCode` with **huge counts**. Equality runs **every time state changes**, and costs as much as the data in `props`. Using `equatable` is fine, but big lists in `props` make every comparison expensive.

### Case 3: The culprit is Flutter's code, but the cause is yours

**Symptom:** the message list stutters on scroll, only in threads with long messages.

**Bottom Up:**
```
 Function                                   Self time    Count
 ─────────────────────────────────────────────────────────────
 Paragraph.layout  (native text layout)       410 ms      1,860
 RenderParagraph.computeMaxIntrinsicHeight    —   total 290 ms
 RenderParagraph.performLayout                —   total 140 ms
```

The top function is Flutter's text layout. You can't change Flutter, so it looks like a dead end. The clue is **`computeMaxIntrinsicHeight`**: "intrinsic" means Flutter is measuring the text **twice**, once to ask "how big *would* you be?" and once for real. **Call Tree**, walking up to the first widget that's yours:

```
RenderIntrinsicHeight.performLayout          ← your widget
 └─ RenderFlex.computeMaxIntrinsicHeight
     └─ RenderParagraph.computeMaxIntrinsicHeight
         └─ Paragraph.layout   (pass 1: "how tall would you be?")
 └─ RenderFlex.performLayout
     └─ RenderParagraph.performLayout
         └─ Paragraph.layout   (pass 2: the real layout)
```

```dart
// A bubble with a coloured stripe that matches the text height
IntrinsicHeight(
  child: Row(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Container(width: 3, color: accent),   // the stripe
      Expanded(child: Text(message.body)),  // long text, laid out TWICE
    ],
  ),
)
```

**Fix:** the same look without the extra measuring pass.
```dart
Container(
  decoration: BoxDecoration(
    border: Border(left: BorderSide(color: accent, width: 3)),
  ),
  padding: const EdgeInsets.only(left: 8),
  child: Text(message.body),
)
```

> 🧠 **Signature:** framework functions at the top of Bottom Up. **Don't stop there.** Switch to Call Tree and walk **up** to the first widget that's yours. Common culprits: `IntrinsicHeight` / `IntrinsicWidth` (Flutter's docs warn they're expensive), `Opacity` on big subtrees, `shrinkWrap: true` on long lists.

### Case 4: The cost hidden in a log line

**Symptom:** the inbox is slightly janky; frames are borderline (14–20 ms).

**Bottom Up:**
```
 Function                       Self time     Count
 ──────────────────────────────────────────────────
 ChatThread.toString              140 ms      3,600
 StringBuffer.write                85 ms     18,000
 _StringBase._interpolate          60 ms      3,600
```

Nothing on screen shows a thread as a string. **Call Tree:**
```
ChatInboxNotifier._onUpdate
 └─ log.debug('inbox updated: $threads')   ← converts ALL threads to text
     └─ List.toString
         └─ ChatThread.toString × 300 per update
```

**Diagnosis:** the `$threads` interpolation builds a giant string **before** the logger decides whether debug logging is on. The line may be discarded, but the string has **already been built**. It's also a privacy problem: logging whole threads can put **personal data** in logs.

**Fix:** log something **small** with **no personal data**.
```dart
log.debug('inbox updated: ${threads.length} threads');
```

> 🧠 **Signature:** `toString`, `StringBuffer`, `_interpolate` or `jsonEncode` with high counts in code that's meant to be invisible. Logging, analytics and debug helpers run in the hot path too.

### Case 5: The profiler says "nothing's happening," but the app is slow

**Symptom:** 4 seconds from launch to the first screen.

**CPU profile of startup:**
```
 Function                     Self time
 ──────────────────────────────────────
 (idle)                        3,620 ms    ← ???
 main                              4 ms
 SupabaseClient.<init>            38 ms
 Firebase.initializeApp           41 ms
```

The CPU was **doing nothing** for 3.6 seconds.

> **The most important lesson in this file:** the CPU Profiler only measures time the CPU is **working**. When the app is **waiting** (for the network, disk, database or a platform channel), the CPU is idle and the profiler shows nothing useful.

```dart
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Firebase.initializeApp();           // waits
  await Supabase.initialize(...);           // waits
  await RemoteConfig.fetchAndActivate();    // waits (network!)
  await loadUserPreferences();              // waits
  await warmUpImageCache();                 // waits
  runApp(const App());                      // finally
}
```

**Diagnosis:** five waits **in a row**, though most don't depend on each other, and some aren't needed for the first screen at all.

**Fix:** run independent work **in parallel**; **defer** what isn't needed yet.
```dart
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Needed before the first screen, and independent → together
  await Future.wait([
    Firebase.initializeApp(),
    Supabase.initialize(...),
    loadUserPreferences(),
  ]);                                       // as long as the slowest one

  runApp(const App());

  // Not needed for the first frame → after it's on screen
  unawaited(RemoteConfig.fetchAndActivate());
  unawaited(warmUpImageCache());
}
```

**Tools for waiting time:** the Performance tab's timeline (gaps between work), the **Network** tab ([Lesson 7](07-network-and-app-size.md)), or temporary `Stopwatch` timers around each `await`. In production, this is what **performance traces** measure ([Lesson 8](08-monitoring-in-production.md)).

> 🧠 **Signature:** lots of **idle** time while the app feels slow. **It's waiting, not working.**

### Case 6 (your turn): the estimates screen

**Symptom:** the job estimates screen takes ~1.5 s to open. Profile mode, real device.

```
 Function                         Self time     Count
 ────────────────────────────────────────────────────
 (idle)                             900 ms
 NumberFormat.<constructor>         210 ms      1,800
 _GrowableList.firstWhere           240 ms      1,800
 EstimateLine.build                  14 ms        600
```

**Call Tree** for `firstWhere`:
```
EstimateLine.build
 └─ _findTaxRate(line.taxCode)
     └─ taxRates.firstWhere((r) => r.code == code)   ← taxRates has 1,200 entries
```

1. There are **three** separate problems. Name them. (One isn't a CPU problem.)
2. `EstimateLine.build` has a count of 600, but `NumberFormat`'s constructor has 1,800. What does that tell you?
3. How would you make the tax-rate lookup fast?

[Answer](answers.md#case-6-the-estimates-screen)

---

## Cheat sheet: what Bottom Up shows → what's likely wrong

| What you see | Likely cause | Where |
|---|---|---|
| One function with a huge **self time** | Heavy work on the UI thread → reuse, cache or `Isolate.run` | Part 2 |
| A **constructor** with a huge count | Creating formatters/regexes repeatedly → create once | Part 2 |
| `where` / `indexOf` / `contains`, count = rows × list size | Quadratic work per item → precompute in the notifier | Case 1 |
| `==` / `props` / `hashCode` with a huge count | Big data in equality comparisons → split the state | Case 2 |
| **Framework** functions at the top (layout, text, paint) | One of your widgets asking too much → Call Tree, walk up | Case 3 |
| `toString` / `StringBuffer` / interpolation | Log or debug strings in a hot path → log small | Case 4 |
| Mostly **idle** while the app is slow | **Waiting**, not working → parallelise, defer, check the network | Case 5 |

---

## ✏️ Quick check

1. In Bottom Up, `ChatRepository.loadAll` has **total 500 ms, self 2 ms**. Is it the culprit? What do you do next?
2. A teammate wraps **every** `jsonDecode` in the app in `Isolate.run`, including ones parsing a 200-byte response. Good idea?
3. `NumberFormat.<constructor>` is called **5,000 times** while scrolling a price list. What's probably happening, and what's the fix?

[Answers](answers.md#lesson-6)
