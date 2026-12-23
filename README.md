[English](README.md) · [Українська](README.uk.md) · [Español](README.es.md) · [Français](README.fr.md)

# Sunshine Store

An app store for **Arch, Debian, Fedora and openSUSE** based Linux (and for Windows), built on the
[UNI package manager](https://github.com/tak0dan/UNI-pkg-manager). One search covers **your distribution's
repositories** (pacman, apt, dnf or zypper), the **AUR** on Arch, **Flatpak**, **AppImage** and **Snap**, and the same app from several places is shown as one card.
Built for [SunshineOS](https://github.com/tak0dan/SunshineOS), where the Store is the graphical place to browse and manage apps across the selectable Suns. It also works independently on supported Linux distributions and Windows.

**Current release:** Sunshine Store 0.12.18, using UNI 0.8.9. Arch packages are available as `uni-pkg-git` and `sunshine-store-git`.

![Home](screenshots/store-home.png)

**Website:** [tak0dan.github.io/sunshine-store](https://tak0dan.github.io/sunshine-store/): try the layouts and themes,
and get the install commands.

## A front end for UNI
Sunshine Store draws; [**UNI**](https://github.com/tak0dan/UNI-pkg-manager) does the work. Its engine owns the catalogue and
search, every package source, the queue's commands, the privileged helper, add-ons, widgets, profiles, news, icons and
the terminal store. The store itself is the window: layouts, themes and the pages that show what the engine offers (and
the place where future add-ons plug in). Installing the store installs UNI first: on Arch the build produces two
packages, `uni-pkg-git` and `sunshine-store-git`; on Windows the installer sets up UNI and then adds the window.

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
Eighteen themes with their own background art, card shapes, buttons and heading fonts, under *Settings → Worlds*. They work
with every layout. Twelve use supplied artwork (`src/art/`): Cyberpunk 2077, New World: Aeternum, It Takes Two, Outward,
Valheim, Arch Linux, **Lofi Kohana**, Abstract Flower, Sunshine OS, Space Nebula and the two deserts. The other six draw their
backgrounds in code (`src/skins.py`). The Cyberpunk 2077, It Takes Two, Outward and Valheim wallpapers depict characters,
vehicles or scenes of those games. The New World, It Takes Two, Outward, Valheim and Lofi Kohana artwork is AI-generated. Game themes are unofficial fan styling; all trademarks belong to their owners. Nicer
fonts are used when installed (for example Rajdhani, Cinzel, Monocraft, Oswald, IM Fell English); otherwise a similar
installed font is used.

| Cyberpunk 2077 | The Witcher 3: Bestiary |
|---|---|
| ![Cyberpunk](screenshots/world-cyberpunk.png) | ![Monster Hunter's Journal](screenshots/world-witcher.png) |
| **Hob: The Old World** | **It Takes Two** |
| ![Hob: The Old World](screenshots/world-hob.png) | ![It Takes Two](screenshots/world-it-takes-two.png) |
| **New World: Aeternum** | **Scout Camp** (Plast) |
| ![New World: Aeternum artwork](src/art/new-world.jpg) | ![Scout Camp](screenshots/world-plast.png) |
| **Hybrid Noise** (Linkin Park) | **Arch Linux** |
| ![Hybrid Noise](screenshots/world-linkin-park.png) | ![Arch](screenshots/world-arch.png) |
| **Sunshine OS** | **EndeavourOS** |
| ![Sunshine OS](screenshots/world-sunshine-os.png) | ![EndeavourOS](screenshots/world-endeavouros.png) |
| **Minecraft** | **Valheim** |
| ![Minecraft](screenshots/world-minecraft.png) | ![Valheim](screenshots/world-valheim.png) |
| **Outward** | |
| ![Outward](screenshots/world-outward.png) | |

| **Abstract Flower** | **Space Nebula · Rosé Pine Moon** |
|---|---|
| ![Abstract Flower](screenshots/world-abstract-flower.png) | ![Space Nebula](screenshots/world-space-nebula.png) |
| **Lofi Kohana** | |
| ![Lofi Kohana](screenshots/world-lofi-kohana.png) | |
| **Desert Planet** | **Desert Duality** |
| ![Desert Planet](screenshots/world-desert.png) | ![Desert Duality](screenshots/world-desert-duality.png) |

## In the terminal
`sunshine-store-tui` (also `sunshine-store --tui`, or `uni store`) is the whole store without a window: categories,
search, installed, updates, queue, add-ons, news, favourites, profiles and settings. Keys: `/` search, `a` queue,
`i` install, `f` favourite, `u` update all, `q` quit. Commands run in your terminal, so password prompts work as usual.
On Arch the package brings `python-textual` with it.

![Terminal: categories](screenshots/tui-explore.png)

| An app | Add-ons |
|---|---|
| ![Terminal: app details](screenshots/tui-detail.png) | ![Terminal: add-ons](screenshots/tui-addons.png) |

## New in 0.12.18
- **Undo button.** After a run that wrote an undo script, the terminal panel offers it as a button.

## New in 0.12.17
- **UNI 0.8.9 compatibility.** The current Store package requires UNI 0.8.9 or newer: queue steps are double checked and get an undo script, and the Microsoft Store row says why it is unavailable.

## New in 0.12.16
- **UNI 0.8.8 compatibility.** The current Store package requires UNI 0.8.8 or newer.

## New in 0.12.10–0.12.15
- **UNI 0.8.7.** Store 0.12.15 shared its source settings with the `uni` and `sunstore` commands.
- **Install conflict choices.** When a file is already owned by another package, choose how to resolve the conflict before the install continues.
- **More on the home page.** Browse category sections and popular Flathub and AppImage apps. *All News* opens headlines and full articles from supported project feeds.
- **New World: Aeternum theme.** Added to the illustrated worlds in *Settings → Worlds*.

## New in 0.12.4
- **Review AUR build files.** Sunshine Store shows the recipe files and maintainer information before an AUR package is built and installed.

## New in 0.12.2
- **Sharper theme icons.** App icons and navigation symbols use two flat theme colours; Cyberpunk uses near-black and hazard yellow.
- **Reliable terminal password prompts.** Terminal commands clear stale askpass settings, including ones reintroduced by shell startup files.

## New in 0.12.1
- **Readable theme icons.** App icons and navigation symbols use two theme colours, including cyan and yellow together in Cyberpunk.
- **Install from a queue.** Package detail pages send installs and removals to the queue so new users can review the plan before applying it. AUR installs no longer stop at the PKGBUILD review pager.
- **More reliable terminal commands.** Stale askpass paths are cleared, and typed commands are displayed as entered.

## New in 0.12.0
- **npm, pnpm and pip packages** are searchable and installable on Windows, Linux and macOS when their native command-line tools are available. npm and pnpm use dedicated per-user prefixes; each pip package gets its own virtual environment, so Store installs never write into the system Python and work with PEP 668. npm and pnpm search the npm Registry. PyPI has no supported general search API, so pip search checks the exact project name you enter.
- **Package commands stay user-level.** Remove language packages from Installed, and use *Update all* for the managed npm/pnpm prefixes and pip environments. Add the npm/pnpm bin folders to your shell `PATH` if you want to run installed command-line tools outside Sunshine Store.

## New in 0.11.3
- **Linux downloads are easier to find.** The website has install commands for Debian/Ubuntu, Fedora, and openSUSE as well as Arch and Windows.
- **Clearer catalogue refresh details.** Scheduled catalogue refresh uses a Linux systemd user service; Windows refreshes from the app without that service.
- **Linux CI coverage.** CI checks the store against its minimum UNI release and exercises the Linux installer in a temporary home with fake package tools.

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
- **Optional Linux background service** keeps the catalog fresh: the systemd user service runs every **5 hours of active use** or every **36 hours** in
  total, whichever comes first. Turn it on or off in *Settings*. On-demand refresh remains available on Linux and Windows; Settings shows each source's
  freshness (available / stale / unavailable). If Flathub or the AUR is down, its last indexed data stays searchable.
- **Package sources, colour-coded frames:** each source has its own frame; **green = installed**. You choose the source order.
- **Interests on first launch** (games, music, design, study, coding...) decide which shelves the Home page shows.
- **The install command is always visible** and copyable, and it changes with the source you pick.
- **Linked terminal.** A terminal at the bottom (toggle with Ctrl+`) runs every install and removal, with full colour
  output and live progress, and answers prompts typed into it. Drag its top edge to resize it; the height is remembered.
- **Theme changer.** 20 base colour themes in *Settings → Appearance*, applied instantly: three calm Sunshine themes from the Sunshine OS
  wallpapers (the default, *Sunshine Dusk*, is navy and soft gold) and 17 palettes from the Ingama Textil theme set.
  The separate Worlds collection is described above.
  *Build a theme from a wallpaper…* makes a palette from any image. Text contrast is checked so every theme stays readable.
- **Flathub-style install dropdown.** The arrow next to *Get* opens *Manual Install* and *Run* boxes with copy icons, plus the other places to get the app.
- **Update all** button in the header bar: native packages, desktop sources, and managed language packages in one go, in the terminal below. The *Updates* page lists what is pending and shows a count.
- **Choose your sources.** In search, toggle any mix of available system, desktop, JavaScript and Python sources; the choice is remembered.
- **Windows apps and games.** A *Windows* page with a drag-and-drop area runs an installer with Wine (or Proton through umu-launcher) in the terminal, one prefix per program, then creates the menu entry. Anything installed with Wine, Proton or Steam (via the `steam-shortcuts` tool) shows up in the catalog and can be run or removed.
- Related versions (`-bin`, `-git`, ...) from the AUR on every product page.

![Search](screenshots/store-search.png)
![Product page](screenshots/store-detail.png)
![Terminal](screenshots/store-terminal.png)
![Themes](screenshots/store-themes.png)

## Install

### npm, pnpm and pip packages

Install the native tools first, then enable their sources in *Settings → Sources*. Sunshine Store installs npm and pnpm packages into a dedicated user prefix (`%LOCALAPPDATA%\uni\language-packages` on Windows or `$XDG_DATA_HOME/uni/language-packages` on Linux/macOS, falling back to `~/.local/share`). It does not need administrator or root access. These prefixes are not added to your shell profile; on Windows add the `npm` prefix and `pnpm\bin` to `PATH`, and on Linux/macOS add `npm/bin` and `pnpm/bin`, if you want to launch installed commands outside the Store.

Pip lookup uses the exact project name through PyPI's supported JSON metadata endpoint. Pip installs create one virtual environment per package beneath `.../uni/language-packages/pip/`, avoiding system Python writes and PEP 668 restrictions. The Store can list, update, and remove those environments.

On Windows, install Node.js LTS (which includes npm) with PowerShell: `winget install --id OpenJS.NodeJS.LTS --exact`; then install pnpm with `npm install --global pnpm`. Python's pip is available through the installed Python launcher (`py -m pip`).

On Linux, use the distribution's package manager to install Node.js/npm and Python/pip, then enable pnpm with `corepack enable` or install it through npm. On macOS, install Node.js with Homebrew (`brew install node`), enable pnpm with `corepack enable`, and use the Python installation's `python3 -m pip`. Sunshine Store itself currently has Linux and Windows installers; on macOS, run it from a supported Python/UNI checkout.

**Windows 10 / 11** (PowerShell, no administrator rights):

```powershell
irm https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.ps1 | iex
```

**Arch Linux and its derivatives**: `yay -S sunshine-store` (the AUR package is updated at each release)

**Debian, Ubuntu, Fedora, openSUSE and their derivatives** (run it again to update):

```sh
curl -fsSL https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.sh | sh
```

Installing and updating go from release tags only, never go back to an older release by themselves, and
switch to the new version only when it is ready.

**Update check.** Outside Arch (where your AUR helper does it) the store looks once a day for a newer
release tag and tells you; you update with the button in the store. It is a systemd user timer
(`sunshine-store-update.timer`), an XDG autostart entry where there is no systemd, and a scheduled task
on Windows. It never installs anything by itself. Turn it off with the setting "Look for updates", or run
the installer with `SUNSTORE_NO_UPDATE_CHECK=1` (remembered for later updates; `=0` brings it back).
On Linux, remove it by hand with `systemctl --user disable --now sunshine-store-update.timer` or by deleting
`~/.config/autostart/sunshine-store-update.desktop`.

**Windows installer as a program.** `SunshineStoreSetup.exe` installs and updates: run it again to update,
`--check` only looks, `--repair` reinstalls. It asks before it changes
anything (`--yes --quiet` for unattended use). It fetches the newest release's `install.ps1`, which installs
Python if it is missing. The program is **not code-signed**, so Windows SmartScreen will warn. Build it
yourself with `sh windows/updater/build.sh` (Docker or Podman).

After changing themes, layouts or screenshots, rebuild the website with `python3 tools/build-site.py`.
From source: install [UNI](https://github.com/tak0dan/UNI-pkg-manager) first, then `sudo make install` here.
Developing: clone UNI next to this repository (or set `UNI_PATH`); the window uses that checkout. Tests: `make test`.

Tested in clean Debian 13, Fedora and openSUSE Tumbleweed containers (installation, catalogue, installing and removing
a package through the helper, and the window starting offscreen).

On Arch it needs `python-pyqt6`, `polkit`; recommended: `libjxl` (repo app icons), `paru` or `yay` (AUR installs), `flatpak`, `wine` (Windows apps), `pacman-contrib` (update counts),
`archlinux-appstream-data`, `inter-font`, `ttf-cormorant`. Snap results appear only when `snapd` is installed.
Enable the background catalogue refresh: `systemctl --user enable --now uni-catalog.timer` (or use Settings).

## Language
The store (window and terminal) is available in English, Ukrainian, Spanish and French. The language follows the system locale;
change it in *Settings → Behaviour → Language* or with `SUNSHINE_STORE_LANG=fr` (`en`, `uk`, `es`, `fr`). Text without a translation is shown in English.
Translations: `src/catalog_uk.py`, `src/catalog_es.py`, `src/catalog_fr.py` (English text → translation); `python3 tools/i18n-keys.py` lists every text, and `tests/test_i18n.py` checks them.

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
