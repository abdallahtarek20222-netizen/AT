# Build and test checklist

## Build
- Debian 13 amd64 (or Docker / GitHub Actions) with internet access; `sudo ./build.sh`.
- The build downloads emulators (GitHub, buildbot.libretro.com). Failures there are logged but do not stop the build;
  check the log for `[at-install] FAILED` and `optional package not installed`.
- Verify the ISO with `sha256sum -c out/*.sha256`.

## Smoke test in a VM (QEMU/VirtualBox, 4 GB RAM, 3D acceleration on)
- [ ] BIOS boot and UEFI boot both reach the launcher without a login prompt
- [ ] Launcher tiles render, keyboard and gamepad navigation work
- [ ] `Settings → Hardware Report` shows the GPU; `vulkaninfo --summary` lists a device
- [ ] `Settings → Download / Update Emulators` succeeds with network
- [ ] A test ROM per system starts (homebrew/own dumps only)

## Installer and branding (VM first)
- [ ] Settings → Install to Disk opens the installer; it shows only "AT Gaming" (no distribution name)
- [ ] Install in BIOS mode and in UEFI mode; reboot without the USB; the system signs in and opens the launcher
- [ ] Boot menus (USB and installed disk) show "AT Gaming"; the installed boot menu is hidden
- [ ] Games copied to `~/ROMs` survive a reboot; `Install PC Gaming` works and Steam starts
- [ ] A test `.exe` in `~/ROMs/pc/<folder>/` starts through Wine
- [ ] `grep -r` the build log for `WARNING: Calamares` / `optional package not installed`

## Real hardware
- [ ] Intel, AMD, and each supported NVIDIA model; hybrid GPU routing (`DRI_PRIME=1`)
- [ ] Wi-Fi, Ethernet, audio (HDMI + analog), Bluetooth controllers, USB drives, suspend/resume
- [ ] RPCS3 with lawful firmware, PCSX2 with your BIOS, shadPS4 with a game you dumped yourself
- [ ] Do not call it release-ready until these pass.

## If a build fails
Run `./build.sh` again and send the last 50 lines of `build.log`. Typical causes: a renamed package in
`config/package-lists/at-gaming.list.chroot` (move it to `optional-packages.txt`), a full disk, or no network in the chroot.
