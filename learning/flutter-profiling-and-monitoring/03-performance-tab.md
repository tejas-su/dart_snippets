# Lesson 3: Finding a Slow Frame with the Performance Tab

The overlay tells you **that** frames are slow. The Performance tab tells you **what Flutter was doing** during a slow frame. This lesson follows one realistic example from start to finish.

---

## The scenario

> A user says: *"Scrolling the chat inbox stutters when I have lots of conversations."*

You run the app in **profile mode on a real phone**, open DevTools → **Performance**, and scroll the inbox.

---

## Step 1: Read the frames chart

At the top of the Performance tab is a bar chart with **one pair of bars per frame**:

```
 ms
 30 ┤        ▓▓    ▓▓          ▓▓
    │        ▓▓    ▓▓          ▓▓
 16 ┼ ─ ─ ─ ─▓▓─ ─ ▓▓─ ─ ─ ─ ─ ▓▓─ ─   ← budget line
    │ ░█ ░█  ▓▓█   ▓▓█  ░█ ░█  ▓▓█
  0 └─────────────────────────────────
      ░ = UI thread   █ = Raster thread   ▓ = red (janky)
```

- The **red frames** went over budget.
- In those frames the **UI bar** is tall (~30 ms) and the **raster bar** is short.
- Conclusion: **the problem is in our Dart code** (build/layout), not in drawing pixels.

---

## Step 2: Click a red frame and look inside

Click one red bar. Below the chart, **Timeline Events** shows what happened during that frame as a **flame chart**: blocks stacked under the work that called them, where **width = time taken**.

```
|──────────────────── Frame 412 (31 ms) ────────────────────|
|────────────── Build (26 ms) ──────────────|─Layout(4)─|P|
|──── ChatInboxScreen.build (25 ms) ────────|
|─ sort (9) ─|──── ListView (15 ms) ────────|
             |Row|Row|Row|Row|Row|Row|Row|...  ← 300 rows!
```

1. **Build** took 26 of the 31 ms. It's clearly the expensive step.
2. Inside it, `ChatInboxScreen.build` is the big block.
3. Inside that are two suspects:
   - a **sort** taking 9 ms, **inside `build()`**
   - a **ListView building 300 rows**, though only about 10 fit on screen

> 💡 **Reading a flame chart:** find the **widest** block, then go **down** into it until the blocks become narrow. The last wide block is your culprit.
>
> **But watch out for repetition.** A 2 ms block that appears 50 times in one frame costs 100 ms in total, more than a single 12 ms block, even though no single copy of it *looks* wide. When the same name repeats, add the copies up. The CPU Profiler's **Bottom Up** view does that addition for you ([Lesson 6](06-cpu-profiler.md)).

**Seeing individual widgets:** in profile mode, widgets don't appear in the timeline by default. Turn them on with **Enhance Tracing → Track widget builds** (also **Track layouts** and **Track paints**). These add overhead of their own, so use them to *find* the problem, not to take exact measurements.

The **Frame Analysis** tab can also give hints automatically, such as "this frame spent most of its time in build."

---

## Step 3: Find it in the code

```dart
// ❌ BEFORE
@override
Widget build(BuildContext context, WidgetRef ref) {
  final threads = ref.watch(chatThreadsProvider);

  // Problem 1: sorting 300 items on EVERY rebuild
  final sorted = [...threads]
    ..sort((a, b) => b.lastMessageAt.compareTo(a.lastMessageAt));

  // Problem 2: ListView(children:) builds ALL 300 rows up front
  return ListView(
    children: sorted.map((t) => ChatThreadRow(thread: t)).toList(),
  );
}
```

```dart
// ✅ AFTER
@override
Widget build(BuildContext context, WidgetRef ref) {
  // Fix 1: the notifier (the ViewModel) hands us an already-sorted list.
  // Sorting happens once, when the data changes, not on every frame.
  final threads = ref.watch(sortedChatThreadsProvider);

  // Fix 2: .builder builds only the rows on screen (plus a small buffer)
  return ListView.builder(
    itemCount: threads.length,
    itemBuilder: (context, i) => ChatThreadRow(thread: threads[i]),
  );
}
```

`ListView.builder` is **lazy**: it builds only the rows visible on screen plus a small buffer, builds new ones as they scroll in, and throws away ones that scroll out. `ListView(children:)` builds every row immediately, including all the ones nobody can see yet.

Moving the sort out of `build()` is also simply good architecture: **no business logic in widgets; the notifier is the ViewModel.**

---

## Step 4: Measure again

```
 16 ┼ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─   ← budget line
    │ ░█ ░█ ░█ ░█ ░█ ░█ ░█ ░█ ░█ ░█
  0 └─────────────────────────────────
           no red frames ✅
```

**A fix isn't a fix until the measurement says so.** Sometimes what you changed wasn't the real cause, and only re-measuring shows that.

---

## The method

```
1. REPRODUCE  → profile mode, real device, do the slow action
2. LOCATE     → frames chart: red frames, UI bar or raster bar?
3. ZOOM IN    → click the frame, find the widest block, go down
4. FIX        → one change at a time
5. RE-MEASURE → same action, compare
```

## Common causes, by thread

| Tall **UI** bar → "what is my code **doing**?" | Tall **raster** bar → "what am I asking the GPU to **draw**?" |
|---|---|
| Heavy work in `build()` (sorting, parsing, formatting) | `Opacity`, `ClipPath`, blurs, `saveLayer` |
| `ListView(children:)` with many items | Large images decoded at full size |
| Too many widgets rebuilding ([Lesson 4](04-rebuilds.md)) | Many shadows or overlapping transparent layers |
| Big JSON parsing on the main thread | |

When the **raster** bar is tall and the UI bar is short, your `build()` code is already fast. Don't start there. A widget like `Opacity` is cheap to *build* and expensive to *draw*. Go straight to the expensive-to-draw widgets. For oversized images, set `debugInvertOversizedImages = true` in a debug build: any image decoded much larger than its display size shows with inverted colours.

---

## ✏️ Quick check

1. You click a red frame. The **raster bar is 28 ms** and the **UI bar is 5 ms**. Should you look at your `build()` methods first? What would you look for instead?
2. In the flame chart, one block is 2 ms but appears **50 times** in the frame; another is a single 12 ms block. Which do you look at first, and why might that not be obvious?
3. Why is `ListView.builder` faster than `ListView(children: ...)` for 300 items?

[Answers](answers.md#lesson-3)
