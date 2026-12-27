# Linux on the Samsung Galaxy Tab A7 Lite LTE (SM-T225N)

Android replaced by postmarketOS with a light touch interface of our own, on a tablet nobody was using.

![Home screen on the tablet](docs/images/home.jpg)

> **Status: runs on one real SM-T225N since 2026-12-26.** It is a one-person project, not a finished product.
> [How to install it](docs/REPLICATE.md) · [What was tried, and what failed](docs/LOG.md)

> **Warning.** Unlocking the bootloader erases the tablet and permanently trips the Knox fuse. A bad flash can leave it
> unusable. You do this at your own risk.

## What you get

| Need | App |
|---|---|
| Browse the web | Angelfish |
| Spotify (Premium account) | Riff |
| Manga | Komikku, or Keiyoushi: Mihon's extensions through Suwayomi, which runs only while its window is open |
| Draw | Rnote |
| Your computer's coding threads | T3 Code's web app |

- Phone gestures: the app shrinks into a card under your finger. Flick up for Home, stop for the open apps, along the bottom edge for the app beside it, in from a side for Back
- Home pages with widgets (clock, calendar, weather, music, manga, drawing, websites, memory, battery), and a dock of recent apps
- An App Store with the phone-friendly part of Flathub, about 430 apps built for this processor
- App icons from four real icon packs, matched to each theme and drawn in its colors
- A theme store: 23 themes included, about 250 more from the Omarchy community, or any Omarchy theme on GitHub
- Animations that follow your finger at up to 60 frames a second, without a graphics driver: [one small library](pmos/postmarketos-ui-tablet/all-cores.c) lets everything draw on all eight processor cores
- On-screen keyboard, PIN lock, night light, screenshots, idle clock
- The display powers off and the tablet sleeps when the screen is off
- Updates over Wi-Fi

![Open apps](docs/images/recents.jpg)

![Quick settings](docs/images/quick-settings.jpg)

![Themes](docs/images/themes.jpg)

![Start-up animation](docs/images/start.jpg)

## What works

| Part | Status on our SM-T225N |
|---|---|
| Start-up | Works, desktop about 15 to 20 seconds after the bootloader. Press Power at its "unlocked" warning each time |
| Screen, touch, brightness, USB, storage | Works |
| Wi-Fi | Works, with protected management frames (PMF) turned off |
| Bluetooth | Turns on. Pairing not tried; Bluetooth sound is not set up |
| Speakers | Sound plays without errors, but nobody has confirmed hearing it |
| Accelerometer | Works. Which way is up was tested only with made-up values |
| Battery percentage | Counted by the chip and corrected with the voltage; the driver only says -1. A few percent off at most in simulation |
| Sleep | Works, and the Power button wakes it. Battery life is not measured |
| Video | 30 frames a second in the browser, up to 1080p on the whole screen |
| Graphics chip | Works in an [experiment](gpu/README.md), not used: the processor already reaches 60 frames a second |
| Riff login and playback, T3 sign-in | Not tried on the tablet |
| Cameras, GPS, calls, mobile data | Not planned |

Memory: about 0.55 GB of 2.7 GB used just after starting. Idle with the screen on, the processor is 1 % busy.

## Where to look

- [docs/REPLICATE.md](docs/REPLICATE.md): install it on your own tablet, or try the interface on a PC
- [docs/BACKUP.md](docs/BACKUP.md): backing up and restoring; **read before touching anything**
- [docs/LOG.md](docs/LOG.md): what was tried, when, and what happened
- [docs/DEVICE.md](docs/DEVICE.md): what is inside this tablet
- [docs/T3.md](docs/T3.md): controlling your computer's T3 Code threads from the tablet
- [docs/SOURCES.md](docs/SOURCES.md): the projects this builds on, with pinned versions
- [PLAN.md](PLAN.md): the original plan and what is left

| Folder | What is in it |
|---|---|
| `kernel/` | Patches and settings for the kernel |
| `pmos/` | postmarketOS packages for this tablet |
| `shell/` | The interface: Python, GTK 4 and sway |
| `scripts/` | Build the kernel and image, update a running tablet |
| `preview/` | The interface in a window on a PC |
| `ui/` | The first design, a clickable page: open `ui/tablet-ui.html`. Its content is made up |

## What is not in this repo

- **Backups.** They contain the tablet's IMEI, radio calibration and device keys. Never upload one, even privately.
- **Samsung's and MediaTek's firmware.** The image build downloads it from LineageOS's vendor files.

This is an unofficial project, not connected to Samsung, Spotify, Omarchy or postmarketOS.

## Licence

Original work here is MIT (see [LICENSE](LICENSE)). `ui/` and the themes, icons and wallpapers in `shell/assets/` build on
omarchy-phone and Omarchy (both MIT); see [ui/NOTICE.md](ui/NOTICE.md). The start-up sound is mixed from Wyzowl's SFX Kit (CC0). The line icons are from
Lucide (ISC, `shell/assets/icons-LICENSE.txt`). The app icons are from Papirus, WhiteSur, Colloid and MacTahoe (GPL-3.0, see [their folder](shell/assets/packs/README.md)). Themes from the store belong to their makers; this repo only lists their colors and links. Everything in `kernel/` is GPL-2.0, like the kernel.
Most of the first patch there is the work of the SM-T220 port; see [SOURCES.md](docs/SOURCES.md).
