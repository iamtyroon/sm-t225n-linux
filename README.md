# Linux on the Samsung Galaxy Tab A7 Lite LTE (SM-T225N)

Replacing Android with postmarketOS and our own light interface on a tablet nobody was using.

> **Status: runs on one real SM-T225N since 2026-12-26.** Screen, touch, Wi-Fi, storage, brightness and our interface
> work; see [LOG.md](docs/LOG.md) for what is untested. The install steps in [REPLICATE.md](docs/REPLICATE.md) are
> not updated for it yet.

> **Warning.** Unlocking the bootloader erases the tablet and permanently trips the Knox
> fuse. A bad flash can leave it unusable. You do this at your own risk.

## Goal

A light Linux tablet that can do four things:

| Need | Planned app |
|---|---|
| Browse the web | Angelfish |
| Spotify (Premium account) | Riff, from Flathub |
| Read and download manga | Komikku (its own sources, not Mihon's) |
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

## Interface mockup

Open `ui/tablet-ui.html` in a browser. It is a clickable design for this tablet's 1340x800 screen,
built from [omarchy-phone](https://github.com/Expatrocious/omarchy-phone). Its music, manga,
web and T3 content is made up, and its memory figures are estimates. To change it, edit the files in `ui/` and run
`node build.mjs` there.

## Where to look

- [PLAN.md](PLAN.md): the stages, and what must pass before moving on
- [docs/REPLICATE.md](docs/REPLICATE.md): how to do this on your own tablet
- [docs/BACKUP.md](docs/BACKUP.md): backing up and restoring; **read before touching anything**
- [docs/DEVICE.md](docs/DEVICE.md): what is inside this tablet
- [docs/T3.md](docs/T3.md): controlling your computer's T3 Code threads from the tablet
- [docs/SOURCES.md](docs/SOURCES.md): the projects this builds on, with pinned versions
- [docs/LOG.md](docs/LOG.md): what was tried, when, and what happened

## Backups are not in this repo

A partition backup contains the tablet's IMEI, radio calibration and device keys, so it
must never be uploaded, even to a private repo. This repo holds the instructions instead.
Samsung firmware is not included either; take it from your own tablet.

## Licence

Original work here is MIT (see [LICENSE](LICENSE)). `ui/` builds on omarchy-phone and Omarchy
(both MIT); see [ui/NOTICE.md](ui/NOTICE.md). Everything in `kernel/` is GPL-2.0, like the
kernel. The patch there is mostly the work of the SM-T220 port; see [SOURCES.md](docs/SOURCES.md).
