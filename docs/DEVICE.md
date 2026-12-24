# Device

Read over ADB from the tablet on 2026-12-24, before any changes to its system partitions.

| | |
|---|---|
| Model | SM-T225N (LTE), codename `gta7lite` |
| Chip | MediaTek MT8768WT (`mt6765`), 64-bit |
| Memory | 2,823,436 kB usable |
| Storage | 22 GB data partition |
| Screen | 800x1340 |
| Touch | Himax (`himax-touchscreen`), 10 points, no pen sensor |
| Wi-Fi/Bluetooth | MediaTek CONNSYS `0x6765` |
| Android | 14, One UI 6.1, security patch 2025-01-01 |
| Firmware | `T225NDXS9EYA4` |
| Stock kernel | 4.19.191 |
| Bootloader | Locked; Knox intact; Android reports OEM unlocking allowed |

## Partitions that matter

| Name | Block device | Note |
|---|---|---|
| `efs`, `sec_efs` | `mmcblk0p1`, `p2` | Device identity. **Never lose or share** |
| `nvram`, `nvcfg`, `nvdata` | `p4`, `p25`, `p26` | Radio calibration. **Never lose or share** |
| `protect1`, `protect2`, `persist` | `p16`, `p17`, `p37` | Device-specific. **Never lose or share** |
| `seccfg` | `p18` | Bootloader lock state |
| `vbmeta` | `p14` | Boot verification |
| `boot` | `p38` | Linux kernel goes here |
| `recovery` | `p39` | Custom recovery goes here |
| `super` | `p45` | Android system |
| `userdata` | `p51` | Linux system goes here; same target as the SM-T225 alpha |

Check your own tablet before writing to a numbered partition:
`adb shell ls -l /dev/block/by-name`

## Wi-Fi firmware on this tablet

In `/vendor/firmware`: `WIFI_RAM_CODE_soc1_0_1_1.bin`, `soc1_0_patch_mcu_1_1_hdr.bin`,
`soc1_0_ram_bt_1_1_hdr.bin`, `soc1_0_ram_mcu_1_1_hdr.bin`, `soc1_0_ram_wifi_1_1_hdr.bin`,
`WMT_SOC.cfg` and `wifi.cfg`.

The `soc1_0_patch_mcu_*` and `soc1_0_ram_*` names match the patterns that the SM-T220 port's
Wi-Fi loader searches for. That is a good sign, not proof that it works here.

## Known faults on our unit

- Cracked screen
- USB data worked with the USB-C plug one way up but not the other
