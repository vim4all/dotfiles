# dotfiles

My Linux workstation: **i3 + tmux + Claude Code + kitty**, with Obsidian for notes,
VimCommander for files and Tailscale to reach it all from the phone.
Catppuccin Mocha everywhere. Ubuntu 22.04 on a ThinkPad.

Managed with [GNU Stow](https://www.gnu.org/software/stow/). nvim is a git submodule
([Neovim_lua_config](https://github.com/vim4all/Neovim_lua_config)).

Same keys and look on the other two platforms:
[dotfiles-windows](https://github.com/vim4all/dotfiles-windows) (GlazeWM, Flow Launcher; terminal work in WSL with this repo) and
[dotfiles-macos](https://github.com/vim4all/dotfiles-macos) (AeroSpace; bash, tmux, nvim, kitty from this repo).
See [Three platforms](#three-platforms).

![Demo: pick a project, Claude edits the code, build, review and commit in a lazygit popup, then explore the project in VimCommander](docs/screenshots/demo.gif)

- [Quick start](#quick-start)
- [Screenshots](#screenshots)
- [How it fits together](#how-it-fits-together)
- [Workflows](#workflows): [start the day](#start-the-day) · [programming session](#a-programming-session) · [firmware](#firmware-build-flash-watch) · [several projects](#several-projects-at-once) · [reading code](#reading-code-without-claude) · [notes](#notes-and-ideas) · [away from the desk](#away-from-the-desk) · [end of day](#end-of-the-day) · [changing these dotfiles](#changing-these-dotfiles) · [when something is off](#when-something-is-off)
- [Cheat sheet](#cheat-sheet): [key rules](#key-rules) · [i3](#i3--alt) · [project picker](#project-picker) · [tmux](#tmux--ctrl-and-prefix-ctrla) · [dev workspaces](#dev-workspaces) · [key cheat sheet](#key-cheat-sheet) · [attention](#attention-flow) · [Claude](#claude-code) · [kitty](#kitty) · [VimCommander](#vimcommander) · [Obsidian](#obsidian) · [bash](#bash) · [git](#git) · [ssh](#ssh) · [nvim](#nvim--leader-space)
- [Managing the dotfiles](#managing-the-dotfiles): [nvim submodule](#nvim-submodule) · [three platforms](#three-platforms)
- [Packages](#packages)

---

## Quick start

```bash
git clone --recurse-submodules git@github.com:vim4all/dotfiles.git ~/dotfiles
cd ~/dotfiles
./install.sh --deps      # apt packages, kitty, tmux TPM, then link everything
```

Then open tmux and press `Ctrl+a I` to install the tmux plugins, and log into i3.

| Command | Does |
|---|---|
| `./install.sh` | (re)link every package into `$HOME` |
| `./install.sh i3 kitty` | link only these packages |
| `./install.sh --deps` | install dependencies first |
| `sudo system/setup.sh` | the `/etc` settings stow can't link: zram swap, battery limit, Docker and journal log caps, disk scheduler, keyboard, VNC closed to other networks, unused services off |
| `./sync.sh` | pull this repo and the Windows / macOS ones next to it, check their keys still match ([three platforms](#three-platforms)) |
| `tools/check.sh` | static checks (shell syntax, Python, JSON, shellcheck, gitleaks); CI runs the same on every push |
| `tools/test-i3.py` | press every i3 key in a headless X server, in both layouts, and test the jump keys; `check.sh` runs it where i3 and TigerVNC are installed |
| `tools/test-flow.py` | the same for [flow's card](#attention-flow), with pretend Claude sessions |

It also creates the [local files](#local-never-committed) that are not in this public repo.

`install.sh` never overwrites a real file: if one is in the way it lists it and stops.

---

## Screenshots

**Claude Code in a dev-claude session.** Claude makes the change and shows the diff. The status line
shows model, context, branch and usage limits.

![Claude Code editing src/pid.c with the diff panel open](docs/screenshots/claude-edit.png)

**VimCommander quick view** (`Ctrl+Q`, `zp` for plots): folder sunburst, CSV and LTspice plots,
STL and STEP models in 3D, firmware memory maps from a linker `.map` or ELF.

![VimCommander previews: sunburst, telemetry plot, 3D motor model, memory map](docs/screenshots/vimcommander-previews.png)

**The full layout** (`Alt+Shift+P`): nvim, a shell and Claude in one window, plus repl and git windows.

![dev-claude-full layout: nvim, shell and Claude](docs/screenshots/full-layout.png)

<sub>Recorded in a throwaway demo home with a made-up firmware project; Claude's answers are real.</sub>

---

## How it fits together

```mermaid
flowchart LR
    subgraph i3["🪟 i3 (Alt)"]
        P["Alt+P<br/>project picker"]
        O["Alt+O<br/>Obsidian overlay"]
        N["Alt+N<br/>quick capture"]
        C["Alt+C<br/>VimCommander"]
        T["Alt+Enter<br/>kitty"]
    end

    P -->|Enter| LITE
    P -->|Ctrl+R| LITE
    P -->|Ctrl+O| VC
    C --> VC

    subgraph tmux["🖥 tmux session (in kitty)"]
        LITE["dev-claude<br/>Claude ▸ shell"]
        POP["popups<br/>Ctrl+a g lazygit · o files · e vifm"]
        LITE -.-> POP
    end

    VC["📁 VimCommander"] -->|":dev / F9"| LITE
    VC -->|":obs"| OBS
    LITE -->|"Ctrl+a c"| VC
    O --> OBS["📓 Obsidian vault"]
    N -->|"99_Input/Inbox.md"| OBS
    LITE -->|"claude-notes"| OBS

    PHONE["📱 iPhone (ish)"] -.->|"Tailscale SSH<br/>tmux attach"| tmux
    PHONE -.->|":share via Tailscale"| VC
```

**A typical day:** `Alt+P` → pick a project → a tmux session opens with Claude on top
and a shell below. Git in a popup (`Ctrl+a g`), files in a popup (`Ctrl+a o`, `Ctrl+a e`) or in
VimCommander (`Ctrl+a c`). Ideas go to Obsidian with `Alt+N`. After a reboot,
tmux restores every session and Claude continues its last conversation.
Step by step: [Workflows](#workflows).

---

## Workflows

Step-by-step versions of the things done every day. The [cheat sheet](#cheat-sheet)
has every key; this section is about *when* to use which.

### Start the day

1. **Log in.** Nothing else to start: i3 reopens a terminal for every tmux session that was on
   screen, on the same workspace, and tmux has restored the sessions (Claude panes come back with
   `claude --continue`). Telegram and Discord open on `5: chat`.
2. **Answer the card.** It says where you were and what comes next in the last three things: `1`-`3` opens
   one, `4` is a free half hour ([attention](#attention-flow)).
3. **Glance at the i3 bar** (top left): `⚠ name` = a Claude session waits for an answer,
   `✓ name` = one finished. `Alt+U` (or a click) jumps there. `󰚇 3` = three captured thoughts wait in the
   Obsidian inbox (right click opens it).
4. **Pull other machines' changes** to these dotfiles when you worked elsewhere: `cd ~/dotfiles && ./sync.sh`.

### A programming session

The default is **dev-claude**: Claude on top (~75 %), a shell below. Use the full layout
(`Alt+Shift+P`) only when you want to edit in nvim yourself or need the repl/openocd windows.

| # | Step | Keys |
|---|---|---|
| 1 | Open the project: running sessions are on top, then the folders you use most, then the other projects | `Alt+P`, type, `Enter` (`Ctrl+R` = resume Claude's last conversation) |
| 2 | Tell Claude the task in the top pane | type in the Claude pane |
| 3 | Do something else while it works: a desktop notification + `⚠` in the i3 bar when it needs an answer, `✓` when it's done | `Alt+1` / `Alt+2` … |
| 4 | Build / test / flash in the shell pane — output stays visible, and Claude can read it | `Ctrl+a r`, pick `run_*.sh`; `Ctrl+a r` `Enter` reruns the last one |
| 5 | Feed an error back: select it with the mouse (that copies), click the Claude pane, paste — or just tell Claude to read the shell pane | select · `Ctrl+Shift+V` |
| 6 | Review and commit: stage hunks, write the message, push | `Ctrl+a g` (lazygit popup) |
| 7 | Look at a file yourself | `Ctrl+a o` (fuzzy pick → nvim) · `Ctrl+a e` (vifm) · `Ctrl+a c` (VimCommander) |
| 8 | Need a throwaway shell (no clutter in the session)? | `Ctrl+a t` (scratch popup; `Ctrl+a t` again hides it, it keeps running) |
| 9 | Long focus block | `Alt+Shift+F` **focus mode**: fullscreen, notifications held back, a Pomodoro starts; it ends by itself at the break (or `Alt+Shift+F` again). Just the timer: `Ctrl+a w` (or `pom start`, or click it in the i3 bar). The i3 bar shows the time left with a bar that fills up and turns green → yellow → red |
| 10 | Pulled away (a message, a question)? | Back to where you were: `Alt+Esc` (again: return) |
| 11 | Away for 20 minutes or more | nothing to do: the [card](#attention-flow) waits with where you were and what comes next |
| 12 | A note to yourself about this project | `Ctrl+a W`: one line, pinned in the tmux bar (`📌 …`), even after a reboot. Focus mode asks for it at the break |

Moving around inside the session: `Ctrl+H J K L` between panes, `Ctrl+a z` zooms one pane
(again to unzoom), `Ctrl+a Enter` scrolls back (`q` leaves).

**Copying:** selecting text copies it; `Alt+Shift+V` brings back anything copied earlier
(clipboard history), handy when one Claude answer needs several pieces from different places.

**Second Claude account** (e.g. the company one): `dev-claude 2 [DIR]`. The session is named
`<folder>_claude_a2`; log in once with `/login` in its Claude pane.

**Resume vs. fresh:** `Ctrl+R` in the picker (or `dev-claude -c`) continues the last conversation in that
folder; plain `Enter` starts a new one. Start fresh when the task changes — Claude stays sharper.

### Firmware: build, flash, watch

Put the project's commands into scripts at its root — `run_build.sh`, `run_flash.sh`,
`run_openocd.sh` … — and they are one key away for you *and* readable by Claude.

1. **ESP32:** the project has an `.envrc` with `use esp_idf` → `idf.py` is on `PATH` as soon as
   you (or Claude) `cd` in. New project: `echo 'use esp_idf' > .envrc && direnv allow`.
2. **Build / flash:** `Ctrl+a r` → pick the script. Next time `Ctrl+a r` `Enter`.
3. **Serial output:** `Ctrl+a S` → pick the port (`Enter` = 115200, `Ctrl+B` = other baud) → picocom
   in its own tmux window. `Ctrl+B Ctrl+X` quits. Unplugging the board keeps the last output on screen.
4. **Debug (STM32 / OpenOCD):** open the project with the full layout (`Alt+Shift+P`); if
   `run_openocd.sh` exists, window 4 runs the OpenOCD server. Breakpoints from nvim: `Space db`, `Space dc`.
5. **Big trees (Yocto):** `git config prompt.dirty false` inside the repo keeps the prompt fast.

### Several projects at once

- Each project is its own tmux session in its own terminal; the picker puts new ones on
  `2: dev` (main screen), then `1: dev`, then `3: ref` — two per workspace.
- Switch: `Alt+1` / `Alt+2` (workspace), `Alt+←/→` (window), or `Ctrl+a s` (all sessions by folder, inside tmux; `Ctrl+a s Enter` = the previous one).
- Opening a project that's already on screen focuses it instead of opening a second copy.
- Done with one: `Ctrl+a Ctrl+q` kills its session (or `Ctrl+K` in the picker).

### Reading code without Claude

| Want | Use |
|---|---|
| open one file by name | `Ctrl+a o` |
| search the whole project | `Ctrl+a o` → nvim → `Space fg` (live grep) |
| browse folders, previews (CSV plots, 3D models, `.map` files) | `Ctrl+a c` → VimCommander, `Ctrl+Q` quick view |
| quick tree walk in the terminal | `Ctrl+a e` (vifm) or `vifm` in the shell (cds to where you quit) |
| history of a file / who changed what | `Ctrl+a g` → lazygit |

### Notes and ideas

- **A thought mid-work:** `Alt+N` (in tmux, also over SSH: `Ctrl+a i`), type, `Enter` → appended to `99_Input/Inbox.md` with a timestamp. You stay where you were. The i3 bar counts what waits there (`󰚇 3`).
- **No break for a long time:** without a Pomodoro, the i3 bar shows `󰥔 35m` after 30 minutes of
  keyboard/mouse use with no 5-minute pause, and at 50 minutes (then every 20) a notification
  suggests a break. Click it to start a Pomodoro, right click if you just had a break.
- **Look something up in the vault:** `Alt+O` shows Obsidian over everything; `Alt+O` again hides it.
- **Sort the inbox:** `claude-notes` in any shell, then "sort my Inbox".

### Away from the desk

| From | How | What's different |
|---|---|---|
| another computer | VNC over Tailscale to `:1` (port 5901), TigerVNC fullscreen `Ctrl+Alt+Enter` | own i3 + gnome-terminal (no GPU there); same tmux sessions; tmux / nvim copies land on both screens |
| the phone (iSH) | `ssh` over Tailscale → the picker opens by itself | `Ctrl+a m` = menu with every tool; the Claude pane zooms itself to fit the small screen |

Over VNC the clipboard history (`Alt+Shift+V`) shows what was copied at the desk and in tmux/nvim,
not copies made in VNC-only apps.

Telegram and Firefox run once, on one screen. `hop telegram` (`tg`) or `hop firefox` (`ff`) moves
the app to the other screen: it quits it on one and starts it on the other, in a few seconds
(Firefox brings its windows and tabs back). `hop` alone shows where each app runs;
`hop ff desk` / `hop ff vnc` names the screen.

### End of the day

Nothing is required: sessions are saved every 5 minutes and come back after a reboot, and the
[card](#attention-flow) starts tomorrow from where you stopped. `flow` shows what the day was.
Optional: `Ctrl+a Ctrl+s` saves right now; `Ctrl+a Ctrl+q` closes sessions you won't need again so
tomorrow's picker and screen stay short; commit or stash work in lazygit (`Ctrl+a g`).

### Changing these dotfiles

1. Edit the file where it lives (`~/.config/i3/config`, `~/.tmux.conf` …) — it *is* the repo file.
2. Apply: i3 `Alt+Shift+C` · tmux `Ctrl+a R` · kitty `Ctrl+Shift+F5` · bash: new terminal.
3. Commit in `~/dotfiles` (`Ctrl+a g` there). The pre-commit hook blocks secrets and personal data.
4. Changed an `Alt` key? `./sync.sh` checks it still matches GlazeWM and AeroSpace.
5. Every few weeks: `keys stats -u` lists keys never pressed — drop them or learn them.

### When something is off

| Symptom | Fix |
|---|---|
| external monitors black after a reboot or (un)docking | `Alt+F7` (re-applies the layout) |
| keyboard back to plain `us` (Bluetooth reconnect) | `Super+Space` / ``Alt+` ``; for good: `sudo system/setup.sh` |
| paste gives old text | copy again — tmux/nvim copies reach both screens; `clip -o` shows what the clipboard holds |
| a notification is in the way | `Alt+Backspace` (`+Shift` brings it back) |
| the card is in the way | a number; if it is stuck `Alt+Shift+R` (restarts i3, windows stay); for good `flow set card off` |
| VNC: "connection refused" | connect to the Tailscale address, with Tailscale on at both ends; other networks are closed (`sudo systemctl stop vnc-guard` opens them until the next start) |
| forgot a key | `Alt+/` or `Ctrl+a /` |
| `Ctrl+a Ctrl+o` / `Ctrl+s` do nothing on a new machine | `Ctrl+a I` installs the tmux plugins |
| Google Drive folder empty | `Alt+F10` remounts it (`gdrive status` shows why it stopped) |

---

## Cheat sheet

### Key rules

Each modifier belongs to one layer, so the modifier tells you who handles the key.

| Modifier | Layer | For |
|---|---|---|
| `Alt` (Option on macOS) | desktop (i3 / GlazeWM / AeroSpace) | windows, workspaces, apps, system |
| `Ctrl+H J K L` | tmux + nvim | moving between panes and nvim splits |
| `Ctrl+a`, then a letter | my tools | lazygit, files, scripts … |
| `Ctrl+a`, then `Ctrl`+letter | tmux itself | windows, splits, sessions, kill |
| `Ctrl` | the app or picker in front | its own keys; picker actions (they work on the phone too) |
| `Super` / `Win` / `Cmd` | the OS | `Super+Space` switches keyboard layout us ↔ ua (as on Windows) |

`Alt` is the only window-manager modifier that works on Linux, Windows and macOS, so the desktop owns it
and tmux stays off it. The same rules apply on Windows (GlazeWM) and macOS (AeroSpace); see
[dotfiles-windows](https://github.com/vim4all/dotfiles-windows) and [dotfiles-macos](https://github.com/vim4all/dotfiles-macos).

- `Shift` means *move*, *the other variant* or *careful*: `Alt+Shift+H` moves a window, `Alt+Shift+P` opens the full layout, `Alt+Shift+Q` closes.
- The layers mirror each other: `Alt+H J K L` / `Ctrl+H J K L` move between windows / panes; `Alt+/` / `Ctrl+a /` show this cheat sheet.
- The phone menu (`Ctrl+a m`) uses the same letters as `Ctrl+a`, then a letter.
- In bash, word moves are `Ctrl+←/→` and fzf cd is `Ctrl+G` (`Alt+F B D` belong to the window manager).

### i3 · `Alt`

**Apps**

| Key | Action |
|---|---|
| `Alt+Enter` | terminal (kitty; gnome-terminal on VNC `:1` or if kitty fails) |
| `Alt+D` / `Alt+Tab` | app launcher / window switcher (rofi) |
| `Alt+Shift+V` | clipboard history (greenclip): pick an earlier copy, it becomes the clipboard |
| `Alt+P` / `Alt+Shift+P` | [project picker](#project-picker) → **dev-claude** / dev-claude-full |
| `Alt+O` | Obsidian overlay, show / hide |
| `Alt+N` | quick capture → `99_Input/Inbox.md` |
| `Alt+Shift+M` | play / pause [music or audiobook](#music-and-audiobooks) (also the media keys) |
| `Alt+Y` / `Alt+Shift+Y` | YouTube link → [music library](#music-and-audiobooks) / same, check each name first |
| `Alt+C` | VimCommander |
| `Alt+/` | key cheat sheet |

**Windows and workspaces**

| Key | Action |
|---|---|
| `Alt+H J K L` / `+Shift` | focus / move (arrows work too) |
| `Alt+1…0` / `+Shift` | go to / move window to workspace |
| `Alt+Esc` | back to the previous **window**, on any workspace or monitor (again: return) |
| `Alt+U` | next Claude session that needs me (questions first, then finished); else an urgent window |
| `Alt+Shift+Q` | close window |
| `Alt+F` | fullscreen |
| `Alt+Shift+F` | focus mode: fullscreen + notifications held back + Pomodoro; off at the break or on the same key |
| `Alt+B` / `Alt+V` | next window opens to the right / below |
| `Alt+S` · `W` · `E` | stacking · tabbed · toggle split |
| `Alt+Shift+Space` / `Alt+Space` | float / unfloat · focus tiling ↔ floating |
| `Alt+-` / `+Shift` | scratchpad: show / move window there |
| `Alt+R` | resize mode (`H J K L`, `Esc` to leave) |

**System**

| Key | Action |
|---|---|
| `Alt+Backspace` / `+Shift` / `+Ctrl` | notification: close / bring the last one back / close all |
| `Alt+Shift+X` | lock (also after 10 min idle and on suspend); an open menu is closed first, it would keep the screen open |
| `Alt+F7` | re-apply monitor layout (after plugging monitors in or out) |
| `Alt+F8` | Bluetooth menu |
| `Alt+F9` / `Alt+F10` | unmount / mount Google Drive |
| `Super+Space` or ``Alt+` `` | keyboard layout us ↔ ua |
| `Alt+Shift+S` | screenshot area with arrows/marks → paste (`shot`; `shot -d 3` waits 3 s) |
| `Alt+Shift+C` · `R` · `E` | reload · restart · exit i3 |
| `Alt+Shift+Esc` | pause all i3 keys until pressed again (VNC, VMs, remote desktops) |

Over VNC, the `Alt` keys reach i3 without fullscreen; TigerVNC fullscreen (`Ctrl+Alt+Enter`) also passes `Super` keys through.

### Workspaces

Each workspace has a fixed job and monitor (VGA | DP main | laptop). Apps open on theirs automatically;
with fewer screens (undocked, VNC) everything falls back to the one available.

| Key | Workspace | Monitor | Auto-assigned |
|---|---|---|---|
| `Alt+1` | `1: dev` | VGA (left) | |
| `Alt+2` | `2: dev` | DP (main) | |
| `Alt+3` | `3: ref` | laptop | |
| `Alt+4` | `4: web` | DP | |
| `Alt+5` | `5: chat` | laptop | Telegram, Discord, Thunderbird (tabbed; Telegram + Discord start at login) |
| `Alt+6` | `6: media` | VGA | mpv, VLC, Spotify |
| `Alt+7` | `7: eda` | DP | KiCad, STM32CubeMX, Arduino IDE, Saleae Logic |
| `Alt+8` `9` | spare | any | |
| `Alt+0` | `10: sys` | laptop | monitoring: btop, lazydocker |

Change the map in `i3/.config/i3/config` (`App → workspace` section); `xprop WM_CLASS` shows a window's class.

### Project picker

`Alt+P` lists, top to bottom: running tmux sessions (`● name  ·  folder`), your home, the folders you use most
(zoxide, 30 in all), then the other projects in `~/wrk_dir/<group>/` (as `work/firmware`).

| Key | Action |
|---|---|
| `Enter` | open: attach the session, or start a dev-claude workspace in the folder |
| `Ctrl+R` | the same with `claude --continue` (resume) |
| `Ctrl+2`, `Ctrl+3` … | the same with that Claude account (`~/.claude-2` …) |
| `Ctrl+O` | open the folder in VimCommander |
| `Ctrl+K` | kill the session (asks first) |

The terminal version, `dev` (opens by itself on an SSH login), has the same keys except `Ctrl+O`; there `Ctrl+T`
asks for the Claude account.
A session already on screen is focused, not opened twice. New terminals go to `2: dev` (main screen), then `1: dev`,
then `3: ref`, two per workspace.

### tmux · `Ctrl` and prefix `Ctrl+a`

**`Ctrl+H J K L`** moves between panes, into nvim splits too (no prefix). `Ctrl+←/→` stay free for the shell.

**`Ctrl+a`, then a letter: my tools**

| Key | Action |
|---|---|
| `t` | scratch shell popup (again inside it: hide) |
| `g` | **lazygit** popup |
| `o` | **open a file**: fuzzy-pick it, edit it |
| `e` | **vifm** popup |
| `p` | **PDF**: fuzzy-pick PDFs in this folder (newest first, `Tab` = several, text preview) → zathura on your screen; `pdf FILE` in the shell |
| `c` | **VimCommander** in this folder (like `Alt+C`) |
| `r` | **run a project script** (`run_*.sh`); `Ctrl+a r` `Enter` repeats the last one |
| `S` | **serial monitor**: pick a port → picocom (`Ctrl+B Ctrl+X` quits) |
| `w` | Pomodoro timer (again inside it: hide) |
| `i` | **capture a thought** to the Obsidian inbox (like `Alt+N`) |
| `W` | **where was I**: a note for this session, pinned in the bar and shown when you come back |
| `a` | [music and audiobooks](#music-and-audiobooks) popup (again inside it: hide) |
| `n` | full dev layout in this folder |
| `/` | key cheat sheet |

Tools open in the pane's folder. Closing them follows one rule:

| Key | Meaning | Where |
|---|---|---|
| `Ctrl+a` + the same key | open / hide a tool that keeps running | `t` scratch, `w` Pomodoro, `a` music |
| `q` | leave; a timer or player keeps running | Pomodoro, cmus, pine, lazygit, zathura |
| `Q` | really quit the timer / player (asks first) | Pomodoro, cmus |
| `Esc` | cancel a picker | open file, PDF, run script, serial, cheat sheet |
| `ZZ` | vim-style close | vifm, nvim |
| `exit` / `Ctrl+d` | close the shell | scratch (it's a shell, `q` is just a letter) |

`q` hides the music popup only while cmus or pine has focus (cava has no keys).

`Ctrl+a r` finds `run_*.sh` in the pane's folder or a parent (else the session folder) and types it into the
window's idle shell pane (or a new one), so the output stays in view and Claude can read it.

**`Ctrl+a`, then (tmux itself, mostly `Ctrl`+letter):**

| Key | Action | | Key | Action |
|---|---|---|---|---|
| `Ctrl+t` | new window | | `Ctrl+g` / `Ctrl+h` | split side by side / top-bottom |
| `PgUp` / `PgDn` | previous / next window | | `h` `j` `k` `l` / arrows | select pane |
| `Ctrl+n` | new session | | `H J K L` | resize pane (repeatable) |
| `s` | **sessions** in blocks by area, last used first; `s` `Enter` = previous one, `Tab` = by time, the view below shows its screen | | `Ctrl+w` | kill pane |
| `Ctrl+o` | **session switcher** (fuzzy) | | | |
| `Ctrl+d` | detach | | `Ctrl+q` | kill session |
| `Enter` | copy mode (`v` select, `y` copy) | | `m` | phone menu |
| `Ctrl+s` / `Ctrl+r` | save / restore sessions | | `R` | reload config |
| `Ctrl+l` | clear the screen (`Ctrl+L` alone moves right) | | `I` | install plugins (TPM) |
| `?` | tmux's own key list | | | |

Mouse works everywhere; selecting text copies it. Sessions are saved every 5 minutes and **restored after a
reboot**: Claude (and opencode / agy) panes come back waiting for a key: `Enter` continues the last conversation
(`claude --continue`), `n` starts a new one, `Ctrl+C` gives a shell; until then they use no memory. i3 reopens a terminal for every session that was
on screen, on the same workspace (`i3/.config/i3/scripts/sessions.py`). No need to start `tmux` by hand.

### Dev workspaces

```mermaid
flowchart TB
    subgraph lite["dev-claude (default · Alt+P)"]
        direction TB
        L1["claude ~75%"] --- L2["shell ~25%"]
    end
    subgraph full["dev-claude-full (Alt+Shift+P)"]
        direction TB
        subgraph w1["window 1: code"]
            direction LR
            F1["nvim<br/>+ terminal below"] --- F2["claude"]
        end
        w2["window 2: repl (ipython + shell)"]
        w3["window 3: git (lazygit)"]
        w4["window 4: openocd (if run_openocd.sh)"]
    end
```

| Command | Layout |
|---|---|
| `dev-claude [DIR]` | Claude + shell (lazygit via `Ctrl+a g`) |
| `dev-claude-full [DIR]` | nvim + terminal + Claude, repl, git, openocd windows |
| `dev-plain [DIR]` | full layout without an AI pane |
| `dev-gemini [DIR]` | Antigravity CLI (`agy`) + shell (same panes as `dev-claude`, Catppuccin Mocha Mauve accent) |
| `dev-gemini-full [DIR]` | full layout with Antigravity CLI (`agy`) |
| `dev-open [DIR]` | OpenCode + shell (same panes as `dev-claude`) |
| `dev-open-full [DIR]` | full layout with OpenCode |

Naming convention: `<ai>` is the lite layout, `<ai>-full` is the full layout.
Options: `-c` continue the last AI conversation · `DIR SESSION` custom session name ·
`-- ARGS` passed to the AI CLI (`dev-claude -- --model opus`). An existing session is just attached.

### Key cheat sheet

Forgot a key? **`Alt+/`** (rofi) or **`Ctrl+a /`** (tmux popup)
lists every i3 and tmux binding with a description and how often you've used it.
Type to search; in rofi, `Enter` runs an i3 binding.

Every key press is counted in `~/.local/state/keys/usage.log` (local, never committed).
To find bindings worth dropping:

| Command | Shows |
|---|---|
| `keys stats` | i3 + your tmux keys, least used first; red = never |
| `keys stats -u` | only the never-used ones |
| `keys stats -d 30` | the last 30 days |
| `keys stats -s` | also shell and git aliases, counted in bash history |

Descriptions live in the configs: a `#: text` line right above an i3 `bindsym`, and
`bind-key -N "text"` in tmux. A binding without one shows its command.

### Learning the tools (`learn`)

There's more here than anyone remembers. `learn` brings it in one tool at a time and
lets you drop what doesn't stick, using the same key counts:

1. **A tool a day.** The i3 bar and the tmux bar show one tool you've never used:
   `💡 Alt+Esc · back to the window you were just in`. Use it once and it's gone, with a
   "✓ Tried" notification. In the i3 bar: click = when it helps, right click = not for me,
   middle click = another one. The most useful tools come first; after them, every other
   unused binding.
2. **Hints at the right moment.** Doing something the long way pops up the shortcut:
   typing `lazygit` or `vifm` in a shell (→ `Ctrl+a g` / `Ctrl+a e`), `cd ../../..` (→ `z`),
   `tar x…`/`unzip` (→ `extract`), `picocom` (→ `Ctrl+a S`), `./run_*.sh` (→ `Ctrl+a r`),
   or hopping with Alt+arrows (→ `Alt+Esc`). At most one per 30 minutes, each at most three
   times, none while focus mode is on, none for a tool that's already a habit.
3. **Two-week trial, then decide.** A tool you tried is reviewed after 14 days: the bars show
   `🔍 2 to decide`; click it (or run `learn review`) to see how often you used it and press
   `k` keep, `d` drop (its binding is commented out in the config: reload, then commit),
   `l` two more weeks. "Not for me" tools come to the review straight away.

| Command | Does |
|---|---|
| `learn` | today's tool and when it helps |
| `learn next` / `learn skip` | another one now / not for me |
| `learn review` | decide on the finished trials |
| `learn status` | everything on trial, kept, dropped, skipped |

`learn watch` (started by i3) gives the hints and refreshes the tip; the tmux bar refreshes
it on its own elsewhere (macOS, WSL). State: `~/.local/state/keys/learn.json`.

### Attention (`flow`)

Helpers you have to remember don't get used, so these work by themselves.

**The card.** The thread gets lost when you come back, so after 20 minutes away (and after a reboot) a
card fills the screen: what you were on and until when, the last three things you had in hand, what comes
next in each, and your day so far. `1`-`3`, or a click, takes you straight there and reopens a closed
session; `4` is a free half hour. No other key works until you choose, except `Alt+Shift+X` (lock) and
`Alt+Shift+R` (emergency exit: restarts i3, windows stay).

- It also comes when what you chose has waited for you for 20 minutes while you were elsewhere, and after
  12 focus moves in a row.
- Never twice in 30 minutes, nor while you type, during a call on this computer or over a full-screen video.
- **Once you chose, it's quiet:** the other Claudes send no popups, the i3 bar only counts them (`󰚩 +3`).

**The day writes itself.** `flow` prints today's page: what you did and when, and what comes next in each
session. That comes from the recap Claude Code writes while you look away, else from the question it
closed with, else from your last question. Each day stays as `~/.local/state/flow/pages/DATE.md`.

And less loud:

- **Claude is waiting and nothing is chosen:** after 10 minutes, one notification; click it to go there.
- **Monday 11:00, one line about your week** and at most one thing to try. A week later (two for the card:
  its number swings by itself) it says what changed: `it helped, keep it` / `drop it`. A quiet week suggests nothing.

| Command | Does |
|---|---|
| `flow` | today: what you did, what comes next, active time, longest stretch, where the time went |
| `flow day -n 1` | yesterday |
| `flow card` | the card, now |
| `flow week` / `month` / `year` | the period against the one before (`-n 1`: one back) |
| `flow set card 20` | minutes away before the card waits; `off`: no card, and tmux shows your note or last question when you come back to a session |
| `flow set winddown 00:30` | reminds you to stop, every 30 min while you're active (off by default) |
| `flow set pullback 10` / `comeback 20` | minutes, or `off` |
| `flow try` / `flow try stop` | the running experiment / end it |
| `flow forget` | delete everything recorded |

It records when the focus moved, to which program or tmux session, and when you were away: never window
titles or what you type. The pages also hold the titles, next steps and questions that Claude Code keeps
on this computer anyway. All of it stays in `~/.local/state/flow` (events and pages 90 days, then daily totals).
The last request per session is in `~/.local/state/where-was-i/asked`. `flow watch` is started by i3; the
weekly check is `systemctl --user enable --now flow-report.timer`.

### Claude Code

| What | How |
|---|---|
| Claude with the Obsidian vault | `claude-notes` (vault rules in its `CLAUDE.md`) |
| Needs you / finished | desktop notification + bell → tmux window and i3 workspace get flagged. Only from the one you chose on the [card](#attention-flow), if you did |
| Which sessions wait | i3 bar, left: `⚠ name` needs a permission answer (red), `✓ name` finished (goes away once you focus it); click → jump to it |
| Full layout for this project | `Ctrl+a n` in tmux (nvim + shell + Claude) |
| Status line | model · context % · project/branch · 5 h and weekly limits |
| Resume after reboot | automatic: the pane waits, `Enter` → `claude --continue` (tmux-resurrect + `ai-continue.sh`) |
| From the phone | iSH → `ssh` over Tailscale → the picker opens by itself (see *Phone* below) |

### Phone (iSH over SSH)

- **Login opens the picker** (`dev`, the [project picker](#project-picker) in fzf): `Enter` open ·
  `Ctrl+R` resume Claude · `Ctrl+T` another account · `Ctrl+K` kill · `Esc` plain shell. Skip it once with `ssh -t host 'DEV_NO_PICKER=1 bash -l'`.
- **`Ctrl+a m` menu**: the same tools full screen, same letters as `Ctrl+a`, then a letter:
  `t` scratch · `g` lazygit · `o` open file · `e` vifm · `r` run script · `S` serial · `W` where was I · `i` capture · `w` Pomodoro · `p` PDF · `a` music · `/` keys;
  then tmux: `z` zoom · `s` sessions · `n` next window · `d` detach.
- **Auto-zoom**: while an SSH client under 120 columns looks at a window, its Claude pane is zoomed;
  it unzooms when the phone detaches (`Ctrl+a z` on the phone keeps it unzoomed). tmux 3.2 has no
  hook for "the desktop is active again", so with both attached the desktop sees the zoom too.
- **Colours**: over SSH `TERM=xterm` (iSH) becomes `xterm-256color`.

### ESP-IDF via direnv

ESP32 projects have a `.envrc` with `use esp_idf`: `cd` in and `idf.py`, the Xtensa toolchain and OpenOCD
are on `PATH` (also for Claude in the dev-claude pane); `cd` out and they're gone. The first load caches the
environment per IDF commit (`~/.cache/direnv-esp-idf/`), so after that it's instant. New project:
`echo 'use esp_idf' > .envrc && direnv allow`. `.envrc` is in the global git ignore.

### Copy and paste (same everywhere)

| Do | kitty · gnome-terminal (VNC) · tmux · nvim · VimCommander |
|---|---|
| select with the mouse | copies (tmux, kitty) — `Ctrl+Shift+C` works too |
| `y` | copies (tmux copy mode, nvim, VimCommander) |
| `Ctrl+Shift+V` / `p` | pastes the clipboard |
| middle click | pastes the last selection |
| `cmd \| clip` · `clip -o` | copy from / paste into the shell |

Every copy from tmux, nvim and the shell goes through `~/.local/bin/clip`, which
puts it on both the desk (`:0`) and the VNC (`:1`) clipboard; pastes read the
screen of the tmux client you are typing in.

**Screenshot for Claude / a chat** (`shot`, `Alt+Shift+S`): select an area, draw
arrows (`A`), boxes (`R`), marker (`M`), text (`T`), numbers (`N`), `Enter`.
Then `Ctrl+V` pastes the image (claude.ai, Teams, Slack, and Claude Code), and
middle click pastes its file path (`~/Pictures/Screenshots`, kept 30 days),
which Claude Code also reads as an image.

### kitty

| Key | Action |
|---|---|
| `Ctrl+Shift+C` / `Ctrl+Shift+V` | copy / paste |
| `Ctrl+=` / `Ctrl+-` / `Ctrl+0` | font bigger / smaller / reset |
| `Ctrl+click` | open link |
| `Ctrl+Shift+F5` | reload config |
| `Ctrl+Shift+A`, then `1` · `D` · `M` / `L` | background: solid · back to 93 % · more / less opaque |

### VimCommander

My additions on top of its [own keys](https://github.com/vim4all/VimCommander#key-reference):

| Key / command | Action |
|---|---|
| `F9` / `:dev` | dev-claude workspace in this folder |
| `:devc` | same with `claude --continue` |
| `F10` / `:lg` | lazygit in kitty |
| `:obs` | open the file in Obsidian |
| `S` | kitty here |
| `:share` | QR code for the phone: same Wi-Fi, or pick the `100.x` Tailscale address |
| bar | wrk_dir · Vault · Terminal · Claude |

### Obsidian

| What | How |
|---|---|
| show / hide | `Alt+O` (centered overlay on any workspace) |
| capture a thought | `Alt+N`, type, `Enter` → `99_Input/Inbox.md` with a timestamp |
| triage the inbox | `claude-notes`, then "sort my Inbox" |

### Music and audiobooks

`Ctrl+a a` (or `music` in a shell) opens the tmux session `music` as a popup: window 1 is
**cmus** for the music on disk (`$MUSIC_DIR`, default `~/disk_d/MUSIC`) with **cava** below,
window 2 is **pine** (starts on `Enter` or `music --books`, so it uses no CPU until you want it), a client for the Audiobookshelf server: the listening position syncs
with the phone apps. Each start adds new files to cmus's library and drops deleted ones.

| What | How |
|---|---|
| open | `Ctrl+a a` (or `music`); `music --books` opens the audiobooks window |
| close | `q` or `Ctrl+a a` hides it, music keeps playing (in pine `q` quits pine and hides the popup; the next start reopens the book, paused); `Q` in cmus quits cmus, closes cava and hides the popup |
| play / pause anywhere | `Alt+Shift+M` or the media keys: pauses whatever is playing (cmus, pine, the browser); if nothing is, resumes the player used last. Next / previous keys go to the same player |
| both players | `j` `k` `Enter` browse / play · `Space` or `p` play / pause · `h` `l` seek (cmus 10 s, pine 30 s) · `[` `]` volume · `/` search · `Ctrl+a PgUp` `PgDn` switch music ↔ books (tmux windows) |
| cmus only | `<` `>` previous / next · `o` open an artist · `1` library · `2` sorted list · `s` shuffle |
| pine only | `>` next in queue · `C` chapters · `+` `-` speed · `S` sleep timer · `b` bookmark · `?` help |
| first pine start | log in with the Audiobookshelf user (server URL with `/audiobookshelf`) |

**Adding music from YouTube** · `Alt+Y` (or `ytm URL` in a shell, also over `ssh` from the phone)
asks for a link in rofi, with the clipboard URL filled in, and downloads it in the background
as mp3 into `$MUSIC_DIR`. A playlist link brings the whole playlist (a YouTube *Mix* only its
one video). Each song is named `Artist - Title` with the library's own rules
(`scripts/clean_names.py`), tagged, and gets album / year / genre / cover from Deezer or iTunes
(`scripts/fetch_metadata.py`), else from YouTube. A name without an artist goes to
`_Manual Review/`. `Alt+Shift+Y` (`ytm --ask`) shows each name for editing first; `Esc` skips
the song. A notification lists what was added; Navidrome sees it at its hourly scan, cmus at its
next start. Already downloaded videos are skipped; every run is logged in `scripts/logs/`, the
yt-dlp output in `~/.local/state/ytm/ytm.log`. When YouTube breaks yt-dlp, `ytm` runs
`yt-dlp -U` and tries again.

### bash

| Command | Does |
|---|---|
| `z NAME` | jump to a frecent folder (zoxide) |
| `mkcd DIR` | create and enter |
| `extract FILE` | unpack any archive |
| `vifm` | file manager, cd to the last folder on exit |
| `ll` · `la` · `..` · `...` | listings, go up |
| `duh` · `path` · `week` | disk usage · PATH · ISO week |

Prompt: `path [branch ●] [venv] ❯`, history shared live between terminals,
`↑` / `↓` search history by the typed prefix, `Ctrl+←/→` jump by word. Start a command with a space to keep it
out of history.

**fzf**, anywhere at the prompt:

| Key | Does |
|---|---|
| `Ctrl+R` | fuzzy-search history, `Enter` puts the command on the prompt |
| `Ctrl+T` | insert a file path mid-command (`scp ` `Ctrl+T`), with a preview |
| `Ctrl+G` | cd into a subfolder |
| `**` `Tab` | fuzzy completion: `vim src/**`, `kill **`, `ssh **` |

`bat` and `fd` are Ubuntu's `batcat` and `fdfind`.

### git

No aliases: git is used through lazygit (`Ctrl+a g`) and Claude. Diffs go through [delta](https://github.com/dandavison/delta) when installed (`n` / `N`
jump between files), plain `less` otherwise. `pull` rebases with autostash, `push` goes
to the same-named branch, conflicts show the base (`diff3`) and `rerere` remembers
resolutions.

### ssh

Connections are reused for 10 minutes (a second `ssh`, `scp` or `git push` to the same
host starts instantly) and kept alive through Wi-Fi/Tailscale drops. Hosts go in
`~/.ssh/config.local`, which has a commented example for a board that gets reflashed.

### nvim · leader `Space`

| Key | Action |
|---|---|
| `Space ff` / `Space fg` | find files / live grep |
| `Space e` | file tree |
| `Space w` / `Space q` | save / quit |
| `Space gg` | Neogit |
| `Space rn` / `Space ca` / `Space cf` | rename / code action / format |
| `Space db` / `Space dc` | breakpoint / start debugging |
| `Ctrl+H J K L` | move between splits and tmux panes (vim-tmux-navigator) |

Full list in [nvim's README](nvim/.config/nvim/README.md#keymaps).

---

## Managing the dotfiles

Every config in `$HOME` is a **symlink into this repo**, so editing a config edits the repo.

```mermaid
flowchart LR
    A["edit ~/.config/i3/config"] --> B["~/dotfiles/i3/.config/i3/config<br/>(same file)"]
    B --> C["cd ~/dotfiles<br/>git add -A · commit · push"]
    C --> D["other machine:<br/>git pull (links are already there)"]
```

| Task | Commands |
|---|---|
| see what changed | `cd ~/dotfiles && git status` |
| save | `git add -A && git commit -m "…" && git push` |
| update another machine | `git pull --recurse-submodules` |
| add a new config | `mkdir -p btop/.config && mv ~/.config/btop btop/.config/ && stow btop` |
| unlink a package | `stow -D btop` |
| relink after a program replaced a link with a file | copy its changes into the repo, delete the file, `stow -R <package>` |

A new package also goes into `PACKAGES` in `install.sh` and the table below.

### nvim submodule

nvim keeps its own repository and history; this repo only records which commit to use.

```mermaid
sequenceDiagram
    participant N as nvim repo<br/>(nvim/.config/nvim)
    participant D as dotfiles repo
    N->>N: git commit -am "…"
    N->>N: git push
    D->>D: git add nvim/.config/nvim
    D->>D: git commit -m "nvim: bump"
```

```bash
cd ~/dotfiles/nvim/.config/nvim && git commit -am "…" && git push
cd ~/dotfiles && git add nvim/.config/nvim && git commit -m "nvim: bump"
git submodule update --remote nvim/.config/nvim     # pull the newest nvim config
```

### Three platforms

One desktop, three repos. Each holds what only its platform needs; the terminal side
(tmux, nvim, git, kitty, bash) lives here and is shared:

| Repo | Window manager | Picker | Terminal side | Install |
|---|---|---|---|---|
| [dotfiles](https://github.com/vim4all/dotfiles) (this one) | i3 | rofi | everything here | `./install.sh --deps` |
| [dotfiles-windows](https://github.com/vim4all/dotfiles-windows) | GlazeWM | Flow Launcher | this repo, in WSL | `.\install.ps1 -Deps` |
| [dotfiles-macos](https://github.com/vim4all/dotfiles-macos) | AeroSpace | Raycast | bash, tmux, nvim, git, kitty, keys, clip from this repo | `./install.sh --deps --shared` |

Keep them next to each other, in either layout:

```
~/dotfiles  ~/dotfiles-windows  ~/dotfiles-macos      # or  .../dotfiles/{linux,windows,macos}
```

```mermaid
flowchart LR
    E["change a key<br/>in one WM config"] --> S["./sync.sh<br/>(sync.ps1 on Windows)"]
    S --> P["pull all three repos,<br/>list what's not pushed"]
    S --> K["tools/keymap-check.py:<br/>Alt keys missing on a platform"]
    K --> F["add the key to the other<br/>two configs, or note why not"]
```

| Command | Does |
|---|---|
| `./sync.sh` | fetch and fast-forward the three repos (dirty ones are left alone), list commits not pushed yet |
| `./sync.sh --clone` | also clone the ones missing next to this repo |
| `./sync.sh --push` | also push the clean ones that are ahead |
| `tools/keymap-check.py` | Alt keys that are not bound on every platform (`--all`: the full table, i3 · GlazeWM · AeroSpace) |

`sync.sh` is the same file here and in dotfiles-macos; Windows has `sync.ps1` (it runs git for this
repo inside WSL, because of the symlinks). kitty reads `linux.conf` or `macos.conf` next to
`kitty.conf`, so one config serves both.

---

## Packages

| Package | Links into `$HOME` | Contents |
|---|---|---|
| `bash` | `.bashrc`, `.profile` | shell options, prompt, aliases, `dev-*`, `claude-notes` |
| `git` | `.gitconfig`, `.config/git/ignore` | includes `~/.gitconfig.local` (name / e-mail, not in the repo); global ignores (`.envrc`, `settings.local.json`) |
| `i3` | `.config/i3/`, `.config/autostart/` | WM config + scripts (picker, Obsidian toggle, capture, terminal launcher, status); `autostart/` hides GNOME autostart entries not needed under i3 (Evolution calendar alarms) |
| `i3status` | `.config/i3status/` | bar blocks |
| `dunst` | `.config/dunst/` | notifications |
| `picom` | `.config/picom/` | compositor |
| `rofi` | `.config/rofi/`, `.local/bin/rofi` | launcher and picker theme; a wrapper, so an open menu on the desk doesn't block the menus on VNC |
| `kitty` | `.config/kitty/` | terminal (background 93 % opaque through picom); `linux.conf` / `macos.conf` per OS (Option as Alt on macOS) |
| `tmux` | `.config/tmux/`, `.tmux.conf` | tmux config, file picker script, `popup-toggle.sh` (`Ctrl+a t` / `w` / `a` open or hide) |
| `vifm` | `.config/vifm/vifmrc`, `colors/catppuccin-mocha.vifm` | file manager (`Ctrl+a e`); `ZZ` closes it, as in nvim |
| `tmux_workspaces` | `.config/tmux_workspaces/`, `.local/bin/pom` | dev workspace launchers, project picker (`dev-picker.sh`: rofi under i3, fzf with `--tty` / `dev`), Pomodoro (`pom`) |
| `music` | `.local/bin/music`, `cava-follow`, `ytm`, `play-pause`, `.config/cmus/`, `.config/cava/`, `.config/pine/config.example.toml` | [music and audiobooks](#music-and-audiobooks): cmus settings and Catppuccin theme, cava (30 fps; gradient in kitty, `tmux.conf` inside tmux), `cava-follow` (keeps cava on the speakers in use when headphones connect), pine settings as `config.example.toml`, `ytm` (YouTube → library); `install.sh` makes `config.toml` from it (pine adds its device id there) |
| `claude` | `.claude/CLAUDE.md` (search in narrow folders), `settings.json`, `statusline.py`, `hooks/notify.py`, `hooks/limit_guard.py` | Claude Code settings; stops Claude at 99% of the 5h/weekly limit (`CLAUDE_LIMIT_GUARD=0` to override) |
| `opencode` | `.config/opencode/cli.json` | OpenCode CLI settings — Catppuccin Mocha theme, matching tmux and nvim |
| `vimcommander` | `.config/VimCommander/`, `.local/bin/vimcommander`, `.desktop` | VimCommander settings as `config.example.json`; `install.sh` makes `config.json` from it (app: [VimCommander](https://github.com/vim4all/VimCommander) in `~/wrk_dir/tools/VimCommander`) |
| `direnv` | `.config/direnv/lib/esp_idf.sh` | `use esp_idf` for `.envrc` files (cached ESP-IDF environment) |
| `vnc` | `.vnc/xstartup`, `.config/systemd/user/vncserver@.service`, `.local/bin/hop` | TigerVNC session (i3) and a user unit to start it at boot: `systemctl --user enable --now vncserver@:1` + `loginctl enable-linger`; `hop` moves Telegram or Firefox between the desk and VNC |
| `ssh` | `.ssh/config` | generic defaults (connection reuse, keepalive); includes `~/.ssh/config.local` |
| `flow` | `.local/bin/flow`, `.local/share/flow/` (`threads.py`, `card.py`), `flow-report.timer` | [attention](#attention-flow): the card when you come back, a page per day, weekly / monthly / yearly report with one thing to try |
| `maint` | `.local/bin/pc-cleanup`, `pc-cleanup.timer` | monthly cleanup of unused Docker data, with a notification; `systemctl --user enable --now pc-cleanup.timer` |
| `gdrive` | `rclone-gdrive.service`, `rclone-shared.service`, `.local/bin/gdrive` | Google Drive at `~/GoogleDrive` (full VFS cache, memory-capped), plus the shared drive when `~/.config/rclone/shared-drive.env` exists: `systemctl --user enable --now rclone-gdrive rclone-shared` |
| `pdf` | `.local/bin/pdf` | open PDFs in zathura on the screen you're looking at (desk or VNC); without arguments a fuzzy picker (`Ctrl+a p`) |
| `mpv` | `.config/mpv/mpv.conf`, `input.conf`, `scripts/dir-media-only.lua`, `.local/bin/cda`, `jupiter` | video player: Catppuccin OSD, vim keys (`h`/`l` seek, `,`/`.` frame step, `o` loop, `s` screenshot → `~/Pictures/mpv`), resumes where you stopped; `mpv DIR` plays only the folder's media files, in natural order; `install.sh` makes it the default for videos; `cda WORDS` searches cda.pl in fzf and plays the choice in mpv (`cda --help`); `jupiter WORDS` does the same for ERR Jupiter, with Estonian + translated subtitles for learning (`jupiter --help`) |
| `clip` | `.local/bin/clip`, `shot`, `.config/greenclip.toml` | one clipboard for both X displays (desk and VNC), used by tmux, nvim, the shell; `shot` screenshot → clipboard; clipboard history settings (daemon on the desk only) |
| `keys` | `.local/bin/keys`, `keys-log`, `learn` | key cheat sheet (`Alt+/`, `Ctrl+a /`), usage counting (`keys stats`), and [a tool a day, hints, keep/drop trials](#learning-the-tools-learn) (`learn`) |
| `btop` | `.config/btop/btop.conf`, `themes/catppuccin_mocha.theme` | system monitor (`Alt+0`): Catppuccin theme, process tree |
| `flameshot` | `.config/flameshot/` | screenshot tool behind `shot`: thicker pen (6) |
| `fontconfig` | `.config/fontconfig/conf.d/` | JetBrains Mono unhinted, so GTK terminals and apps match kitty |
| `solaar` | `.config/solaar/rules.yaml`, `pagekey.py` | MX Master side buttons: Forward = PageUp, Back = PageDown, repeating while held. Needs both buttons set to *Diverted* in Solaar (Key/Button Diversion); that setting lives in `config.json`, which stays local |
| `nvim` | `.config/nvim/` | submodule → Neovim_lua_config |

`firefox/user.js` is not stowed: snap Firefox keeps it in a profile folder with a random name, so
`install.sh` copies it into each profile that has none (and only reports one that differs). It turns on
software WebRender, because hardware WebRender froze Firefox on the external monitor behind PRIME
(Mesa DRI3). Changed it in a profile? Copy it back into `firefox/user.js`.

### System settings (`system/`, not stowed)

Files under `/etc` belong to root, so `system/setup.sh` copies them in (with `sudo`; safe to run again):

| File | Does |
|---|---|
| `etc/default/zramswap` | ~8 GB compressed swap in RAM (zstd), so big builds slow down instead of being killed |
| `etc/udev/rules.d/90-battery-charge-limit.rules` | ThinkPad battery charges to 80 %, resumes below 75 % |
| `etc/udev/rules.d/60-hdd-bfq.rules` | `bfq` I/O scheduler on spinning disks, so one big search or copy doesn't freeze the desktop |
| `etc/systemd/system/user@1000.service.d/no-oomd.conf` | systemd-oomd doesn't kill the whole VNC session on memory pressure |
| `etc/vnc-guard.nft`, `etc/systemd/system/vnc-guard.service` | firewall rule: VNC only from Tailscale and from this computer. Just this step, without a VNC restart: `sudo system/setup.sh vnc` |
| `etc/docker/daemon.json` | container logs max 3 × 10 MB |
| `etc/systemd/journald.conf.d/size.conf` | system journal max 500 MB |

It also installs `ncdu` (delta comes from `install.sh --deps`, as a pinned user binary),
sets the keyboard default to `us,ua` + `Super+Space` (a Bluetooth keyboard that reconnects would otherwise
come back as plain `us`), keeps 2 snap revisions instead of 3, and disables Discord's AppArmor
profile where AppArmor is too old for it (it made `apparmor.service` fail at boot on 22.04).

It turns off what this laptop doesn't use (`systemctl unmask` / `enable` brings any of it back):
ModemManager (no modem; it also probes new serial ports, so freshly plugged STM32 / ESP32 boards
can be busy), cups-browsed (auto-added network printers; printing itself stays), kerneloops
(crash reports to an outside server), the motd-news / update-notifier timers and Ubuntu Pro apt news,
and the snap-store snap. It removes the FTP server vsftpd: files from other computers go over SSH
instead, e.g. in VimCommander `:ssh user@host` (the Tailscale name or LAN address).

The `i3` package's `.config/autostart/` hides GNOME autostart entries that dex would start under i3:
Evolution calendar alarms (they pull in the Evolution data server and Online Accounts), the VM agent
spice-vdagent, the geoclue demo agent, the print-queue and Déjà Dup tray tools, a second nm-applet,
and Ubuntu Pro / metrics notifiers. To bring one back, delete its file.

### Local, never committed

This repo is public, so anything personal lives next to it, not in it:

| File | Holds | Created by |
|---|---|---|
| `~/.gitconfig.local` | git name and e-mail | `install.sh` (template) |
| `~/.bashrc.local` | this machine's shell setup (nvm and other installers that append to `~/.bashrc`) | you |
| `~/.config/VimCommander/config.json` | VimCommander settings + session state (open folders, history) | `install.sh`, from `config.example.json` |
| `~/.config/rclone/shared-drive.env` | optional shared Google Drive for `rclone-shared.service`: `SHARED_DRIVE_ID`, `SHARED_MOUNT`, `SHARED_NAME` | you |
| `~/.config/rclone/rclone.conf` | Google tokens | `rclone config` |
| `~/.ssh/config.local` | your SSH hosts | `install.sh` (commented template) |
| `~/.config/kitty/local.conf` | kitty settings for this screen only, e.g. `font_size` | you |
| `~/.config/solaar/config.json` | per-device mouse settings (serial numbers, button diversion) | Solaar |
| `~/.vnc/passwd` | VNC password | `vncpasswd` |
| `~/.claude/.credentials.json`, `~/.claude.json`, history | Claude login and sessions | Claude Code |
| `**/.claude/settings.local.json` | per-project Claude permissions | Claude Code (git-ignored) |
| `~/.config/private-patterns` | regexes that must never be committed (e-mail, name, IPs) | `install.sh` (commented template) |

A pre-commit hook (`.githooks/pre-commit`, used here and in the nvim submodule) blocks a commit
when [gitleaks](https://github.com/gitleaks/gitleaks) finds a secret or a staged line matches
`~/.config/private-patterns`. `git commit --no-verify` overrides it once.

Changed a VimCommander setting worth keeping? Copy it into `config.example.json`
(use `@HOME@` for your home folder). Before pushing, `git diff --cached` is the last check
that nothing personal slipped in.

tmux plugins come from TPM. Only the generic `~/.ssh/config` is in the repo: keys, hosts and `~/.gnupg` never are.
