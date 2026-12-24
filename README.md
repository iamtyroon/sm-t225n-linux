# Linux on the Samsung Galaxy Tab A7 Lite LTE (SM-T225N)

Replacing Android with postmarketOS and Phosh on a tablet nobody was using.

> **Status: the kernel builds; nothing has been flashed yet.** Do not follow the install steps
> expecting a working tablet. Each step in [REPLICATE.md](docs/REPLICATE.md) says whether
> it has been tried on real hardware.

> **Warning.** Unlocking the bootloader erases the tablet and permanently trips the Knox
> fuse. A bad flash can leave it unusable. You do this at your own risk.

## Goal

A light Linux tablet that can do four things:

| Need | Planned app |
|---|---|
| Browse the web | Firefox or Chromium |
| Spotify (Premium account) | Riff, from Flathub |
| Read manga with Mihon's extensions | Suwayomi |
| Sketch with a capacitive stylus | Rnote |

Not goals: calls, texts, cameras, GPS.

## Hardware status

| Part | Status here | Evidence from other ports |
|---|---|---|
| Boot, display, touch, USB | Not tried | Reported working on the SM-T225 |
| Wi-Fi, speakers | Not tried | Reported working on the SM-T220 |
| Bluetooth | Not tried | Finds devices on the SM-T220; pairing barely tested |
| Graphics acceleration | Not tried | Unfinished; expect slow video and drawing |
| Cameras, GPS | Not planned | Not working on the SM-T220 |
| Modem | Not planned | Untested on the SM-T225 |

## See it on a PC first

`preview/run.sh` opens the tablet's interface and apps in a window on Windows (WSL) or Linux.
See [REPLICATE.md](docs/REPLICATE.md). It cannot show the tablet's real speed or drivers.

## Where to look

- [PLAN.md](PLAN.md): the stages, and what must pass before moving on
- [docs/REPLICATE.md](docs/REPLICATE.md): how to do this on your own tablet
- [docs/BACKUP.md](docs/BACKUP.md): backing up and restoring; **read before touching anything**
- [docs/DEVICE.md](docs/DEVICE.md): what is inside this tablet
- [docs/SOURCES.md](docs/SOURCES.md): the projects this builds on, with pinned versions
- [docs/LOG.md](docs/LOG.md): what was tried, when, and what happened

## Backups are not in this repo

A partition backup contains the tablet's IMEI, radio calibration and device keys, so it
must never be uploaded, even to a private repo. This repo holds the instructions instead.
Samsung firmware is not included either; take it from your own tablet.

## Licence

Original work here is MIT (see [LICENSE](LICENSE)). Everything in `kernel/` is GPL-2.0, like the
kernel. The patch there is mostly the work of the SM-T220 port; see [SOURCES.md](docs/SOURCES.md).
