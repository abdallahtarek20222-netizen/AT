#!/usr/bin/env bash
# Build the AT Gaming ISO.
#   - On Debian/Ubuntu: run as root (or it will call sudo).
#   - Anywhere with Docker (Windows/macOS/other Linux): it builds inside a Debian 13 container.
# Result: ./out/AT-Gaming-V0.3-amd64.iso  (+ .sha256)
set -euo pipefail
cd "$(dirname "$0")"
NAME="AT-Gaming-V0.3-amd64"
DEPS="live-build debootstrap squashfs-tools xorriso isolinux syslinux-common grub-pc-bin grub-efi-amd64-bin mtools dosfstools ca-certificates curl"

normalize() {  # zip/git on Windows loses exec bits and may add CRLF line endings
  grep -rIl $'\r' auto config build.sh 2>/dev/null | xargs -r sed -i 's/\r$//'
  chmod +x build.sh auto/* config/hooks/live/*.hook.chroot \
           config/includes.chroot/usr/local/bin/* config/includes.chroot/opt/at-gaming/launcher/server.py
}

build_here() {
  normalize
  apt-get update
  apt-get install -y --no-install-recommends $DEPS
  lb clean || true
  lb config
  lb build
  ISO="$(ls -1 ./*.iso | head -n1)"
  mkdir -p out
  mv "$ISO" "out/$NAME.iso"
  (cd out && sha256sum "$NAME.iso" > "$NAME.iso.sha256")
  echo "ISO ready: out/$NAME.iso"
}

if [ "${1:-}" = "--inside" ]; then
  build_here
elif [ -f /etc/debian_version ] && [ "$(id -u)" -ne 0 ]; then
  exec sudo -E "$0" "$@"
elif [ -f /etc/debian_version ]; then
  build_here
elif command -v docker >/dev/null 2>&1; then
  mkdir -p out
  # Build on the container's own filesystem (bind mounts break debootstrap), copy the ISO out.
  docker run --rm --privileged -e GITHUB_TOKEN="${GITHUB_TOKEN:-}" \
    -v "$PWD":/src:ro -v "$PWD/out":/out debian:trixie bash -c '
      set -e
      apt-get update && apt-get install -y --no-install-recommends rsync >/dev/null
      rsync -a --exclude out --exclude .git /src/ /work/
      cd /work && ./build.sh --inside
      cp out/* /out/'
else
  echo "Need Debian/Ubuntu or Docker. See docs/BUILD-AND-TEST.md (VM or GitHub Actions)." >&2
  exit 1
fi
