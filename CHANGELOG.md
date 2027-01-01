# Changelog

## 1.4.1

- The main EDMC row shows **Hide from mouse: Detect / Hidden / Off**. Clicking it cycles the same modes as the pop-out right-click menu. The choice lasts for the session; the on-foot Detect rule stays in Settings and EDMC's config.

## 1.4.0

- Built-in updater: on startup Salty checks GitHub for a newer release, shows the notes, and installs only if you confirm. The check runs off the UI thread. A failed check is silent. Chat logs and other user files are kept, and a failed install rolls back.
- Confirmation dialogs and the colour picker stay in front of the window that opened them, including Salty's settings window, the pop-out, and always-on-top windows from Salty or another plugin.

## 1.3.2

- Confirmation dialogs and the colour picker stay in front of the window that opened them, including Salty's settings window, the pop-out, and always-on-top windows from Salty or another plugin.

## 1.3.1

- Fixed Salty not loading next to an older Beep Beep ("cannot import name 'is_scanner_focus'")

## 1.3.0

- **New look** for the EDMC window, the pop-out and the settings window. It follows your EDMC theme
- **New setting: how many lines the chat box grows to**, from 2 to 30 (default 4). It is in Salty's settings window and in **File > Settings > Salty**
- Buttons in the EDMC window for the pop-out and the settings
- Easier to read: names are bold in their channel's colour, the time is small, and long messages are indented
- No more empty line under the newest message, and the box shrinks to one line while the pop-out is open

## 1.2.6

- Hide the chat pop-out during DSS (GuiFocus 9) and FSS (GuiFocus 10). Restores the previous position and stay-on-top state without taking focus. Settings checkbox, on by default
- Added an Auto Tag & Release workflow and a stable `Salty.zip` download link

## 1.2.5

- Shutdown and window-close fixes so EDMC can exit while Salty windows are open

## 1.2.4

- **Chat logging off the UI thread.** New lines for `SaltyChat.log` are
  queued and appended by a background writer, so a busy channel no longer
  opens the file on EDMC's window thread for every message. The log format
  is unchanged.
- **Nothing is lost on the way out.** EDMC's plugin stop and Python's exit
  both flush the queue, and Clear Chat flushes it before deleting the file so
  queued lines cannot bring the file back.

## 1.2.3

- **EDMC closes with the pop-out open.** Salty's pop-out, settings and
  confirmation windows are owned by EDMC's main window, so a graceful close
  (the window X, an external WM_CLOSE, or `taskkill` without `/F`) reaches
  EDMC. Closing one of those windows from its own title bar closes only that
  window.
- **Windows logoff, restart and shutdown.** Salty answers the session-end
  messages and asks EDMC to run its normal close, so the process exits with
  the session while a Salty window is open.
- **Nothing is grabbed or left modal.** Confirmation dialogs no longer grab
  the application, and no Salty window forces the keyboard focus. On the way
  out, Salty cancels its timers and destroys every window it opened.
  `SaltyChat.log` and the saved settings are left as they were; an open
  settings window still saves the choices it is showing.

## 1.2.2

- **Hide from mouse fix:** Detect mode only hides the pop-out while Elite
  Dangerous is running. Leaving the game on foot and reopening EDMC no longer
  leaves the pop-out click-through; Shutdown and MainMenu clear the state.

## 1.2.1

- **Stay on top on Linux:** Salty keeps reapplying the window manager's above
  flag while the pop-out is open. A focused fullscreen or borderless-fullscreen
  game still uses the window manager's fullscreen layer, so it can cover the
  pop-out. On KDE Plasma 6, add a window rule for the Salty pop-out and set
  **Layer** to **Overlay**. On other desktops, use windowed mode or Modern
  Overlay notifications.

## 1.2.0

- **Hide the pop-out from mouse** (Windows). While active, clicks pass through
  the pop-out window to whatever is underneath. **Hide the pop-out from mouse
  when on foot** in Settings starts off; while it is on, the pop-out becomes
  click-through whenever your commander is on foot. Right-click the chat and
  pick **Hide from mouse: Detect / Hidden / Off** to override for the session,
  and toggling the Settings checkbox returns it to Detect. While clicks pass
  through, the title bar reads **Salty (hidden from mouse)**.

## 1.1.1

- The main-window scrollbar thumb stays a full indicator when the log is at
  the bottom, instead of collapsing into a short dash.
- The main window shows the last 30 messages. The pop-out and `SaltyChat.log`
  keep the full history.
- Scrolling that main log to the top, when older messages exist, tells you to
  click the box to expand for more history.
- Private lines keep the **[Private]** tag and use a direction:
  `[Private] Name > Me:` incoming and `[Private] Me > Name:` outgoing.
  Other channels stay as they are.
- The hover tip closes when the chat box is clicked, including when that click
  opens the pop-out.
- The main window redraws its visible lines in one pass. Scrolling uses a
  cached flag to decide whether the history note should show.

## 1.1.0

- Private messages show **From:** on incoming lines and **To:** plus the
  recipient on outgoing lines. Both labels can be turned off in Settings.
  The local commander is logged as **Me**.
- The chat log file records who a private message is from and who it is to.
- **Options** on the pop-out opens Settings. **Clear Chat logs** and
  **Open Log Folder** are on that page. Clearing the pop-out chat still asks
  first.
- Channel colour pickers for Local, System, Private, Wing, Squadron and Officer.
  Modern Overlay uses the same colours, and wraps notification text at about
  36 characters without splitting words.
- The startup hint lasts 6 seconds, and a click during that time closes it and
  opens the pop-out. The main chat box uses the arrow cursor, has no border,
  and its scrollbar thumb is larger.

## 1.0.2

- **Hide Boxes.** Salty Settings has a Hide Boxes button under Show messages in.
  It removes the channel, Time, and Origin checkboxes from the pop-out window.
  The button then reads Show Boxes, and the choice is saved. The checkboxes in
  Settings stay available, so filters still apply.
- **Quality of life.** The pop-out can stay clear of the filter row while Clear,
  Pause Chat, Stay on top, and Opacity remain. Opening the pop-out again keeps
  the same view.

## 1.0.1

- Opacity slider for the pop-out window, and alignment fixes in Settings.
- Squadron Leaders channel label renamed to Officer.

## 1.0.0

- First release. Chat log, channel filters, pop-out window, stay-on-top,
  on-screen notifications, and chat logging.
