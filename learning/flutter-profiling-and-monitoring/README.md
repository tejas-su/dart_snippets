# Flutter Profiling & Monitoring: A Beginner's Course

**Read this first.** It explains what the course covers, in what order to read it, and the few ideas that everything else builds on.

The course is for a developer who can build Flutter screens but has never opened DevTools on purpose, never read a heap snapshot, and isn't sure what "jank" means. Each lesson starts from zero, uses realistic app examples (Riverpod notifiers, `Either` failures, chat inboxes, job lists, estimates), and ends with a quick check. The answers are in the [answer key](answers.md).

> The examples are **teaching examples**. Class names like `ChatInboxScreen` or `EstimateNotifier` are made up, and the timings and sizes in the sample DevTools output are illustrative, not measurements of a real app.

---

## The one-paragraph version

**Profiling** is what you do at your desk, with DevTools, to find out **why** something is slow or uses too much memory. **Monitoring** is what the shipped app does on users' phones (crash reports, performance numbers, analytics) to tell you **that** something is wrong, and where. Monitoring finds the problem; profiling explains it; you fix it; monitoring confirms the fix worked.

---

## How to read it

Read the lessons in order. Each one uses ideas from the previous one.

| # | Lesson | You'll learn to answer |
|---|---|---|
| 1 | [The big picture](01-big-picture.md) | What are profiling and monitoring? How does Flutter draw a frame? Why must I use profile mode? |
| 2 | [A tour of DevTools](02-devtools-tour.md) | How do I open DevTools, what is each tab for, and how do I read the performance overlay? |
| 3 | [Finding a slow frame](03-performance-tab.md) | Which frame was slow, and was it my Dart code or the drawing? |
| 4 | [Rebuilds](04-rebuilds.md) | Why does one tap rebuild half the screen, and how do `select` and `const` help? |
| 5 | [Memory and memory leaks](05-memory.md) | Why does memory keep growing? How do I use snapshot diffs and retaining paths? (Includes five detective cases.) |
| 6 | [The CPU Profiler](06-cpu-profiler.md) | Which **function** is eating the time? Self time vs total time. (Includes six detective cases.) |
| 7 | [Network & app size](07-network-and-app-size.md) | Are my requests slow, repeated or too big? Why is the download so large? |
| 8 | [Monitoring in production](08-monitoring-in-production.md) | How do errors get from a user's phone to me? How do I read a crash report? What should (and shouldn't) be reported? |

Then keep two pages handy while you work: the [cheat sheet](cheat-sheet.md) (symptom → tool → usual cause) and the [answer key](answers.md).

**How long it takes:** each lesson is a 15–30 minute read. You'll learn far more if you do the hands-on step on a real phone than if you only read.

---

## Four ideas to carry through every lesson

### 1. The frame budget

The screen refreshes about 60 times a second, so Flutter has about **16 ms** to produce each frame (about 8 ms on a 120 Hz screen). Miss the budget and the old frame is shown again, and the user sees a stutter: **jank**. Almost every performance question comes back to "what used up the 16 ms?"

### 2. Measure in profile mode, on a real phone

```bash
flutter run --profile
```

Debug mode is **deliberately slow** (extra checks, no compiler optimisation), so performance numbers from debug mode mean nothing. Emulators and simulators don't represent real phones either. Profile on a real device, and when it matters, on a **cheap or old** one, because that's what many users carry.

### 3. Measure, change one thing, measure again

```
REPRODUCE → LOCATE → DIAGNOSE → FIX (one change) → RE-MEASURE
```

A fix isn't a fix until the second measurement says so. Changing three things at once means you never learn which one helped.

### 4. Good architecture and good performance usually point the same way

Over and over in this course, the performance fix is also the clean-architecture answer: no business logic in `build()` (the notifier is the ViewModel), `ref.watch` low in the tree, `autoDispose` by default, cleanup next to setup, no personal data in logs. When you're unsure how to fix something, ask "where does this logic really belong?" first.
