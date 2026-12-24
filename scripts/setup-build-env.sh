#!/bin/sh
# Create a Debian 11 build environment in /opt/t225-build. Run as root in Alpine (WSL works).
# Debian 11 is used because this 4.19 kernel needs Python 2 and Google's prebuilt Clang needs glibc.
set -eu

ROOT=/opt/t225-build
CLANG=clang-r416183b # 12.0.5, the version recorded in gta7lite_defconfig
CLANG_URL=https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+archive/refs/heads/android12-release/$CLANG.tar.gz

apk add --no-progress debootstrap curl tar gzip util-linux

if [ ! -f "$ROOT/.base-ready" ]; then
  mkdir -p "$ROOT"
  debootstrap --variant=minbase --include=ca-certificates bullseye "$ROOT" https://deb.debian.org/debian
  touch "$ROOT/.base-ready"
fi

cp /etc/resolv.conf "$ROOT/etc/resolv.conf"
mountpoint -q "$ROOT/proc" || mount -t proc proc "$ROOT/proc"
mountpoint -q "$ROOT/dev" || mount --bind /dev "$ROOT/dev"

chroot "$ROOT" env DEBIAN_FRONTEND=noninteractive sh -c '
  apt-get update -q
  apt-get install -qy --no-install-recommends git make gcc libc6-dev bc bison flex \
    libssl-dev libelf-dev python2 python3 perl cpio kmod rsync xz-utils lz4 patch \
    gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu libncurses5 file device-tree-compiler
  ln -sf /usr/bin/python2 /usr/local/bin/python'

if [ ! -x "$ROOT/opt/$CLANG/bin/clang" ]; then
  mkdir -p "$ROOT/opt/$CLANG"
  curl -fL --retry 3 -o "$ROOT/opt/$CLANG.tar.gz" "$CLANG_URL"
  tar -xzf "$ROOT/opt/$CLANG.tar.gz" -C "$ROOT/opt/$CLANG"
  rm "$ROOT/opt/$CLANG.tar.gz"
fi

chroot "$ROOT" "/opt/$CLANG/bin/clang" --version
echo "READY $ROOT"
