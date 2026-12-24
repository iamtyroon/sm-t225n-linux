#!/bin/sh
# Build the SM-T225 kernel in the environment made by setup-build-env.sh. Run as root in Alpine.
# Usage: build-kernel.sh [stock|linux]
#   stock  unmodified kernel (proves the toolchain works)
#   linux  with kernel/*.patch and kernel/linux.config, plus Wi-Fi/Bluetooth modules (default)
set -eu

REPO=$(cd "$(dirname "$0")/.." && pwd)
ROOT=/opt/t225-build
COMMIT=90c3c5636a718492983ebda5614184633973685a # keep in step with docs/SOURCES.md
VARIANT=${1:-linux}
case "$VARIANT" in stock|linux) ;; *) echo "Usage: $0 [stock|linux]" >&2; exit 2 ;; esac

mountpoint -q "$ROOT/proc" || mount -t proc proc "$ROOT/proc"
mountpoint -q "$ROOT/dev" || mount --bind /dev "$ROOT/dev"
rm -rf "$ROOT/tmp/port" && mkdir -p "$ROOT/tmp/port"
cp "$REPO"/kernel/* "$ROOT/tmp/port/"

chroot "$ROOT" env COMMIT="$COMMIT" VARIANT="$VARIANT" bash -eu -c '
  export PATH=/opt/clang-r416183b/bin:$PATH
  mkdir -p /src/kernel
  cd /src/kernel
  [ -d .git ] || git init -q .
  git cat-file -e "$COMMIT^{commit}" 2>/dev/null ||
    git fetch --depth 1 https://github.com/gta7lite/android_kernel_samsung_mt6765 "$COMMIT"

  SRC=/src/$VARIANT OUT=/out/$VARIANT
  git worktree prune
  [ -d "$SRC" ] || git worktree add -q --detach "$SRC" "$COMMIT"
  cd "$SRC"
  git reset -q --hard "$COMMIT" && git clean -fdxq
  mkdir -p "$OUT"
  set -- O="$OUT" ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- CLANG_TRIPLE=aarch64-linux-gnu-

  if [ "$VARIANT" = stock ]; then
    make "$@" gta7lite_defconfig
    nice -n 19 make -j"$(nproc)" "$@" Image.gz dtbs
  else
    git apply --whitespace=nowarn /tmp/port/*.patch
    make "$@" gta7lite_defconfig
    scripts/kconfig/merge_config.sh -m -O "$OUT" "$OUT/.config" /tmp/port/linux.config
    make "$@" olddefconfig
    grep -E "^(CONFIG|# CONFIG)" /tmp/port/linux.config | while read -r line; do
      grep -qxF "$line" "$OUT/.config" || echo "NOT APPLIED: $line"
    done
    nice -n 19 make -j"$(nproc)" "$@" Image.gz dtbs modules
    rm -rf "$OUT/modules"
    make "$@" INSTALL_MOD_PATH="$OUT/modules" INSTALL_MOD_STRIP=1 modules_install
    find "$OUT/modules" -name "*.ko" -exec ls -l {} +
  fi
  ls -l "$OUT/arch/arm64/boot/Image.gz" "$OUT/arch/arm64/boot/dts/mediatek/mt6765.dtb"'
