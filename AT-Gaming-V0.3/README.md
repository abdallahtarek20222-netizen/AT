# AT Gaming V0.3 — build kit

A console-style gaming system, built with Debian 13 (Trixie) `live-build`. It boots from an ISO (BIOS + UEFI), can be **installed on the disk**
(Settings → Install to Disk), and starts straight into a controller-friendly launcher (tile UI).

**Naming:** the product is shown to users only as "AT Gaming". The words "Linux", "OS" and "Debian" are removed from the launcher, boot animation,
boot menus, installer branding, login prompt and system name (`/etc/os-release`). This README is for the person building it, so it still says what it is built on.
License notices of the included free software stay inside the image (`/usr/share/doc`), as the licenses require.

**Status:** this kit has *not* been built or boot-tested on real hardware yet (see `docs/BUILD-AND-TEST.md`).
The launcher (UI + backend) and the scripts were tested separately; the ISO build itself needs a Debian 13 / Docker / GitHub Actions run.

## What is inside
| Part | What it does |
|---|---|
| `auto/`, `config/package-lists`, `config/hooks/live` | live-build setup: Debian 13, Xorg + openbox, Mesa/Vulkan, firmware, PipeWire, Chromium (kiosk) |
| `config/includes.chroot/opt/at-gaming/launcher` | the launcher: Python backend (`server.py`, stdlib only) + web UI (`web/`), keyboard + gamepad |
| `systems.json` | systems, ROM extensions and the emulator command for each one (edit to taste) |
| `usr/local/bin/at-install-emulators` | downloads shadPS4, RPCS3, PCSX2 and libretro cores from their official releases |
| `usr/local/bin/at-session` + `xsessions/at-gaming.desktop` | auto-login straight into the launcher |
| `usr/share/plymouth/themes/at-gaming` | animated boot splash (pulsing logo + loader). Replace the PNGs to restyle it |

## Emulators
| Tile | Emulator | Notes |
|---|---|---|
| PS5 / PS4 | shadPS4 | PS4 only. **No PS5 emulator exists**; PS5-only games cannot run. PS4 support is experimental and needs a strong GPU (Vulkan). |
| PS3 | RPCS3 | needs PS3 firmware from Sony (`PS3UPDAT.PUP`) |
| PS2 | PCSX2 | needs your own PS2 BIOS |
| PS1 / PSP | RetroArch cores (`pcsx_rearmed`, `ppsspp`) | |
| Nintendo | RetroArch cores (`fceumm`, `snes9x`, `mupen64plus_next`, `mgba`) | |
| PC Games | Wine (`.exe`), Steam + Proton, Lutris, Heroic | see *Windows games* below |

No games, BIOS, firmware, keys or console logos/artwork are included. Emulator binaries are downloaded at build time
from the projects' own release pages (they are GPL, except where noted in their repos). DuckStation is deliberately
**not** bundled because its license forbids redistribution.

## Build the ISO
Pick one:

1. **GitHub Actions (no Debian needed):** push this folder to a GitHub repo → *Actions → Build AT Gaming ISO → Run workflow* → download the artifact.
2. **Docker** (Windows/macOS/Linux): `./build.sh` (builds in a Debian 13 container, ISO ends up in `out/`).
3. **Debian 13 / Ubuntu machine or VM** (≥ 40 GB free, internet): `sudo ./build.sh`.

Result: `out/AT-Gaming-V0.3-amd64.iso` (+ `.sha256`). Expect 2–4 GB with the emulators embedded.
For a small ISO delete `config/hooks/live/030-at-emulators.hook.chroot` and run `at-install-emulators` after boot (Settings → Download / Update Emulators).

Test in a VM first (UEFI + BIOS), then write to USB with Rufus (DD mode) / balenaEtcher / `dd`.

## Install to disk (games are kept)
Boot the ISO → Settings → **Install to Disk** (Calamares installer: language, disk, user). After the installation:
* everything (games in `~/ROMs`, Steam/Lutris/Heroic libraries, Wine prefixes, saves, favorites) stays on the disk;
* the system signs in automatically and opens the launcher (`sudo touch /etc/at-gaming/no-autologin` for a normal login screen);
* leave plenty of space: Steam games are large. For a separate games disk, use manual partitioning in the installer and mount it on `/home`.
BIOS and UEFI are supported; **Secure Boot must be off** (the boot loader is not signed).

## Windows games (.exe)
There is no "emulator" for Windows: Wine/Proton translate Windows calls to the system, so speed is close to native (a Vulkan-capable GPU is needed for DirectX 11/12 games).
* **Plain `.exe`:** put the game folder in `~/ROMs/pc/`. It shows in *PC Games*; each game gets its own Wine prefix. Wine and 32-bit support are in the image (best effort, see `optional-packages.txt`).
* **Steam (Proton), Lutris, Heroic (Epic/GOG):** Settings → **Install PC Gaming** (needs internet; installs for the user from Flathub, kept on the disk). They then appear as entries in *PC Games*. Steam opens in its Big Picture (controller) mode.
* **NVIDIA cards:** Settings → **Install NVIDIA Driver** (installed system only).
* Not supported: games with kernel-level anti-cheat (many online shooters), and some DRM titles.

## Using it
* Games go in `~/ROMs/<system>/` (`ps4 ps3 ps2 ps1 psp nintendo pc`), or on any USB drive that has a `ROMs/` folder
  or is labelled `AT_ROMS`. PS4/PS3 games are game *folders* (PS4: contains `eboot.bin`).
* Covers: `<game>.png` next to the ROM or in a `media/` folder (PS4/PS3 use the game's own icon).
* Your own hero artwork: put `hero.jpg` in `~/.config/at-gaming/`.
* Keyboard: arrows, Enter = A, Esc = B, M = menu, F = favorite. Gamepad: D-pad/stick, A, B, Y (favorite), Start (menu), LB/RB.
* Running from the USB (without installing) forgets everything on reboot. Install to disk to keep games.
* Override or add systems in `~/.config/at-gaming/systems.json`.

## Known gaps (V0.3)
* Not boot-tested; GPU/audio/Wi-Fi/controller behaviour per machine is unverified.
* Boot splash is Plymouth (shown after the kernel starts); the first GRUB/isolinux menu screen is still the stock one. The Plymouth script was not run on real boot here.
* The installer (Calamares + branding hook) was written without being run. Test *Install to Disk* in a VM (BIOS and UEFI) before relying on it. If the package names in `optional-packages.txt` are missing, the build log says so.
* Windows games: Wine/Proton behaviour is per game; Steam/Lutris/Heroic are downloaded on demand and were not run here.
* Controller button to quit an emulator is not configured (use each emulator's hotkeys or Alt+F4 with a keyboard).
* shadPS4 / RPCS3 / PCSX2 command-line flags in `systems.json` follow their documented options but were not run here; adjust if a release changes them.
* NVIDIA proprietary driver is not included (see `docs/GRAPHICS.md`).
