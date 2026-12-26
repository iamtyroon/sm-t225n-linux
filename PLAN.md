# Plan

> **Written before the install, and kept as a record.** Linux went onto the tablet on 2026-12-26. Stages 2 and most of the test
> gates were skipped at the owner's wish, and no custom recovery was needed. For what works now see the [README](README.md).
>
> **Still open:** hear the speakers, log in to Spotify, wake from sleep with the Power button, measure battery life, pair
> Bluetooth, fit a new Himax screen, build a complete new image, and follow REPLICATE.md from scratch.

Each stage ends with a gate. If a gate fails, stop and use the fallback.
Stages 0 and 1 do not change the tablet.

## Approach

- **Kernel:** `gta7lite/android_kernel_samsung_mt6765`, starting from `gta7lite_defconfig`
  (the LTE model). It selects the same Wi-Fi platform (`CONSYS_6765`) and touch driver
  (`HX83102`) as the working SM-T220 port, whose Wi-Fi drivers come from this same tree.
- **Fixes:** port the patches from `Atomicxam/sm-t220-linux`.
- **System:** postmarketOS with sway and our own interface (`shell/`).
- **Reference:** the unofficial SM-T225 alpha image, used only to prove that this exact
  tablet can boot Linux with working touch.

The alpha's published source archive cannot be used as our base. It contains only part of
`arch/`, `fs/` and `include/`, with no drivers, kernel config or postmarketOS packages.

## Stage 0: Prepare

- [x] Record the hardware, firmware and partition layout
- [x] Pin upstream versions and checksums
- [ ] Clean the USB-C port; confirm data works with the plug **both ways up**
- [ ] Copy personal files off; remove Google and Samsung accounts
- [ ] Download stock firmware for this exact model (same or newer bootloader revision)
- [ ] Make a Linux live USB (flashing from a virtual machine is unreliable)

**Gate:** USB data stays connected for 10 minutes in both plug orientations.

## Stage 1: Build on the PC

- [x] Build the unmodified kernel with `gta7lite_defconfig`
- [x] Test which SM-T220 patches apply, and port the ones that do not
- [x] Build the Wi-Fi drivers as modules
- [x] Preview the interface and apps on a PC
- [x] Package the kernel and device for postmarketOS
- [x] Build an image with our interface, Wi-Fi tools and SSH

**Gate:** the image builds from a clean checkout, and the Wi-Fi modules match its kernel.
**Fallback:** use the SM-T220 kernel base and add the LTE model's device tree.

## Stage 2: Backup

- [ ] Reach the chip's BootROM mode with mtkclient
- [ ] Back up every partition except `userdata`, twice, and compare checksums
- [ ] Store copies in two places outside the tablet
- [ ] Prove writing works: write the unchanged `recovery` backup back, then read and compare it

**Gate:** both backups match, and the write test passes.
**Fallback:** do not unlock. Keep Android and strip it down instead.

## Stage 3: Unlock (point of no return)

Needs the owner's explicit go-ahead. Erases the tablet and trips Knox permanently.

- [x] Unlock the bootloader
- [ ] Confirm that stock Android still boots
- [ ] Install a custom recovery and confirm that its touch works

**Gate:** recovery starts and can be used by touch.

## Stage 4: First Linux boot

- [ ] Boot the existing SM-T225 alpha
- [x] Check display, touch and SSH over USB
- [ ] Save the kernel log
- [ ] Replace it with our own image and repeat

**Gate:** our image boots 5 times in a row with working touch.
**Fallback:** restore Android from the backup.

## Stage 5: Wi-Fi and sound (make or break)

- [ ] Load firmware and calibration from this tablet
- [x] Join a Wi-Fi network after a cold boot
- [ ] Play sound through the speakers

**Gate:** 30 minutes on Wi-Fi without dropping, on 5 of 5 cold boots, plus clean sound.
**Fallback:** LineageOS, with the same style of home screen.

## Stage 6: Apps

- [ ] Browser opens and scrolls normal sites
- [ ] Riff plays a full Spotify track
- [ ] Komikku downloads a chapter and opens it offline
- [x] Rnote draws with a finger
- [ ] Record memory use: idle, each app alone, and all together

**Gate:** all four work, with at least 300 MB of memory available while the browser and
Spotify run together.

## Stage 7: Finish

- [x] Custom home screen
- [ ] Measure battery life and sleep
- [ ] Update apps, system, interface and kernel on the running tablet without losing files
- [ ] Start the previous kernel again after a deliberately bad one
- [ ] Replace the cracked screen with a **Himax** panel, then retest touch
- [ ] Follow REPLICATE.md from scratch and correct it
- [x] Make this repo public

## Updates after installing

The image is for the first install and for recovery. Updates happen on the running tablet and keep files.

| What | How |
|---|---|
| Apps from Flathub (Komikku, Riff) | `flatpak update` |
| System, Angelfish, Rnote, sway | `apk upgrade` |
| Our interface and settings | Our own package, built on the PC |
| Kernel | Our own package, built on the PC, written to the boot partition |

Our packages must come from us, because postmarketOS does not maintain this tablet. Keep the last working
kernel on the PC before each kernel update. None of this has been tested on the tablet.

## Main risks

| Risk | How it is handled |
|---|---|
| Failed flash makes the tablet unusable | Stage 2 must pass first |
| Worn USB-C port drops out while flashing | Stage 0 gate |
| Wi-Fi never works | Stage 5 fallback |
| Replacement screen uses another touch chip | Buy a Himax panel, only after stage 6 |
| Firmware differs from the ports' (they cite `EYE4`, this is `EYA4`) | Compare in stage 1; keep stock firmware ready |
| Third-party images are unaudited | Use them only for testing; sign in to nothing |
