#!/bin/sh
# Build the tablet image with pmbootstrap, after build-kernel.sh linux. Run as root in Alpine (WSL works).
# Usage: build-image.sh [packages|install|apps|finish|all]   (default: all)
# The result, its password and its SSH key go to $OUT, outside this repo. Never publish them.
set -eu

REPO=$(cd "$(dirname "$0")/.." && pwd)
OUT=${OUT:?folder for the image, outside the repo}
KERNEL=/opt/t225-build/out/linux
PMOS=/opt/pmos
PMAPORTS_BRANCH=v26.12
PMAPORTS_COMMIT=c1ee6478d9693db31d447423e9202990924b6336 # keep in step with docs/SOURCES.md
FIRMWARE_COMMIT=673d7bc6a0d1fb9ed0fea0dc71c59b898902c1d1
FIRMWARE_URL=https://raw.githubusercontent.com/gta7lite/proprietary_vendor_samsung_mt6765-common/$FIRMWARE_COMMIT/proprietary/vendor/firmware
OURS="bubblewrap-old firmware-samsung-gta7lite linux-samsung-gta7lite device-samsung-gta7lite suwayomi postmarketos-ui-tablet"
CHROOT=$PMOS/work/chroot_rootfs_samsung-gta7lite

pmb() { pmbootstrap --as-root -y -c "$PMOS/pmbootstrap.cfg" -w "$PMOS/work" -p "$PMOS/pmaports" "$@"; }

packages() {
  apk info -e pmbootstrap git openssh-keygen flatpak e2fsprogs >/dev/null || apk add --no-progress pmbootstrap git openssh-keygen flatpak e2fsprogs
  [ -d "$PMOS/pmaports" ] || git clone -q --depth 1 -b "$PMAPORTS_BRANCH" https://gitlab.nura.eco/nura/pmaports.git "$PMOS/pmaports"
  git -C "$PMOS/pmaports" rev-parse -q --verify origin/main >/dev/null ||
    git -C "$PMOS/pmaports" fetch -q --depth 1 origin main:refs/remotes/origin/main # pmbootstrap reads its list of releases there
  [ "$(git -C "$PMOS/pmaports" rev-parse HEAD)" = "$PMAPORTS_COMMIT" ] || echo "NOTE: pmaports is newer than the version this was tested with"

  mkdir -p "$OUT/firmware"
  (cd "$OUT/firmware" && [ -s wifi.cfg ] || for f in Himax_copper_hsd_firmware.bin Himax_gx_hsd_firmware.bin Himax_hsd_firmware.bin Himax_hy_mdt_firmware.bin \
      Himax_mdt_firmware.bin WIFI_RAM_CODE_soc1_0_1_1.bin WMT_SOC.cfg txpowerctrl.cfg aw87xxx_acf.bin awinic_params.bin soc1_0_patch_mcu_1_1_hdr.bin \
      soc1_0_ram_bt_1_1_hdr.bin soc1_0_ram_mcu_1_1_hdr.bin soc1_0_ram_wifi_1_1_hdr.bin BT_FW.cfg wifi.cfg; do
    wget -q "$FIRMWARE_URL/$f"
  done)

  for p in $OURS; do
    case $p in device-*|firmware-*|linux-*) to=device/testing ;; *) to=main ;; esac
    rm -rf "$PMOS/pmaports/$to/$p" && cp -r "$REPO/pmos/$p" "$PMOS/pmaports/$to/"
  done
  # while charging, the tablet never stops sending events, and waiting for them all takes two minutes
  sed -i 's/udevadm settle$/udevadm settle --timeout=5/' "$PMOS/pmaports/main/postmarketos-initramfs/init_functions_2nd.sh"
  sed -i 's/^pkgrel=.*/pkgrel=50/' "$PMOS/pmaports/main/postmarketos-initramfs/APKBUILD" # so ours is newer than the stock one

  k=$(mktemp -d)
  cp "$KERNEL/arch/arm64/boot/Image.gz" "$KERNEL/arch/arm64/boot/dts/mediatek/mt6765.dtb" "$KERNEL/include/config/kernel.release" "$k/"
  cp -r "$KERNEL/modules/lib/modules" "$k/modules" && rm -f "$k"/modules/*/build "$k"/modules/*/source
  tar -czf "$PMOS/pmaports/device/testing/linux-samsung-gta7lite/kernel.tar.gz" -C "$k" .
  tar -czf "$PMOS/pmaports/device/testing/firmware-samsung-gta7lite/firmware.tar.gz" -C "$OUT" firmware
  tar -czf "$PMOS/pmaports/main/postmarketos-ui-tablet/shell.tar.gz" --exclude=__pycache__ -C "$REPO" shell
  rm -rf "$k"

  [ -f "$OUT/ssh_key" ] || ssh-keygen -q -t ed25519 -N "" -C tablet -f "$OUT/ssh_key"
  [ -s "$OUT/password.txt" ] || shuf -i 100000-999999 -n 1 >"$OUT/password.txt"
  cat >"$PMOS/pmbootstrap.cfg" <<EOF
[pmbootstrap]
aports = $PMOS/pmaports
work = $PMOS/work
device = samsung-gta7lite
ui = tablet
user = tablet
hostname = tablet
extra_packages = nano
extra_space = 2600
boot_size = 512
is_default_channel = False
locale = en_GB.UTF-8
timezone = ${TIMEZONE:-GMT}
ssh_keys = True
ssh_key_glob = $OUT/ssh_key.pub
service_manager = openrc

[providers]

[mirrors]
EOF
  mkdir -p "$PMOS/work"
  [ -s "$PMOS/work/version" ] || echo "${WORK_VERSION:-9}" >"$PMOS/work/version"
  pmb checksum postmarketos-initramfs $OURS
  pmb --no-cross build --arch aarch64 --force $OURS
  pmb --no-cross build --arch aarch64 postmarketos-initramfs
}

install() {
  pmb install --no-split --filesystem ext4 --password "$(cat "$OUT/password.txt")"
}

# Riff and Komikku come from Flathub. They are downloaded here and copied into the finished image.
apps() {
  export FLATPAK_USER_DIR="$PMOS/flatpak"
  flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
  flatpak install --user --noninteractive --or-update --arch=aarch64 flathub dev.diegovsky.Riff info.febvre.Komikku
}

finish() {
  img=$PMOS/work/chroot_native/home/pmos/rootfs/samsung-gta7lite.img
  mnt=$(mktemp -d)
  loop=$(losetup -Pf --show "$img")
  trap 'umount "$mnt" 2>/dev/null || true; losetup -d "$loop"' EXIT
  e2fsck -fp "${loop}p2" || [ $? -lt 4 ] # an interrupted run may have left it unclean
  mount "${loop}p2" "$mnt"
  share=$mnt/home/tablet/.local/share
  mkdir -p "$share"
  rm -rf "$share/flatpak" && cp -a "$PMOS/flatpak" "$share/flatpak"
  chown -R "$(stat -c %u:%g "$mnt/home/tablet")" "$mnt/home/tablet/.local"
  df -h "$mnt" | tail -1
  cp "$CHROOT/boot/boot.img" "$OUT/boot.img"
  umount "$mnt"
  e2fsck -fn "${loop}p1" && e2fsck -fn "${loop}p2"
  [ "$(stat -c %s "$OUT/boot.img")" -le 33554432 ] || { echo "boot.img is larger than the boot partition" >&2; exit 1; }
  # the system image is 6 GB, so it stays where it is instead of being copied
  ln -sf "$img" "$PMOS/rootfs.img"
  sha256sum "$OUT/boot.img" "$img"
}

case "${1:-all}" in
  packages|install|apps|finish) "$1" ;;
  all) packages; install; apps; finish ;;
  *) echo "Usage: $0 [packages|install|apps|finish|all]" >&2; exit 2 ;;
esac
