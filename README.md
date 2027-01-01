# Salty

**[Download the latest release](https://github.com/Duceowen/Salty/releases/latest/download/Salty.zip)**

Your Elite Dangerous chat, inside EDMC or in its own window. A plugin for [EDMC](https://github.com/EDCD/EDMarketConnector).

![Salty chat window](https://raw.githubusercontent.com/Duceowen/Salty/main/docs/popout.png)

*Made-up commanders.*

## Install

1. **[Download the zip](https://github.com/Duceowen/Salty/releases/latest/download/Salty.zip)** and open it.
2. In EDMC, go to **File > Settings > Plugins** and click **Open** to see your plugins folder.
3. Drag the `salty` folder from the zip into it. Updating? Do the same and let it replace the files.
4. Restart EDMC.

After that, Salty checks [Duceowen/Salty](https://github.com/Duceowen/Salty/releases/latest) when EDMC starts and offers a newer release. It asks before installing, and declining leaves the current files as they are. Your chat log and settings are kept.

Want everything at once? Get the **[EDMC Megapack](https://github.com/Duceowen/EDMC-Megapack)**: this plugin and four more in one download.

## What you get

- **Every message, sent and received**, in the EDMC window or a bigger pop-out
- **Pick your channels** and their colors: Local, System, Private, Wing, Squadron, Officer, NPC
- **A chat log** saved on your computer, so nothing is lost when you restart
- **Stays out of the way**: hides while you scan (DSS/FSS), and can let mouse clicks through on foot (Windows)
- **On-screen messages** if you have [Modern Overlay](https://github.com/SweetJonnySauce/EDMCModernOverlay)

## Using it

- **Click the chat** to open the pop-out. The sliders button opens the settings.
- **Hide from mouse** on the Salty row cycles Detect, Hidden and Off. It lets clicks pass through the pop-out on Windows.
- **Want more lines in the EDMC window?** Settings > **Grows to this many lines**, from 2 to 30.
- **Right-click the pop-out** to stop it catching the mouse.
- **Clear** only empties the window. **Clear Chat logs** in the settings deletes the saved file.

<details>
<summary><b>Settings window</b></summary>

![Salty settings](https://raw.githubusercontent.com/Duceowen/Salty/main/docs/settings.png)

On-screen message position (X, Y) is on Modern Overlay's 1280 x 960 canvas, not screen pixels.

</details>

<details>
<summary><b>Troubleshooting</b></summary>

- **Notifications appear on more than one monitor.** This means more than one
  Modern Overlay client is running at once, each drawing the same notification on
  its own monitor. It normally happens after EDMC has been force-closed/killed,
  which orphans the overlay client that EDMC had started. Fix it by closing EDMC
  normally, ending any leftover overlay clients, then restarting EDMC (or use
  Modern Overlay's own "Restart overlay" action). To find stray clients on Windows:

  ```powershell
  Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -like '*overlay_client.overlay_client*' } |
    Select-Object ProcessId, ParentProcessId
  ```

  There should be a single instance (one launcher process and its child). If there
  are extra pairs whose parent EDMC no longer exists, end those extra processes.
- **Notifications do not appear at all.** Make sure the Modern Overlay plugin is
  installed and running, and that "Show incoming messages on screen" is enabled in
  the Salty settings tab.
- **Pop-out goes behind the game on Linux.** A fullscreen game can cover it. On KDE Plasma 6, add a window rule for the pop-out and set **Layer** to **Overlay**. On other desktops, use windowed mode.

</details>

## What's new

### 1.4.1

- The Salty row in the EDMC window has a **Hide from mouse** control, like Beep Beep. Click it to cycle Detect, Hidden and Off

### 1.4.0

- Salty can offer a newer release when EDMC starts, and install it after you confirm
- Confirmation boxes and the colour picker now open in front of Salty's settings, the pop-out, and always-on-top windows

### 1.3.2

- Confirmation boxes and the colour picker now open in front of Salty's settings, the pop-out, and always-on-top windows

### 1.3.1

- Fixed Salty not loading next to an older Beep Beep ("cannot import name 'is_scanner_focus'")

### 1.3.0

- **New look** for the EDMC window, the pop-out and the settings window. It follows your EDMC theme
- **New setting: how many lines the chat box grows to**, from 2 to 30 (default 4). It is in Salty's settings window and in **File > Settings > Salty**
- Buttons in the EDMC window for the pop-out and the settings
- Easier to read: names are bold in their channel's colour, the time is small, and long messages are indented
- No more empty line under the newest message, and the box shrinks to one line while the pop-out is open

[Older changes](https://github.com/Duceowen/Salty/blob/main/CHANGELOG.md)

## Credits and license

Ported from **Observatory Communicator** by Vithigar ([Elite Observatory Core](https://github.com/Xjph/ObservatoryCore), MIT).

[MIT](LICENSE). The original copyright notice is kept.
