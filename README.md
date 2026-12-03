# Sunshine Store

An app store for **Arch, Debian, Fedora, openSUSE and Void** based Linux and for Windows (in Termux on Android, the
terminal store), built on the [UNI package manager](https://github.com/tak0dan/UNI-pkg-manager). One search covers
**your distribution's repositories** (pacman, apt, dnf, zypper, xbps or Termux's pkg), the **AUR** on Arch, **Flatpak**, **AppImage** and **Snap**, and the same app from several places is shown as one card.
Built for [Sunshine OS](https://github.com/tak0dan).

![Home](screenshots/store-home.png)

**Website:** [tak0dan.github.io/sunshine-store](https://tak0dan.github.io/sunshine-store/): try the layouts and themes,
and get the install commands.

## Powered by UNI
<img src="docs/img/uni-logo.png" width="64" align="left" alt="UNI logo">

Sunshine Store draws; [**UNI**](https://github.com/tak0dan/UNI-pkg-manager), its engine, does the work. UNI owns the
catalogue and search, every package source, the queue's commands, the privileged helper, add-ons, widgets, profiles, news
and icons, and it works on its own from the command line (`uni`, `sunstore`). The store is the front end on top: the
window and the terminal store, with layouts and themes. Installing the store installs UNI first.

## Widgets
The **Widgets** page lists what your desktop offers and switches it:

| Desktop | What you can do |
|---|---|
| KDE Plasma | add installed widgets to the desktop, remove them, get more from the KDE Store |
| Xfce | add panel plugins to the panel, install more from the repositories (remove them from the panel's own menu) |
| GNOME | enable and disable Shell extensions |
| Windows | install widget programs (Rainmeter, TrafficMonitor, PowerToys, ModernFlyouts) and start them with Windows |

![Widgets](screenshots/store-widgets.png)

## Layouts
Pick one in *Settings → Layout*; every layout works with every theme.

| Modern (default) | Classic |
|---|---|
| ![Modern](screenshots/layout-modern.png) | ![Classic](screenshots/layout-classic.png) |
| **Sleek** | **Minimalistic** |
| ![Sleek](screenshots/layout-sleek.png) | ![Minimalistic](screenshots/layout-minimal.png) |
| **Gaming**: speed dial and a corner with news, trends and controls | **Magazine** |
| ![Gaming](screenshots/layout-gaming.png) | ![Magazine](screenshots/layout-magazine.png) |
| **Compact** | **Dock** |
| ![Compact](screenshots/layout-compact.png) | ![Dock](screenshots/layout-dock.png) |

## Worlds
Seventeen themes with their own background art, card shapes, buttons and heading fonts, under *Settings → Worlds*. They work
with every layout. Eleven show supplied wallpapers (`src/art/`): Cyberpunk 2077, It Takes Two, Outward, Valheim, Arch
Linux, **Lofi Kohana**, Abstract Flower, Sunshine OS, Space Nebula and the two deserts. The other six draw their
backgrounds in code (`src/skins.py`). The Cyberpunk 2077, It Takes Two, Outward and Valheim wallpapers depict characters,
vehicles or scenes of those games. The It Takes Two, Outward, Valheim and Lofi Kohana pictures are AI-generated. Game themes are unofficial fan styling; all trademarks belong to their owners. Nicer
fonts are used when installed (for example Rajdhani, Cinzel, Monocraft, Oswald, IM Fell English); otherwise a similar
installed font is used.

| Cyberpunk 2077 | The Witcher 3: Bestiary |
|---|---|
| ![Cyberpunk](screenshots/world-cyberpunk.png) | ![Monster Hunter's Journal](screenshots/world-witcher.png) |
| **Hob: The Old World** | **It Takes Two** |
| ![Hob: The Old World](screenshots/world-hob.png) | ![It Takes Two](screenshots/world-it-takes-two.png) |
| **Scout Camp** (Plast) | **Hybrid Noise** (Linkin Park) |
| ![Scout Camp](screenshots/world-plast.png) | ![Hybrid Noise](screenshots/world-linkin-park.png) |
| **Arch Linux** | **Sunshine OS** |
| ![Arch](screenshots/world-arch.png) | ![Sunshine OS](screenshots/world-sunshine-os.png) |
| **EndeavourOS** | **Minecraft** |
| ![EndeavourOS](screenshots/world-endeavouros.png) | ![Minecraft](screenshots/world-minecraft.png) |
| **Valheim** | **Outward** |
| ![Valheim](screenshots/world-valheim.png) | ![Outward](screenshots/world-outward.png) |

| **Abstract Flower** | **Space Nebula · Rosé Pine Moon** |
|---|---|
| ![Abstract Flower](screenshots/world-abstract-flower.png) | ![Space Nebula](screenshots/world-space-nebula.png) |
| **Lofi Kohana** | |
| ![Lofi Kohana](screenshots/world-lofi-kohana.png) | |
| **Desert Planet** | **Desert Duality** |
| ![Desert Planet](screenshots/world-desert.png) | ![Desert Duality](screenshots/world-desert-duality.png) |

## In the terminal
`sunshine-store-tui` (also `sunshine-store --tui`, or `uni store`) is the whole store without a window: categories,
search, installed, updates, queue, history, upkeep, add-ons, news, favourites, profiles and settings. Keys: `/` search, `a` queue,
`i` install, `f` favourite, `u` update all, `q` quit. Commands run in your terminal, so password prompts work as usual.
On Arch the package brings `python-textual` with it.

![Terminal: categories](screenshots/tui-explore.png)

| An app | Add-ons |
|---|---|
| ![Terminal: app details](screenshots/tui-detail.png) | ![Terminal: add-ons](screenshots/tui-addons.png) |

## New in 0.11
- **See it before it runs.** Every install and removal shows a transaction summary and waits for a yes. The queue is
  UNI's own, shared with `uni queue`, so runs are snapshotted (when snapper is on) and kept in the history.
- **Updates, one by one**: hold, skip a version, pause or allow only small steps; other versions, downgrade, reinstall.
- **History** (run again, revert, export), **Upkeep** (unneeded packages, caches, leftover settings files) and the
  **build files** of AUR and Arch packages, in the window and the terminal.
- **One line installs it**: it looks at your system and tools, says what it will do, and asks. Pinned to the release.
- **`.deb` and `.rpm` packages** on the release page, and the Windows setup program.
- **UNI has a logo.**

## New in 0.10
- The **terminal store is part of Sunshine Store** (`sunshine-store-tui`).
- Files that cannot be read because of their permissions are **named and explained** instead of crashing the store.
- **Full-resolution world backgrounds** and a new **Lofi Kohana** world.
- Outside Arch, a **daily check** tells you about new releases; installers keep the previous version working if an update
  fails.
- **Void Linux** support. Needs UNI 0.6.0.

## New in 0.9
- **Gaming layout, rebuilt** like a gaming browser's start page: a thin icon bar, a **speed dial**, and a corner with
  news, trending apps and a **control** column (updates waiting, queue, favourites, *Update all*), in sharp boxes with
  one cut corner. It takes its colours from whichever theme you use.

## New in 0.8
- **Debian, Ubuntu, Fedora and openSUSE.** The store now uses the native manager of your system's base. Which sources
  you see depends on the managers that are really there, and is detected again after every update.
- **The store tells you about its own updates**, from the AUR on Arch bases and from GitHub releases elsewhere
  (Windows too). **✕** ignores the notice until the next start.
- **`uni` and `sunstore`** on their own show the commands and how to open this window, then open the terminal store.
- **Windows programs:** pick any Wine or Proton build on the computer, and a new or existing prefix.
- **Settings** has a sidebar and search. World themes and colour themes share one *Appearance* tab.
- **Terminal:** much faster with long output, and each theme gives it its own night colours.
- **Back and forward** work with the mouse's side buttons and Alt+Left / Alt+Right.
- New installations set up for Ukrainian, Spanish or French start with the *Scout Camp* theme.

## New in 0.6
- **Windows.** The store now runs on Windows 10 and 11, as one front end for **winget**, the **Microsoft Store** and
  **Flatpak** (inside WSL), in that order of preference. Search is instant over winget's published index; Microsoft Store
  results are fetched live. *Update all* updates winget and Microsoft Store apps (and Flatpak, if enabled).
- **Eight layouts**, **twelve world themes** and a **terminal interface** (above).
- **News** on the front page, from the Arch Linux feed and project releases. **Favourites**, a *Surprise me* button,
  keyboard shortcuts (F1 lists them) and **export your apps as an install script**.
- **12 categories with 69 subcategories**, written from the freedesktop.org menu specification.
- **Add-ons** from the KDE Store: icons, cursors, global themes, Plasma styles, colour schemes, window decorations,
  widgets, splash screens, window effects and scripts, wallpaper plugins, emoticons, GTK and GNOME Shell themes,
  terminal colours and wallpapers (wallpapers only on Windows). Installed for your
  user, checksum-checked, unpacked safely, never overwriting what the store did not install. Widgets and global themes
  can contain code, so the store asks first.
- **Profiles.** Save your settings, imported themes and app list; export, import and load them. Loading never installs by
  itself: missing apps are offered for the queue.
- **Themes.** New *Midnight* (translucent), the five Sunshine OS website palettes, Rosé Pine (three variants) and Gruvbox
  (dark and light). Import and export theme files.
- **Settings.** Corner roundness, window opacity, the order of sources, start page and every other setting, also editable
  as text. The Sunshine OS card on the Explore page can be closed or turned off.

![Add-ons](screenshots/store-addons.png)
![Categories](screenshots/store-categories.png)
![Midnight, square corners](screenshots/store-midnight.png)
![Settings](screenshots/store-settings.png)

## New in 0.5
- **Redesign** in a GNOME Software layout: a header bar with *Explore · Installed · Updates · Windows*, a featured carousel,
  category tiles, rounded app tiles and a centred app page. All 20 themes still apply.
- **Queue.** Press **+** on any app (or *Add to queue* / *Queue removal* on its page), then apply everything at once.
  UNI composes the commands; all pacman and Snap changes go into **one** privileged call, AUR packages into one helper
  run and Flatpak apps into one command. The queue shows what will run, survives restarts, and keeps what did not succeed.
- **One password, remembered briefly.** The store never sees or stores your password. A small helper, the only part that
  runs as root, has a polkit rule with `auth_admin_keep`: the system remembers your approval for a few minutes. The helper
  only accepts plain package names for install, remove and full upgrade. You can turn this off in *Settings*.
  AUR builds can still ask again, because paru/yay request authorisation themselves.
- **Icons for apps you have not installed.** When the catalogue has none, the store looks at installed files and package
  caches, then reads the icon out of the repository package or the AUR source archive (downloads capped at 30 MB, nothing
  is unpacked to disk, only real image data is kept). Turn downloads off in *Settings*. Very large sources are skipped,
  so a few apps still show a letter.

![Queue](screenshots/store-queue.png)

## Highlights
- **Instant, always-available catalogue.** A persistent local catalogue (every repo package, the whole AUR, Flathub, AppImage and
  Arch's AppStream data) is what the store reads. Opening it never waits for a repository: the last published catalogue is
  on screen at once and searched in a few milliseconds (SQLite full-text index), even offline. A refresh runs in the
  background and **keeps serving the old catalogue until a complete new generation is ready**.
- **Software identities and related software.** Discord from pacman, the AUR (`-bin`, `-git`, `-canary`...) and Flathub is
  *one* app. Search "discord" and you also get what is built around it, grouped: **clients & front-ends**, **plugins &
  integrations**, **forks & derivatives**, each with the evidence behind it. A client is never mistaken for a distribution of the
  app it connects to. New discoveries are marked **★ NEW** and appear in an open search by themselves.
- **Optional background service** keeps the catalog fresh: every **5 hours of active use** or every **36 hours** in
  total, whichever comes first. Turn it on or off in *Settings*; it also refreshes on demand. Settings shows each source's
  freshness (available / stale / unavailable). If Flathub or the AUR is down, its last indexed data stays searchable.
- **Five sources, colour-coded frames:** blue = AUR, white = Pacman, gray = Flatpak, violet = AppImage, orange = Snap,
  **green = installed**. You choose the source order (default AUR, Pacman, Flatpak, AppImage, Snap).
- **Interests on first launch** (games, music, design, study, coding...) decide which shelves the Home page shows.
- **The install command is always visible** and copyable, and it changes with the source you pick.
- **Linked terminal.** A terminal at the bottom (toggle with Ctrl+`) runs every install and removal, with full colour
  output and live progress, and answers prompts typed into it. Drag its top edge to resize it; the height is remembered.
- **Theme changer.** 20 themes in *Settings → Appearance*, applied instantly: three calm Sunshine themes from the Sunshine OS
  wallpapers (the default, *Sunshine Dusk*, is navy and soft gold) and 17 palettes from the Ingama Textil theme set.
  *Build a theme from a wallpaper…* makes a palette from any image. Text contrast is checked so every theme stays readable.
- **Flathub-style install dropdown.** The arrow next to *Get* opens *Manual Install* and *Run* boxes with copy icons, plus the other places to get the app.
- **Update all** button in the header bar: system packages, the AUR and Flatpak in one go, in the terminal below. The *Updates* page lists what is pending and shows a count.
- **Choose your sources.** In search, toggle any mix of AUR, Pacman, Flatpak, AppImage, Snap and Wine / Proton; the choice is remembered.
- **Windows apps and games.** A *Windows* page with a drag-and-drop area runs an installer with Wine (or Proton through umu-launcher) in the terminal, one prefix per program, then creates the menu entry. Anything installed with Wine, Proton or Steam (via the `steam-shortcuts` tool) shows up in the catalog and can be run or removed.
- Related versions (`-bin`, `-git`, ...) from the AUR on every product page.

![Search](screenshots/store-search.png)
![Product page](screenshots/store-detail.png)
![Terminal](screenshots/store-terminal.png)
![Themes](screenshots/store-themes.png)

## Install

**Linux, and Android in Termux**:

```sh
curl -fsSL https://raw.githubusercontent.com/tak0dan/sunshine-store/v0.11.0/bootstrap.sh | sh
```

(`wget -qO- ... | sh` works too.)

**Windows 10 / 11** (PowerShell, no administrator rights):

```powershell
irm https://raw.githubusercontent.com/tak0dan/sunshine-store/v0.11.0/bootstrap.ps1 | iex
```

The two lines are separate because no one script is both a POSIX shell script and PowerShell. Each one is **pinned to a
release tag**, looks at the system and the tools it has, says what it is going to do and asks before it does it
(`SUNSTORE_YES=1` for unattended installs). A download that was cut off runs nothing.

| System | What the line does |
|---|---|
| Arch and derivatives | installs `sunshine-store` from the AUR with paru or yay, or with `git` and `makepkg` if you have neither (the AUR provides its current release) |
| Debian, Ubuntu, Fedora, openSUSE, Void | installs what the installer itself needs, then runs this release's `install.sh`: the store goes into your home folder, and your package manager asks before adding Python and the like |
| Android (Termux) | the **terminal store only**; there is no window or mobile interface yet |
| Windows | runs this release's `install.ps1`, which installs Python if it is missing |
| macOS | **not supported yet**: the script says so and changes nothing |

Prefer your AUR helper on Arch directly: `yay -S sunshine-store`.

### Packages from the release page
Each file comes with a `.sha256` (`sha256sum -c FILE.sha256`). They are **not signed**.

- **Debian 13, Ubuntu 24.04**: `sudo apt install ./uni-pkg_*_all.deb ./sunshine-store_*_all.deb`. The distribution's
  PyQt6, rich and rapidfuzz are used. One library, [textual](https://github.com/Textualize/textual) (MIT), is shipped
  inside the package because Ubuntu 24.04's is too old; it was downloaded and checksum-checked when the package was
  built. Installing the package downloads nothing by itself.
- **Fedora**: `sudo dnf install ./uni-pkg-*.rpm ./sunshine-store-*.rpm`, taking the files for your release (`fc44`,
  `fc45`).
- **Windows**: `SunshineStoreSetup.exe` installs and updates: run it again to update, `--check` only looks, `--repair`
  reinstalls. It asks before it changes anything (`--yes --quiet` for unattended use). It fetches the newest release's
  `install.ps1`. The program is **not code-signed**, so Windows SmartScreen will warn. Build it yourself with
  `sh windows/updater/build.sh` (Docker or Podman).

A packaged store looks for a newer release at each login and tells you; you update by installing the newer packages
(*Update* in the window points you to the release page). If you installed with the one line before, remove that copy
first, or it keeps taking precedence. This leaves your settings and installed apps:

```sh
systemctl --user disable --now sunshine-store-update.timer 2>/dev/null
rm -rf ~/.local/share/sunshine-store/app* ~/.local/share/uni ~/.local/bin/uni ~/.local/bin/uni-cli ~/.local/bin/sunstore \
  ~/.local/bin/sunshine-store* ~/.local/share/applications/sunshine-store.desktop \
  ~/.config/autostart/sunshine-store-update.desktop ~/.config/systemd/user/sunshine-store-update.*
```

Removing the packages (`apt remove` / `dnf remove sunshine-store uni-pkg`) leaves your settings and what you installed
through the store.

To build the packages: `sh tools/build-packages.sh ../UNI-pkg-manager` (Docker or Podman; a checkout of the UNI release).

**Update check.** Outside Arch (where your AUR helper does it) the store looks once a day for a newer
release tag and tells you; you update with the button in the store. It is a systemd user timer
(`sunshine-store-update.timer`), an XDG autostart entry where there is no systemd, and a scheduled task
on Windows. It never installs anything by itself. Turn it off with the setting "Look for updates", or run
the installer with `SUNSTORE_NO_UPDATE_CHECK=1` (remembered for later updates; `=0` brings it back).
On Linux, remove it by hand with `systemctl --user disable --now sunshine-store-update.timer` or by deleting
`~/.config/autostart/sunshine-store-update.desktop`.

After changing themes, layouts or screenshots, rebuild the website with `python3 tools/build-site.py`.
From source: install [UNI](https://github.com/tak0dan/UNI-pkg-manager) first, then `sudo make install` here.
Developing: clone UNI next to this repository (or set `UNI_PATH`); the window uses that checkout. Tests: `make test`.

Tested in clean Debian 13, Fedora and openSUSE Tumbleweed containers (installation, catalogue, installing and removing
a package through the helper, and the window starting offscreen).

On Arch it needs `python-pyqt6`, `polkit`; recommended: `libjxl` (repo app icons), `paru` or `yay` (AUR installs), `flatpak`, `wine` (Windows apps), `pacman-contrib` (update counts),
`archlinux-appstream-data`, `inter-font`, `ttf-cormorant`. Snap results appear only when `snapd` is installed.
Enable the background catalogue refresh: `systemctl --user enable --now uni-catalog.timer` (or use Settings).

## How the catalogue works
- **Generations.** Package data is written per source into snapshots readers cannot see. Publishing a catalogue generation is
  one small database transaction, so an interrupted or failed refresh can never damage the catalogue you are using. The
  previous generation is kept for rollback, then cleaned up.
- **A failed source is never an empty source.** If a download fails, or a snapshot is suspiciously small, that source keeps
  its last good data and is marked *stale*; healthy sources still publish. Unchanged sources (ETag / Last-Modified / pacman
  database fingerprint) cost nothing and rebuild nothing. One refresh coordinator runs per user: the app and the systemd
  service share a lock, so they never index at the same time.
- **Identities and relationships.** Every package belongs to a software identity; identities are linked by typed relationships
  (`client_for`, `integration_for`, `fork_of`) found from package names, descriptions and, optionally, GitHub fork data
  (cached, at most 25 API requests per refresh; set `GITHUB_TOKEN` to raise the limit). Each link has a confidence and its
  evidence, visible as a tooltip. The core catalogue never depends on this enrichment.
- **Your corrections.** Add `~/.config/sunshine-store/identities.json` to add aliases or relations, or to hide a wrong one:
  `{"aliases": {"discord": ["my-discord-build"]}, "relations": [{"src": "oxycode", "dst": "discord", "kind": "client_for"}], "deny": [{"src": "x", "dst": "y"}]}`.
  The identity graph is rebuilt automatically after you change it.
- **Upgrading** keeps your existing catalogue: it is migrated in place and stays searchable while the new index is built.

## Command line
The command line is UNI's: `uni catalog refresh | status | search`, `uni addons`, `uni widgets`, `uni profile`, `uni news`,
`uni update`, `uni queue` (`sunstore`, `uni cli` and `uni-cli` are the same program). See the [UNI README](https://github.com/tak0dan/UNI-pkg-manager).

## "Cannot read ... (permissions)"
A package built in a folder whose default permissions (ACL) shut other users out can install files only root can
read. The store names such files at start, with the package they belong to and the command that opens them; it never
changes anything itself. Our own packages and installers set readable permissions.

## License
GPL-3.0-or-later. See [LICENSE](LICENSE). That covers the code. **The bundled images and graphics are not covered by the GPL**
([SunshineOS Image License](src/art/NOTICE)): personal non-profit use, free-software platforms that make no money,
and forks licensed under GPL-3.0 or AGPL-3.0; read the licence for the conditions. Third-party material keeps its owners' rights.

The interface is original code for this project. Its layout takes the general ideas common to app stores such as GNOME
Software and KDE Discover (a view switcher, category tiles, app cards), and the category names come from the
freedesktop.org Desktop Menu Specification. No source code or artwork of those programs is included.
