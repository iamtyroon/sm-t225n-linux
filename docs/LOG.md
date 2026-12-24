# Log

Newest first. Record failures too; they save the next person time.

## 2026-12-24: Planning

- USB charged but had no data link. Another cable and port did not help; flipping the USB-C
  plug did. One side of the contacts is probably dirty or worn.
- Recorded the hardware, firmware and partition layout. Nothing was flashed.
- The SM-T225 alpha installs to `mmcblk0p51`, which is also `userdata` on this SM-T225N.
- The alpha's `kernel-source-gta7lite.tar.gz` passes its checksum but is incomplete: no
  drivers, kernel config or postmarketOS packages, although its release notes list them.
- Chose the LineageOS kernel tree as our base. Its LTE config selects the same Wi-Fi platform
  and Himax touch driver as the working SM-T220 port.
- Memory baseline on Android: about 1.0 GB available, with TikTok using 592 MB in the background.
