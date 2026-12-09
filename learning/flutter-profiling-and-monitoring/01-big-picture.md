# Lesson 1: The Big Picture

Before touching any tools, you need the mental model. Without it, the tools look like a wall of confusing charts.

---

## Two words that sound alike but aren't

| | **Profiling** | **Monitoring** |
|---|---|---|
| **Analogy** | A full check-up at the doctor's | A fitness tracker you wear every day |
| **When** | While you're developing | After the app ships, while real people use it |
| **Who's using the app** | You, on one device | Thousands of users on all kinds of phones |
| **Question it answers** | "*Why* is this screen slow?" | "*Is* anything slow or crashing out there, and where?" |
| **Tools** | Flutter DevTools | Crash reporting, performance traces, analytics, logs |

You need both. Monitoring tells you **that** a problem exists and **where** it is. Profiling tells you **why**, so you can fix it.

Monitoring has to be set up **before** a problem happens. If a user's app crashed yesterday in another city, you weren't there, and you can't recreate their exact conditions. Only tools already built into the shipped app could have recorded what happened.

---

## How Flutter draws your app

The screen refreshes about **60 times per second**. That's 60 **frames**. Each frame is one still picture, like a page of a flip-book.

```
1 second ÷ 60 frames = ~16 milliseconds per frame
```

That's the **budget**. Flutter has about 16 ms to get each frame ready. On a 120 Hz phone it's about 8 ms.

Each frame passes through **two workers** (threads):

```
┌──────────────────────────┐      ┌──────────────────────────┐
│  UI thread               │ ───► │  Raster thread           │
│  (YOUR Dart code)        │      │  (turns it into pixels   │
│  build → layout → paint  │      │   on the GPU)            │
└──────────────────────────┘      └──────────────────────────┘
```

- **UI thread:** runs your `build()` methods, works out sizes and positions (layout), and records what to draw.
- **Raster thread:** takes that recording and draws the actual pixels.

If either one takes longer than the budget, the frame is late. When it's time to refresh, the new frame isn't ready, so the screen shows the **old frame again**. That's a **dropped frame**. A few in a row feel like a stutter, which Flutter developers call **jank**.

A 25 ms frame on a 60 Hz screen misses one refresh. The user sees the picture freeze for a moment.

> 💡 Most of the jank *you* cause shows up on the **UI thread**: a `build()` that does too much, or widgets rebuilding far more often than they need to. Raster-thread problems usually come from heavy visual effects: blurs, shadows, `Opacity`, clipping and oversized images.

---

## The most important rule: profile in profile mode

Flutter runs your app in three modes:

| Mode | Command | What it's for |
|---|---|---|
| **Debug** | `flutter run` | Writing code. Hot reload works. It's **deliberately slow** because of extra checks. |
| **Profile** | `flutter run --profile` | **Measuring performance.** Close to release speed, with measuring tools still connected. |
| **Release** | `flutter run --release` | What users get. Fastest, with no tools attached. |

Beginners often see jank in debug mode and start "fixing" things that aren't broken. **Debug-mode performance numbers mean nothing.**

Also profile on a **real phone**, ideally a mid-range or older one. Emulators and simulators give misleading numbers, and profile mode isn't supported on them.

So when someone says *"the chat screen is laggy, I saw it in `flutter run`,"* the first two questions are: **was it profile mode, and on which device?**

---

## ✏️ Quick check

1. A teammate says *"the chat screen is laggy, I saw it in `flutter run`."* What do you ask them first?
2. With a 60 Hz screen, if building one frame takes 25 ms, what does the user see?
3. A user in another city says the app crashed yesterday. Is that a profiling problem or a monitoring problem? Why?

[Answers](answers.md#lesson-1)
