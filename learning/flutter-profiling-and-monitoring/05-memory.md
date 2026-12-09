# Lesson 5: Memory and Memory Leaks

Jank is easy to notice because you *see* it. Memory problems are sneakier: the app works fine for ten minutes, then gets slower and slower, and eventually the phone's OS **kills it**. To the user that looks like a random crash.

---

## Part 1: The basics

### How Dart cleans up memory

Every object you create takes up memory. You never free memory yourself: Dart's **garbage collector (GC)** does it, following one rule:

> **If nothing points to an object anymore, it's garbage, and it gets thrown away.**

```
   ChatScreen ──► messages list ──► Message, Message, Message
       │
   (user leaves the screen; nothing points to ChatScreen anymore)
       ▼
   GC: "unreachable" → all of it gets freed ✅
```

### What's a leak?

A **memory leak** happens when something you're **finished with** is still **pointed to** by something that lives longer. The GC sees the pointer, assumes you still need it, and keeps it.

```
   Long-lived thing (a stream, a timer, a global service)
         │
         └──► still holds a callback ──► your old ChatScreen
                                              └─► its messages
                                              └─► its images
   GC: "something still points at it, so keep it" ❌
```

Do that every time a user opens and closes a screen, and memory grows and **never comes back down**.

### The classic Flutter leaks

Almost every Flutter leak is the same mistake: **you started something and never stopped it.**

| You created... | You must... | Where |
|---|---|---|
| `AnimationController`, `TextEditingController`, `ScrollController`, `FocusNode` | `.dispose()` | `dispose()` |
| `stream.listen(...)` → `StreamSubscription` | `.cancel()` | `dispose()` / `ref.onDispose` |
| `Timer` / `Timer.periodic` | `.cancel()` | `dispose()` / `ref.onDispose` |
| `something.addListener(fn)` | `something.removeListener(fn)` | `dispose()` |

Memory aid: **every "start" needs a matching "stop."**

### Example: the chat screen that never really leaves

```dart
// ❌ BEFORE
class _ChatScreenState extends State<ChatScreen> {
  final _textController = TextEditingController();

  @override
  void initState() {
    super.initState();
    // A stream that lives for the whole app session...
    typingEvents.listen((event) {
      setState(() => _whoIsTyping = event.userName);
    });
  }

  // ...and no dispose() at all.
}
```

Two leaks:

1. The `listen` callback calls `setState`, so it **points back at this State**. The stream lives forever, so this State, and everything it holds, lives forever too.
2. `_textController` is never disposed.

Open and close the chat 20 times and you have 20 dead chat screens in memory, all still receiving typing events. You'll often see *"setState() called after dispose()"* in the logs as well, which is a strong hint that something is leaking.

```dart
// ✅ AFTER
class _ChatScreenState extends State<ChatScreen> {
  final _textController = TextEditingController();
  late final StreamSubscription<TypingEvent> _typingSub;

  @override
  void initState() {
    super.initState();
    _typingSub = typingEvents.listen((event) {
      setState(() => _whoIsTyping = event.userName);
    });
  }

  @override
  void dispose() {
    _typingSub.cancel();       // stop listening
    _textController.dispose(); // release the controller
    super.dispose();           // always last
  }
}
```

### The same idea in Riverpod

A notifier has no `dispose()` method. Register the cleanup with **`ref.onDispose`**, right where you start the thing:

```dart
@riverpod
class ChatTyping extends _$ChatTyping {
  @override
  String? build() {
    final sub = ref.watch(typingEventsProvider).listen((event) {
      state = event.userName;
    });
    ref.onDispose(sub.cancel); // start and stop, side by side ✅
    return null;
  }
}
```

That's also why **`autoDispose` is the right default** for providers. An auto-disposing provider is destroyed when no screen uses it, and its `onDispose` cleanup runs. A `keepAlive` provider is never destroyed, so whatever it holds stays for the whole session. That's right for app-wide services, and a leak for screen data.

If a notifier starts a `Timer.periodic` and never cancels it, opening and leaving the screen ten times leaves **ten timers firing at once**, forever: memory climbs step by step, the network is hit ten times as often, and each timer is trying to update a notifier that no longer exists (in Riverpod 3 that throws an error about using a disposed `Ref`, so the logs fill with errors too).

---

## Part 2: Finding leaks with the Memory tab

### Reading the memory chart

```
 MB                                       MB
    │    ╱╲    ╱╲    ╱╲    ╱╲                │                 ╱╲╱
    │   ╱  ╲  ╱  ╲  ╱  ╲  ╱  ╲               │           ╱╲╱╲╱
    │  ╱    ╲╱    ╲╱    ╲╱    ╲              │     ╱╲╱╲╱
    │ ╱                                       │ ╱╲╱
    └────────────────── time                  └────────────────── time
     ✅ HEALTHY: "sawtooth"                    ❌ LEAK: "staircase"
     goes up, GC runs, drops back              every drop lands higher
```

Memory going up is **normal**. What matters is whether it **comes back down to the same level** after the GC runs. A sawtooth that always returns to the same floor isn't leaking, though it's still fair to ask whether that floor is too high for the app (usually because of images; see Part 4).

### The open-close test (the main technique)

1. Run in **profile mode**. Go to the **Memory** tab.
2. Go to a home screen. Press the **GC** button to force cleanup. Take a **heap snapshot**.
3. **Open and close** the suspect screen **N times** (5 or 10).
4. Back on the home screen, press **GC** again. Take a second snapshot.
5. **Diff** the two snapshots and search for your screen's class name.

```
 Class                 Instances (diff)
 ──────────────────────────────────────
 _ChatScreenState            +5   ❌  ← should be 0
 TextEditingController       +5   ❌
 _ChatThreadRowState          0   ✅
```

You opened it 5 times and closed it 5 times, yet 5 copies are still alive. **That's your leak.**

> 💡 **Why 5 or 10 times and not once?** Flutter sometimes keeps the *last* screen around briefly for its own reasons. If the diff shows **+1** after 5 visits, it's ambiguous: repeat with 10 visits. Still +1 → not a leak (the framework is holding one copy). **+10** → a leak. A count that **matches N** is proof.

### Two concepts you need for real cases

**Shallow size vs retained size**

```
   List<ChatMessage>          shallow: 32 bytes   (just the list itself)
    ├─ ChatMessage            retained: 40 MB     (the list + everything
    ├─ ChatMessage                                 ONLY it keeps alive)
    └─ ... 10,000 more
```

- **Shallow size:** the object by itself. Usually tiny.
- **Retained size:** how much memory would be **freed if this object disappeared**.

When hunting leaks, **sort by retained size**. A 32-byte object can be holding 40 MB hostage.

**Reading a retaining path**

A retaining path is the **chain of pointers** from a **root** (something that's always alive) down to your leaked object. In DevTools, select a class in the snapshot to see the paths keeping its instances alive. Read it **from the root down**, like following a rope to see who's holding it:

```
Root (always alive: static fields, the isolate, running timers, open streams)
  └─► something
        └─► something
              └─► YOUR LEAKED OBJECT
```

**The bug is almost always the first link that shouldn't be there.**

*(The paths in the cases below are simplified. Real DevTools output has more entries in between, but the shape is the same.)*

---

## Part 3: Detective cases

### Case 1: "I *did* remove the listener!"

**Symptom:** the job details screen leaks, but the developer insists they cleaned up.

```dart
class _JobDetailsState extends State<JobDetails> {
  @override
  void initState() {
    super.initState();
    ConnectivityMonitor.instance.addListener(() => setState(() {}));
  }

  @override
  void dispose() {
    ConnectivityMonitor.instance.removeListener(() => setState(() {}));
    super.dispose();
  }
}
```

**Diff after 10 open/close cycles:**
```
 Class                   Instances   Retained
 ───────────────────────────────────────────
 _JobDetailsState            +10      8.2 MB  ❌
 Closure                     +10      8.2 MB  ❌
```

**Retaining path:**
```
Root
 └─► ConnectivityMonitor.instance        (static, so lives forever)
      └─► _listeners: List                (holds 10 items, not 0)
           └─► Closure                    (the () => setState(...))
                └─► _JobDetailsState      ❌
```

**Diagnosis:** the two `() => setState(() {})` lines look identical, but each one creates a **brand-new function object**. `removeListener` looks for that *exact* object, doesn't find it, and **silently does nothing**.

**Fix:** use **one** function and pass the same reference both times.

```dart
void _onConnectivityChanged() => setState(() {});

@override
void initState() {
  super.initState();
  ConnectivityMonitor.instance.addListener(_onConnectivityChanged);
}

@override
void dispose() {
  ConnectivityMonitor.instance.removeListener(_onConnectivityChanged);
  super.dispose();
}
```

> 🧠 "I wrote the cleanup code" ≠ "the cleanup works." The diff shows what's actually still alive.

### Case 2: The screen is gone, but its data isn't

**Symptom:** a user opens many chat threads during the day. By evening the app is using 600 MB.

```dart
@Riverpod(keepAlive: true)
Future<List<ChatMessage>> chatMessages(Ref ref, String threadId) async {
  return ref.watch(chatMessageRepositoryProvider).fetch(threadId);
}
```

**Diff after opening 10 different threads:**
```
 Class                   Instances   Retained
 ───────────────────────────────────────────
 _ChatScreenState              0          0    ✅ screens are fine
 ChatMessage              +4,800     96 MB    ❌
 ProviderElement             +10     96 MB    ❌
```

The screen count is **0**. Someone who checks only screen classes would say "no leak." But the **data** keeps growing.

**Retaining path:**
```
Root
 └─► ProviderContainer                         (lives the whole session)
      └─► chatMessagesProvider('thread-7')     (one per threadId)
           └─► AsyncData
                └─► List<ChatMessage>          ❌
```

**Diagnosis:** `keepAlive: true` with a **family parameter** (`threadId`) creates a **new provider for every thread**, and none of them is ever destroyed.

**Fix A (the sensible default):** auto-dispose.
```dart
@riverpod  // autoDispose: freed when no screen is watching
Future<List<ChatMessage>> chatMessages(Ref ref, String threadId) async { ... }
```

**Fix B:** keep it briefly as a cache, then let it go.
```dart
@riverpod
Future<List<ChatMessage>> chatMessages(Ref ref, String threadId) async {
  final link = ref.keepAlive();
  Timer? timer;
  // Nobody is watching anymore → start a 5-minute countdown
  ref.onCancel(() => timer = Timer(const Duration(minutes: 5), link.close));
  // Someone came back → cancel the countdown
  ref.onResume(() => timer?.cancel());
  ref.onDispose(() => timer?.cancel());

  return ref.watch(chatMessageRepositoryProvider).fetch(threadId);
}
```

> 🧠 Check **data classes** in the diff, not just screen classes. A leak doesn't have to involve a widget.

### Case 3: The cache that ate the phone

**Symptom:** memory grows steadily while the user plays voice notes. No screens are leaking.

```dart
class VoiceNoteCache {
  static final Map<String, Uint8List> _cache = {};

  static Future<Uint8List> load(String url) async {
    return _cache[url] ??= await _download(url);
  }
}
```

**Diff after playing 20 voice notes, sorted by retained size:**
```
 Class            Instances   Shallow     Retained
 ──────────────────────────────────────────────────
 _Map                    0      64 B       38 MB   ❌ ← tiny object, huge retained
 Uint8List             +20     38 MB       38 MB
```

The `_Map`'s instance count didn't change and its shallow size is 64 bytes. Sorting by instances or shallow size would skip right past it. **Retained size** exposes it.

**Retaining path:**
```
Root
 └─► VoiceNoteCache._cache          (static, so lives forever)
      └─► _Map (20 entries)
           └─► Uint8List            ❌
```

**Diagnosis:** nothing was "forgotten." The code **intentionally** keeps everything. But a cache with **no size limit** behaves exactly like a leak.

**Fix:** keep only the most recently used entries (an "LRU" cache, for Least Recently Used):
```dart
class VoiceNoteCache {
  static const _maxEntries = 10;
  static final _cache = <String, Uint8List>{}; // keeps insertion order

  static Future<Uint8List> load(String url) async {
    final hit = _cache.remove(url);
    if (hit != null) return _cache[url] = hit;     // move to "newest"

    final bytes = await _download(url);
    _cache[url] = bytes;
    if (_cache.length > _maxEntries) {
      _cache.remove(_cache.keys.first);            // evict the oldest
    }
    return bytes;
  }
}
```

> 🧠 Every cache needs an answer to *"when does something leave?"* If there's no answer, it's a leak with good intentions.

### Case 4: The false alarm

**Diff after going Jobs → Job → Jobs → Job... 5 times:**
```
 Class                   Instances
 ─────────────────────────────────
 _JobsListState               +5   ❌?
 _JobDetailsState             +5   ❌?
```

**Retaining path:**
```
Root
 └─► NavigatorState
      └─► _history (list of routes)        ← 11 routes deep
           └─► MaterialPageRoute
                └─► _JobDetailsState
```

**Diagnosis:** this path is **legitimate**. The Navigator holds these screens **on purpose**, because they're on the back stack. The app is `push`ing each time instead of going *back*, so the user would need to press Back ten times. It's **not a memory leak**, it's a **navigation bug**. With `go_router` this is often a `context.push(...)` that should be `context.go(...)`, or a missing `pop`.

> 🧠 The retaining path tells you **whether something is alive on purpose**. Read it before you "fix" anything.

### Case 5 (your turn): the voice-note player

After playing and closing 6 voice notes:

```
 Class                    Instances   Retained
 ─────────────────────────────────────────────
 _VoiceNotePlayerState         +6      14 MB
 _StreamSubscription           +6      14 MB
 AnimationController           +6     0.4 MB
```

```
Root
 └─► AudioPlayerService.instance            (static)
      └─► _positionController (broadcast StreamController)
           └─► _StreamSubscription
                └─► Closure
                     └─► _VoiceNotePlayerState
```

1. What's the **first wrong link** in the path?
2. What **two** things is this screen's `dispose()` probably missing? (Look at every line of the diff.)
3. Write the fixed `dispose()`.

[Answer](answers.md#case-5-the-voice-note-player)

---

## Part 4: Not a leak, but still too much memory: images

A 12-megapixel photo decoded at full size takes roughly **48 MB** of memory, **even if it's shown as a 48×48 avatar**.

```dart
// Decode it at the size you'll actually display it
Image.network(url, cacheWidth: 96)  // ~2x the display size for sharp screens
```

That's the same oversized-image problem from Lesson 3's raster bar: it costs memory *and* drawing time.

## Bonus: catching leaks in tests

`flutter_test` includes **leak tracking** (from the `leak_tracker` package). When it's enabled, a widget test **fails** if a controller or similar object was created and never disposed, so the mistake is caught before it reaches a phone.

---

## The detective's checklist

```
1. BASELINE     → home screen, press GC, snapshot #1
2. REPEAT       → do the suspect action N times (5 or 10)
3. SETTLE       → back to home, press GC, snapshot #2
4. DIFF         → look for counts that match N (+5, +10)
5. SORT         → by RETAINED size; tiny objects can hide big numbers
6. PATH         → read root ↓ leak; find the first link that shouldn't be there
7. DECIDE       → a bug (Cases 1–3) or alive on purpose (Case 4)?
8. FIX & REPEAT → the diff should now show +0
```

| Root at the top of the path | Usual cause |
|---|---|
| A **static** field / singleton | Listener never removed (Case 1), cache with no limit (Case 3) |
| **ProviderContainer** | `keepAlive` that should auto-dispose (Case 2) |
| A **Timer** | `Timer.periodic` never cancelled |
| A **StreamController** | `listen()` without `cancel()` (Case 5) |
| **NavigatorState** | Usually *not* a leak; check your navigation (Case 4) |

---

## ✏️ Quick check

1. The chart is a sawtooth: up to 300 MB, down to 150 MB, up to 300 MB, down to 150 MB. Leak or not? Why?
2. You run the open-close test 5 times and the diff shows `_JobDetailsScreenState: +1`. Leak or not? What do you do next?
3. A notifier starts a `Timer.periodic` that refreshes data every 10 seconds and never calls `ref.onDispose`. What happens after the user opens and leaves that screen 10 times?

[Answers](answers.md#lesson-5)
