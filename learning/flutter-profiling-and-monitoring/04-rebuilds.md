# Lesson 4: Rebuilds (Why One Tap Can Rebuild Half Your Screen)

---

## What is a rebuild?

A **rebuild** means Flutter calls a widget's `build()` method again to get a fresh description of what it should look like.

> **When a widget rebuilds, everything it creates in `build()` rebuilds too, all the way down.**

```
ChatScreen            ← rebuilds
 ├─ AppBar            ← rebuilds too
 ├─ MessageList       ← rebuilds too
 │   ├─ Message 1     ← rebuilds too
 │   ├─ Message 2     ← rebuilds too
 │   └─ ... 50 more   ← all rebuild too
 └─ InputBar          ← rebuilds too
```

## Rebuilds are not bad by themselves

Flutter is **designed** for rebuilding. One rebuild is usually very cheap. Don't try to prevent every rebuild. A rebuild becomes a problem only when **all three** of these are true:

```
  HOW OFTEN       ×    HOW MUCH          ×    HOW EXPENSIVE
(every keystroke,     (a big subtree,         (each build() does
 every animation       e.g. a whole           real work)
 frame)                message list)
```

Shrink **any one** of the three and the problem usually goes away.

And always measure before you fix. If a screen rebuilds very often but every frame is green, leave it, **but check on a cheap phone first**. Green on a flagship can be red on a four-year-old budget Android, and wasted work still costs battery and heat.

---

## What triggers a rebuild?

| Trigger | What rebuilds |
|---|---|
| `setState()` | That widget and everything below it |
| `ref.watch(someProvider)` | That widget, **whenever the provider's value changes**, even if you only use one small part of it |
| Parent rebuilds | The child, unless the child is `const` |
| `MediaQuery.of(context)`, `Theme.of(context)` | The widget, when screen size, keyboard or theme changes |

The second row catches most Riverpod developers.

---

## Example: typing makes the chat stutter

> Bug report: *"When I type in a chat, the keyboard feels laggy."*

```dart
// ❌ BEFORE
class ChatScreen extends ConsumerWidget {
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    // Watches the WHOLE chat state: messages, draft text, isSending...
    final chat = ref.watch(chatControllerProvider);

    return Column(
      children: [
        Expanded(child: MessageList(messages: chat.messages)),
        InputBar(draft: chat.draftText),
      ],
    );
  }
}
```

1. The user types "h".
2. `draftText` changes, so the chat state changes.
3. `ChatScreen` watches the **whole** state, so it rebuilds.
4. `MessageList` and every message bubble rebuild with it, **on every keystroke**.

Often (every keystroke) × a lot (the whole list) × expensive (bubbles with avatars and formatting) = jank.

### Fix 1: watch only what you need, with `select`

```dart
// Only rebuild when the messages list itself changes
final messages = ref.watch(
  chatControllerProvider.select((chat) => chat.messages),
);
```

`select` means: *"only rebuild me if **this part** of the state changes."* Typing changes `draftText`, not `messages`.

### Fix 2: push the watch down to where it's used

```dart
// ✅ AFTER
class ChatScreen extends StatelessWidget {
  const ChatScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const Column(
      children: [
        Expanded(child: MessageList()), // watches messages itself
        InputBar(),                     // watches draftText itself
      ],
    );
  }
}

class InputBar extends ConsumerWidget {
  const InputBar({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final draft = ref.watch(
      chatControllerProvider.select((chat) => chat.draftText),
    );
    return TextField(/* ... */);
  }
}
```

Now typing rebuilds **only `InputBar`**.

> 💡 **Rule of thumb:** put `ref.watch` as **low** in the tree as you can, close to the widget that actually shows the data.

### Fix 3: `const` constructors

A `const` widget is created **once, at compile time**. On every rebuild, Flutter is handed the **identical object** as last time, recognises it, and skips that widget and everything under it without calling `build()`. That's why the linter keeps suggesting `const`: it's a free win.

> Lesson 6 has a follow-up to this example: even with perfect `select`s, typing can still be slow if the state's **equality check** is expensive. See [CPU Case 2](06-cpu-profiler.md#case-2-typing-is-slow-and-its-not-the-rebuilds).

---

## How to see rebuilds

| Tool | How | When |
|---|---|---|
| **Rebuild stats** (DevTools → Performance) | Turn on **Track widget builds**, use the app, read the counts per widget | Finding which widget rebuilds far too often |
| **`debugPrintRebuildDirtyWidgets = true`** | Set it in `main()` in a debug build; each rebuild prints to the console | Quick check: "does typing rebuild the list?" |
| **The flame chart** ([Lesson 3](03-performance-tab.md)) | The same widget name repeated many times in one frame | Confirming the cost in profile mode |

A practical test: type five letters into the chat box and check whether the message bubble widget was built five times per message. If it was, you've found it.

---

## Rebuild vs repaint (a short preview)

- **Rebuild:** `build()` runs again (UI thread).
- **Repaint:** the pixels are redrawn.

Even without a rebuild, one animating widget (a spinner, say) can force the **area around it** to repaint every frame. Wrapping it in a `RepaintBoundary` keeps the repainting contained. You'll rarely need it, but now you know the word.

---

## ✏️ Quick check

1. A widget does `ref.watch(userProvider)` but only displays `user.name`. The user's `lastSeenAt` updates every 30 seconds. What happens, and how do you fix it in one line?
2. A screen rebuilds 200 times a second during an animation, but every frame is green. Should you fix it?
3. Why does adding `const` in front of a widget make rebuilds cheaper?

[Answers](answers.md#lesson-4)
