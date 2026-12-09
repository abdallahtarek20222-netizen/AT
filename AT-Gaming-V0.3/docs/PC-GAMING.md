# Windows / PC games
* Wine runs plain `.exe` files from `~/ROMs/pc/<game folder>/` (one prefix per folder in `~/.local/share/at-gaming/prefixes`).
  Mono/Gecko pop-ups are disabled so a controller cannot get stuck; install `.NET` runtimes with `winetricks` from the Terminal in Settings if a game needs them.
* Steam, Lutris and Heroic are installed per user from Flathub by Settings → Install PC Gaming (`at-install-pcgaming`).
  In Steam enable *Steam Play for all other titles* to use Proton.
* For NVIDIA GPUs run Settings → Install NVIDIA Driver, then restart.
* Better compatibility for a stubborn game: install it through Lutris or Heroic, which manage their own Wine/Proton builds.
