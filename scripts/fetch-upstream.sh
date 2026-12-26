#!/usr/bin/env bash
# Download the pinned upstream sources into upstream/. See docs/SOURCES.md.
# Usage: fetch-upstream.sh [sources|kernel|images|all]   (default: sources)
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p upstream

fetch_repo() { # repo commit
  local dir="upstream/${1##*/}"
  [ -d "$dir/.git" ] || git init -q "$dir"
  git -C "$dir" config core.autocrlf false # Windows Git would alter the patches
  git -C "$dir" fetch -q --depth 1 "https://github.com/$1" "$2"
  git -C "$dir" -c advice.detachedHead=false checkout -q "$2"
  echo "OK $1 @ ${2:0:12}"
}

fetch_file() { # url sha256 name
  local out="upstream/images/$3"
  mkdir -p upstream/images
  if ! echo "$2  $out" | sha256sum -c --status 2>/dev/null; then
    curl -fL --retry 3 -o "$out.part" "$1"
    echo "$2  $out.part" | sha256sum -c --status || { rm -f "$out.part"; echo "BAD CHECKSUM $3" >&2; exit 1; }
    mv "$out.part" "$out"
  fi
  echo "OK $3"
}

sources() {
  fetch_repo Atomicxam/sm-t220-linux 817cab77c096faf0bf4054bb248c98d4cf2ba570
  fetch_repo srnoth/galaxy-tab-a7-lite-lineageos 4fc50c40c2d2da0ead101d969a9d46d1b52c8fa9
  fetch_repo bkerler/mtkclient f591dcffa90684ea6e6973c373dd06a8a0a5c640
  fetch_repo 1BB3/watch-dogs 3f89924c1c2ec902df6882fa64df71316a65b7aa
}

kernel() {
  fetch_repo gta7lite/android_kernel_samsung_mt6765 90c3c5636a718492983ebda5614184633973685a
}

images() {
  local gh=https://github.com
  local alpha=$gh/antonzv1506-art/postmarketos-samsung-gta7lite/releases/download/v0.2-alpha
  local fox=OrangeFox-R12.0_OneUI6-Unofficial-gta7lite.img
  fetch_file "$alpha/boot.img" 63859a1efe239447c62614744fb876636a161a397ebc727878a12a5e394e830a alpha-boot.img
  fetch_file "$gh/ArchFinder/SM-T225-Recoveries/releases/download/OrangeFoxR12v1/$fox" \
    d1d89b59b2aaeee0a93d07e3db0822c8d5b4795e4c2252a4c2f7916def80962c recovery-orangefox.img
  fetch_file "$alpha/rootfs.img.xz" 8525b6fadcea4b46b3efb4a56896f34172b80cbcdf7d64e450d80acd423ccf81 alpha-rootfs.img.xz
}

case "${1:-sources}" in
  sources|kernel|images) "${1:-sources}" ;;
  all) sources; kernel; images ;;
  *) echo "Usage: $0 [sources|kernel|images|all]" >&2; exit 2 ;;
esac
