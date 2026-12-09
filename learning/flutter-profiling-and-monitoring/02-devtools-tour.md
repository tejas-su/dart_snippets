# Lesson 2: A Tour of DevTools

**DevTools** is Flutter's built-in toolbox for looking inside a running app. Think of it as the dashboard of a car with the hood open.

---

## Opening it (in VS Code)

1. Plug in your phone and start the app in profile mode:
   ```bash
   flutter run --profile
   ```
   Or in VS Code: **Run → Run Without Debugging**, after setting `"flutterMode": "profile"` in your launch configuration.
2. Open DevTools: `Ctrl+Shift+P` → **"Flutter: Open DevTools"**.
   `flutter run` also prints a DevTools link in the terminal, which you can open in a browser.

---

## The tabs and what each is for

| Tab | Plain-English purpose | Lesson |
|---|---|---|
| **Flutter Inspector** | An X-ray of the widget tree on screen | Layout problems, "why is this widget here?" (best in debug mode) |
| **Performance** | A bar chart of every frame and how long it took | **Finding jank**: [Lesson 3](03-performance-tab.md) |
| **CPU Profiler** | Records which functions used the most time | [Lesson 6](06-cpu-profiler.md) |
| **Memory** | How much memory the app uses over time, plus heap snapshots | **Finding leaks**: [Lesson 5](05-memory.md) |
| **Network** | Every HTTP request: URL, time, size | [Lesson 7](07-network-and-app-size.md) |
| **Logging** | App logs and framework events in one stream | Seeing what happened, in order |
| **App Size** | What's taking up space in a built app | [Lesson 7](07-network-and-app-size.md) |
| **Debugger** | Breakpoints and stepping through code | Bugs, not performance (debug mode only) |

You don't need all of them at once. **Performance, CPU Profiler and Memory** matter most.

---

## Your first tool: the performance overlay

The simplest performance tool. It draws two live graphs **on top of your app**, right on the phone.

Turn it on from the DevTools **Performance** tab (the **Performance Overlay** button), or by pressing **`P`** in the terminal where `flutter run` is running.

```
┌──────────────────────────────┐
│ ▁▁▂▁▁▁▁█▁▁▁▁  ← top: Raster thread (GPU)
│ ▁▁▁▂▁▁▁▁▁█▁▁  ← bottom: UI thread (your Dart code)
│      ───      ← the 16 ms budget line
│                              │
│        (your app here)       │
└──────────────────────────────┘
```

How to read it:

- Each thin vertical bar is **one frame**. Taller means it took longer.
- Bars that stay **under the line** are good.
- A **red bar** is a frame that blew its budget, which means jank.
- **Which graph** turns red tells you which worker was slow: the UI thread (your code) or the raster thread (drawing). That one fact halves the list of possible causes.

---

## 🛠️ Hands-on

Try this on your own app with your phone connected:

1. `flutter run --profile` from the app's folder.
2. Press **`P`** to show the overlay.
3. Open a screen with a **long list** and scroll **fast**, up and down.
4. Open a screen with **images** or **animations**.

Write down:

- Did any bars go **red**?
- If so: on **which screen**, during **which action**, and was it the **top** or **bottom** graph?

Bring that to Lesson 3, which shows how to open one bad frame and see exactly what happened in it.
