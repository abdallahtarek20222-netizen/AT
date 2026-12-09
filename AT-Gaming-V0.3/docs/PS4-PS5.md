# PS4 / PS5

* **PS4:** shadPS4 (https://github.com/shadps4-emu/shadPS4), downloaded by `at-install-emulators` as `shadps4` (SDL, used by the launcher)
  and `shadps4-qt` (GUI, use it to install `.pkg` files and set options). Experimental: only some games are playable, and it needs a
  modern GPU with good Vulkan support. Check their compatibility list before expecting a title to work.
* **PS5:** there is no emulator capable of running PS5 games. The "PS5 / PS4" tile only launches PS4 titles.
* Put installed PS4 game folders (each containing `eboot.bin`) in `~/ROMs/ps4/`. The launcher reads the title and icon from `sce_sys/`.
* The launcher runs `shadps4 -g <path to eboot.bin>`. If a newer shadPS4 changes that flag, edit `systems.json` (or `~/.config/at-gaming/systems.json`).
* Games and firmware modules must come from your own console.
