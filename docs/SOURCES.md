# Sources

Checked on 2026-12-24. `scripts/fetch-upstream.sh` uses these exact versions.

| Project | Used for | Pinned commit | Licence |
|---|---|---|---|
| [gta7lite/android_kernel_samsung_mt6765](https://github.com/gta7lite/android_kernel_samsung_mt6765) (`lineage-22.2`) | Kernel base | `90c3c5636a718492983ebda5614184633973685a` | GPL-2.0 (Linux) |
| [Atomicxam/sm-t220-linux](https://github.com/Atomicxam/sm-t220-linux) | Wi-Fi, sound and touch fixes | `817cab77c096faf0bf4054bb248c98d4cf2ba570` | MIT; kernel patches GPL-2.0 |
| [bkerler/mtkclient](https://github.com/bkerler/mtkclient) | Backup and restore | `f591dcffa90684ea6e6973c373dd06a8a0a5c640` | GPL-3.0 |
| [Llucs/odin4](https://github.com/Llucs/odin4) | Writing the kernel from Linux | `7.3.1` | Apache-2.0 |
| [wyzowl/sfx-kit](https://github.com/wyzowl/sfx-kit) | The sounds in the start-up animation | `1.0.0` | CC0-1.0 |
| [lucide-icons/lucide](https://github.com/lucide-icons/lucide) | Line icons | `1.96.0` | ISC |
| [Papirus](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme) | App icons | `e37bfc318337` | GPL-3.0 |
| [WhiteSur](https://github.com/vinceliuice/WhiteSur-icon-theme) | App icons | `73d8040da51a` | GPL-3.0 |
| [Colloid](https://github.com/vinceliuice/Colloid-icon-theme) | App icons | `ceac6608ecd0` | GPL-3.0 |
| [MacTahoe](https://github.com/vinceliuice/MacTahoe-icon-theme) | App icons | `839848b9a8a3` | GPL-3.0 |
| [Suwayomi/Suwayomi-Server](https://github.com/Suwayomi/Suwayomi-Server) | Runs the [Keiyoushi](https://github.com/keiyoushi/extensions) extensions | `v2.4.2373` | MPL-2.0 |
| [srnoth/galaxy-tab-a7-lite-lineageos](https://github.com/srnoth/galaxy-tab-a7-lite-lineageos) | Backup and flashing guide | `4fc50c40c2d2da0ead101d969a9d46d1b52c8fa9` | MIT |
| [ArchFinder/SM-T225-Recoveries](https://github.com/ArchFinder/SM-T225-Recoveries) | Custom recovery | release `OrangeFoxR12v1` | GPL-3.0 |
| [antonzv1506-art/postmarketos-samsung-gta7lite](https://github.com/antonzv1506-art/postmarketos-samsung-gta7lite) | Test image | release `v0.2-alpha` | None stated |
| [Expatrocious/omarchy-phone](https://github.com/Expatrocious/omarchy-phone) | Interface mockup in `ui/` | `64f776d271828cf66d86fef11fc9da74a12270f6` | MIT |

The SM-T225 test image project states no licence, so its images are linked, not copied here.

The SM-T220 patches were written against
[lowendlibre/kernel_samsung_gta7litewifi](https://codeberg.org/lowendlibre/kernel_samsung_gta7litewifi)
at `d7b62c296e4b021c1d3d278034038518a5d88d8c`, so some may need porting to our kernel base.

## Inspiration

[Expatrocious, episode 24](https://expatrocious.github.io/#old-tablet), and the
[SM-T510 Linux port](https://github.com/chelovechishee/sm-t510-ubuntu) it was built on. That
tablet uses a different chip, so its code does not carry over.
