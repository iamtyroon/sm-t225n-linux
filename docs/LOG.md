# Log

Newest first. Record failures too; they save the next person time.

## 2026-12-27: A battery percentage that doesn't wander

- It showed 49 % and then 51 %. The percentage was guessed from the voltage at that moment, which jumps with every change in
  load: 56 to 60 % within 30 seconds on the tablet. The guessed voltage curve also read up to 5 % too high.
- The driver does have a working charge counter (`mtk-gauge/coulomb_get`, 0.1 mAh steps), and the device tree holds the battery's
  own table: 5064 mAh, with the voltage at each level. `shell/battery.py` counts with the first and corrects slowly with the second.
  The number only rises after charge went in, and only falls after charge went out.
- `scripts/test-battery.py` plays hours of use: never the wrong way, 2 % off on average and 6 % at most, against 13 % for voltage alone.
- "Charging" also means a computer's USB port. That gave 0.2 to 0.6 A with the screen on, so the number rises slowly.
- Not tested: a whole charge or discharge on the tablet, and the last few percent before it turns off.

## 2026-12-27: Video without gaps, and lighter pages

Test videos of 30 pictures a second in the browser, upright, how many of them were missing on the screen:

| | Before | Now |
|---|---|---|
| 480p, as wide as the screen | 14 % | none |
| 720p, as wide as the screen | 22 % | none |
| 480p, whole screen | 60 % (12 a second) | none |
| 720p, whole screen | 63 % (11 a second) | none |
| 1080p, whole screen | not measured | 1 % |

- Decoding was never the problem, in H.264, VP9 or AV1. Enlarging the picture was: Skia does it with a list of steps for every eight pixels,
  and Alpine's build of those is slow. `all-cores.c` now recognizes that one list, and does its work with vector instructions on all
  cores. Still pictures compared with the old way: at most 1 of 255 different. 77 random changes of video, size and page: no crash.
- 60 pictures a second are shown as 30.
- Frosted glass (`backdrop-filter`) is off. A page with it over falling snow got 2 pictures a second, and 19 without it. The browser
  no longer knows the word, so `@supports` tells pages the truth. How it looks: see-through instead of blurred.
- The ad blocker of Angelfish was on, but had no lists: its question whether to download them had been dismissed. With them (9 MB on disk,
  30 MB of memory), BBC News appears after 1.2 s instead of 2.5 with half the work, The Verge fetches 1.9 MB instead of 4.3, CNET is
  usable after 3.7 s instead of 4.8. They are in `~/.local/share/KDE/angelfish/filterlists`, only on this tablet; a fresh installation asks.
- A page that takes long although everything is there: one spent 9 seconds in a single script of its own, before it showed anything.
  Other settings of the script engine, faster cores and more speed didn't help.
- No use: `--disable-quic`, `--js-flags` (`--no-turbofan`, `--max-lazy`), `--load-extension` (not in this build).
- Went wrong: the idle clock covered a page, which then isn't drawn, and the page seemed to need 24 s. And a second, hidden page of
  Angelfish answered instead of the one on the screen.
- These changes, too, only work with qt6-qtwebengine 6.140.0-r7, see below.
- Not tested: YouTube and other real players, the tablet sideways, a video for longer than a minute.

## 2026-12-27: Smooth scrolling in the browser, and waking at once

- After the Power button the light came on, but the screen stayed black for up to a minute. The panel forgets its picture when it is off,
  and sway sends one only when something changes, which was usually the idle clock at the next full minute. `screen.sh` now waits until the
  panel is on (`/run/gta7lite-screen.off` goes away), asks sway for a picture, and then turns on the light: 0.4 s after the button,
  0.5 s after a deep sleep. It also closes the idle clock. Tested by calling the script and with a timer that wakes the tablet, not yet
  with the button itself.
- Flicks on real pages, on the screen:

| | Before | Now |
|---|---|---|
| Wikipedia, long article: pictures a second / late / longest pause | 38 / 31 % / 98 ms | 54 / 13 % / 33 ms |
| The Verge | 44 / 24 % / 98 ms | 47 / 29 % / 49 ms |
| Scrolled by a script: pictures a second / work for each | 38 / 24 ms | 54 / 8 ms |

- Half of the work was Skia looking up every pixel of tiles that only had to be copied. It copies a tile only if that starts in the corner
  of its picture, and the browser's have an edge of one pixel. There is a switch for it, off in Alpine's build. `all-cores.c` changes
  that one comparison in memory, if it finds exactly the known code. Six pictures of pages, one of them zoomed: identical.
  **After an update of `qt6-qtwebengine` it does nothing until the place is looked up again.** How: `perf record --call-graph fp` on the thread
  `VizCompositorTh`, then the function that calls the slow loop.
- No use: more processor speed, `--force-color-profile=srgb`, `--disable-smooth-scrolling`, other tile sizes.
- Went wrong: a cut-off test kept flicking on the home screen, opened the search and typed "t" there. Its numbers looked like
  a browser with long pauses. The test now asks the page whether it moved. And `/proc/android_touch/SMWP` never ends, don't `cat` it.
- Not tested: a real finger, pages with video.

## 2026-12-27: Touch answers sooner

From the finger landing to the first picture that follows it, in milliseconds, with a simulated finger at 120 reports a second:

| | Before | Now |
|---|---|---|
| Swiping between home pages | 81 to 90 | 27 to 36 |
| All apps, first time / later | 339 / 112 | 142 / 112 |
| Quick settings | 250 to 356 | 168 to 179 |

- Some touches did nothing at all. Turned, the outermost row of the panel lies just outside the screen, and that is where every swipe
  from the bottom begins. sway found nothing there and made a mouse click of it. If a second finger or a palm came down meanwhile, the
  click never ended, and that surface ignored every touch from then on. `calibration_matrix` in `tablet.conf` moves that row in by a pixel
  (0.8 pixel was not enough: libinput rounds down). `scripts/test-touch-edge.py` failed every time before, and passes now.
- GTK redrew the whole page for every pressed button: 50 ms, in which the finger waited. A mistake in its notes on two pictures
  that take turns; it only shows without a graphics chip, and is in the newest GTK too. `all-cores.c` corrects it, for all GTK apps.
- Drawing less showed another one: letters are up to a pixel taller than GTK and cairo think, because of font hinting, so bits of old
  text stayed. Hinting is off now (`settings.ini`, written by `session.sh`); GTK ignores the GNOME setting here.
- The wallpaper was a GTK texture, and GTK converted all of it for every small redraw: 20 ms. It is drawn with cairo now, and the
  cards use the same picture instead of a copy of 4 MB.
- A sliding page tells sway its place at once instead of with GTK's next picture: up to 16 ms.
- Quick settings read every process to count memory it didn't show, and asked Wi-Fi, Bluetooth and sound one after the other.
- No use: a faster processor while touching. The first comparison said half the time, but the kernel had undone the setting within
  0.3 seconds. With one that holds (`perfserv_freq`): 34 instead of 40 ms for scrolling, nothing for swipes. Not kept.
- Wrong guesses: Python's garbage collector (it never ran), and text shadows.
- `scripts/test-redraws.py` compares 20 random changes with full redraws. Its own "full" redraw had the same mistake at first.
- Not tested: a real finger, the panel's own delay, the browser, building the package.

## 2026-12-27: Sound that went silent

- No sound in the browser, though PulseAudio played it, nothing was muted and the amplifiers were on. Switching the speaker
  path off and on brought it back. It was set up once at startup, before any sound; the tablet had slept ten times since.
- `speakers.sh` now does that whenever the sound chip starts after a pause. Not known: whether sleep breaks it, or already the
  chip's own power-down after 10 quiet seconds. This covers both.

## 2026-12-27: Wi-Fi, Bluetooth and hotspot in quick settings

- The tiles only switched the radios. The round part still does; the rest now opens a page (`radios.py`): choose a network, type its
  password, disconnect or forget it; find, pair and connect Bluetooth devices; start a hotspot and change its name and password.
- Hotspot: the driver only makes one on `swlan0`, its second name for the same radio, which we had told NetworkManager to ignore.
  On `wlan0` it times out. The firewall of postmarketOS only knew `wlan*`, and our kernel can't share internet through nftables,
  so `iptables-legacy` does that part. One radio means one channel: the hotspot takes that of the Wi-Fi.
- A wrong Wi-Fi password is reported after 9 seconds. `nmcli` would ask again and again for 40.
- The list first sorted itself by signal all the time, and a simulated tap landed on another network than the one aimed at. Rows
  now stay where they are, and a network without a password needs a second tap.
- Tested on the tablet: lists, wrong password, hotspot on and off, seen by a PC at 94 %, also while the tablet itself is on Wi-Fi.
  Not tested: another device using the hotspot's internet, pairing with a real Bluetooth device.
- Suwayomi on Java 25 works online: 1,834 extensions listed, one installed in 3 s, a search, chapters, and pages in about 1 s each.

## 2026-12-27: Apps open faster

Seconds until the window is there, first start after login and later ones:

| App | First, before | First, now | Later, before | Later, now |
|---|---|---|---|---|
| Settings | 4.7 | 1.6 | 4.8 | 1.4 |
| Manga (Komikku) | 10.9 | 7.6 | 7.6 | 6.8 |
| Browser | 7.6 | 4.9 | 5.2 | 4.4 |
| T3 | 3.6 | 2.5 | 3.4 | 2.4 |
| Keiyoushi, window | 22 | not measured | 22 | 3 |
| Keiyoushi, usable | 22 | not measured | 24 | 15 |

- musl looks up every name in every linked library before a program starts. OpenGL (with all of LLVM) and Samba were linked to
  Settings and never used: 3.4 of its 4.8 seconds. `/usr/lib/tablet-shell/unused` has empty libraries with the same names, and
  the session puts them first. Flatpak apps don't see them. A program that really needs OpenGL has to unset `LD_LIBRARY_PATH`.
- Suwayomi spends 8 seconds describing its own API at every start, on one core. Java 25 can keep what it learned in the first
  start (`AOTCache`, 95 MB on disk): 19 to 15 s. The first start after an update takes 23 s and learns again after closing.
  No difference: more memory, no web page check. Worse: the bigger compiler (18 s).
- The window of Keiyoushi now opens together with the server and shows a waiting page. Before, the browser started after it.
- Komikku loaded all of setuptools and tried every password store at each start; `komikku-fix.py` skips both. The rest is
  spread over 3 seconds of Python modules and 2.5 seconds of building all its pages at once.
- `read-ahead.sh` reads the files of the slowest apps after login, 6 seconds in the background. Linux drops them when it needs memory.
- Found on the way: Settings closed when "Displays" was opened, since the first version. A settings schema was missing.
  All its pages open now.
- The idle clock came on during one measurement and made every app look ready at once. Pause `swayidle` before measuring.
- Not tested: building the package with these libraries.

## 2026-12-27: The graphics chip draws

- Samsung's PowerVR driver runs in this Linux, and a normal Linux program drew with the chip. See [gpu/](../gpu/README.md).
- Not in use: through virgl it is slower than the processor's eight cores, and the interface is at the screen's limit already.

## 2026-12-27: 60 frames a second

- Everything here is drawn by pixman (sway, and GTK through cairo), and pixman uses one core of eight. `all-cores.c` is loaded
  before it and draws big things in strips on all cores. Per full screen: enlarging 7.3 to 1.3 ms, turning a quarter 19.4 to
  4.8 ms, blending 8.4 to 4.4 ms. `scripts/test-all-cores.c` compares the results with pixman's own: identical.
- It also keeps the memory of temporary pictures for two seconds. Getting 4 MB from the kernel and back cost 6 ms per frame.
- Threads that draw ask the scheduler for 70 % speed (`sched_setattr` with a clamp), so a swipe doesn't start at 500 MHz.
- Growing an `RGB24` picture onto an `ARGB32` one has no fast path in pixman: 33 instead of 7 ms. Same picture as `ARGB32`: fast.
- On the screen, measured from picture to picture: 16 to 17 ms typical in every gesture, 25 to 49 before. Opening the cards
  takes about 80 ms instead of 200. With the tablet sideways, the cards run at 53 to 58. Scrolling in Settings: about 50.
- Failed first: the library looked pixman up when it was loaded, but Python loads pixman later, so the interface crashed.
  The numbers from that run looked good and were worthless. Check that the program under test is still the same process.
- `perf` was not at hand; a 30-line `SIGPROF` sampler and a wrapper that logs each pixman call found all of this.

## 2026-12-27: Apps shrink into cards

- `overview.py` replaces the old list of open apps. The app shrinks under the finger into a card, with the older apps to its
  left, and the same view does going home, switching sideways and closing.
- sway can only move surfaces, not shrink them, so the cards are drawn: 25 to 30 pictures a second on the tablet, 50 for plain slides.
  The first try gave 20: GTK copied the whole wallpaper for every step. Drawing it with cairo, and only where it shows, fixed that.
- `grim` makes a full picture in 0.06 s, but takes 0.3 s with `-s 0.45`. So it is made smaller afterwards.
- While the view opens, several touches are handled at once. The speed of a flick must come from the touch's own time, not the clock.
- Tested on the tablet with a simulated touchscreen, upright: flicks, stops, sideways, cards, Back. Not yet with a real finger.

## 2026-12-27: Cable pop-ups and a new battery

- `cable.py` listens to the kernel's device events and says what a plugged-in cable can do: charger, computer with data, only
  power, a USB device, or a loose plug. Quick settings shows it too. It takes no measurable processor time while waiting.
- A pop-up tells when a computer logs in with SSH, and whether over USB or Wi-Fi.
- Tested on the tablet: the SSH pop-up, and "no data" and "computer" by switching the tablet's USB data off for 9 seconds.
  Not tested: a wall charger, a loose plug, USB devices.
- Deep sleep and waking with the real Power button work: an hour with the screen off left 18 minutes of running time.
- The load average of 25 means nothing here: 25 of Samsung's kernel threads wait in a state that Linux counts as busy.

## 2026-12-27: The power button

- Pressing it turned the screen off at once, and holding it for 5 seconds turned the tablet off, in the dark. Someone who
  took a sleeping tablet for one that was off, and held the button to start it, turned it off instead.
- Now a tap turns the screen off or on when the button is let go. Holding it opens the power menu, and only that turns the
  tablet off. A second press within 2 seconds of waking is ignored. Tested with stand-ins and in the preview.

## 2026-12-26: Real icon packs

- The drawn tiles with line icons looked bad. The app icons now come from Papirus, WhiteSur, Colloid and MacTahoe. Every
  theme has one of them, colored to match: `shell/icons.py` replaces each color of an icon with the theme's color of a similar hue.
- On the tablet, all 15 icons take 0.09 to 0.23 s to draw, once per size. A theme preview takes 0.08 to 0.13 s, so the store draws them in the background.
- Apps from the App Store keep their own icon, on a tile.
- Keiyoushi moved from Home to All apps. Manga (Komikku) stays on Home.

## 2026-12-26: Komikku got stuck on MangaFire

- Chapters neither opened nor downloaded, for ever. Komikku 51.8 reads this site through a hidden browser page. It waits without
  a time limit for a page title that the site also changes, and loads the whole site (11 to 21 s here) for every chapter.
- `komikku-fix.py` asks the page for its answer instead, keeps the page for the next chapter (1 to 3 s), tries twice, and
  allows 20 s instead of 5 for slow connections. `PYTHONPATH` in a Flatpak override loads it, so updates don't remove it.
- It stayed slow that evening (25 KB/s): a download manager on a PC was filling the internet line. Check that first.

## 2026-12-26: Phone gestures, home pages, App Store, theme store

- **The earlier "60 frames a second" was wrong.** The app drew 60, but the screen showed 23. The display driver waits for
  the screen twice for every picture. With its `vsync` parameter off it waits once, and about 50 are shown
  (`/sys/module/t220_simpledrm/parameters/cuadros` counts them). `gta7lite-splash` switches it off at every start.
  The start-up animation went from 24 (measured during a real start) to 60 (measured on the running tablet).
- The buttons at the bottom and the title bar are gone. Every home page is an opaque surface of its own, so swiping only moves
  pictures. Every second page has the wallpaper mirrored, so it goes on without a seam.
- sway never lets a surface draw that is completely off the screen, so a hair of each hidden page stays on it. A surface
  with nothing at all on it (the strips for Back) gets no touches: it needs a tint, however faint.
- Back sends Alt+Left with `wtype`. Works in Komikku and our stores. At the first page of an app it does nothing.
- App Store: Flathub's API, filtered on aarch64 and "mobile friendly" (433), installed for the user with libflatpak, so no
  password. Installing and removing the same app was repeated on a PC. It uses 71 MB, and nothing after it closes.
- Theme store: `scripts/make-theme-index.py` looked at 300 GitHub projects and found 249 usable themes. The list has only
  colors and links. Pictures come through wsrv.nl, which shrinks 5 MB to 15 KB. Only colors and pictures of a theme are
  used, never its scripts.
- Weather comes from open-meteo.com, which gets the position of the town you choose, and nothing before you choose one.

## 2026-12-26: New start-up animation with sound, and Manga no longer flickers

- `gta7lite-splash` replaces plymouth. It draws the lines live instead of unpacking 25 small pictures a second. On one core
  a picture took 26 ms, on four it takes 8.4 (the slowest 14), so it keeps up with the screen's 60 a second. No pictures
  from others are left in it.
- It starts in the initramfs, about 4 seconds after the kernel, and mixes in no library: it talks to the display and sound
  drivers itself. The amplifier's settings file had to go into the initramfs too, or the speakers would not be ready.
- The `gta7lite-splash` service tells it to fade out just before the desktop starts. It gives up the screen but stays for
  20 seconds, because closing the display device turns the light off.
- While turning off, the same program shows only "SHUTTING DOWN" and three dots. The service also stops sway, which would
  keep the screen, and `killall5_opts` keeps the program alive until the power goes.
- The first version was silent. `.incbin` with labels gave a sound of length 0, without an error; `#embed` works. This kernel
  drops what programs write to `/dev/kmsg`, so it now logs to `/dev/gta7lite-splash.log`.
- In a service script, `pkill -x name` also stops the script itself if the service has the same name.
- Manga flickered when it opened: its window changed size four times in half a second. The title bar came after the window,
  and Komikku called up the keyboard twice, which was hidden again each time. Now the title bar comes first, and the
  keyboard does not listen to apps until 3 seconds after they open (in Manga: never; use its button). One size, no keyboard.

## 2026-12-26: Animations and battery

- Redrawing a page while it moves gives 12 to 22 frames a second here. Moving an already drawn layer surface gives 60,
  even full screen. `motion.py` does only that: quick settings, All apps and home follow the finger, and home slides over
  an app. A slide costs about 0.35 s of processor time in total, and nothing runs in between.
- The on-screen keyboard came up for Search only the first time after a start. Search now asks for it itself.
- Screen off used to turn off only the backlight. `echo 4 > /sys/class/graphics/fb0/blank` also powers down the panel, the
  display chip and touch, and comes back in 0.2 s.
- Deep sleep (`mem`) works, and display and Wi-Fi come back. Wi-Fi ended each sleep after a third of a second, so it is
  switched off for the sleep and is back 4 to 6 seconds after waking. A charger wakes the tablet every 10 seconds.
  `gta7lite-screen` does all this one minute after the screen goes off. Tested with a clock alarm; not yet with the Power
  button, nor how long a charge lasts.
- The accelerometer sent 250 reports a second that nobody read. Asked to hold them for an hour it sends none, and
  `sensordata` stays live. Order matters: `accbatch`, then `accactive`.
- The sound chip now powers down after 10 quiet seconds. The file indexer and `sleep-inhibitor` (16 MB) are off.
- Idle with the screen on: 1 % processor use; the interface takes about 90 MB.

## 2026-12-26: Keiyoushi and the Watch Dogs start-up animation

- New app Keiyoushi: Suwayomi with Mihon's extensions (1,804 listed). The server starts with the window and stops when it
  closes, so it takes no memory otherwise. It takes about 390 MB, plus the window. Opening takes about 20 seconds.
  Installed Pepper&Carrot, opened chapter 1 and saw its first page. Sources behind a Cloudflare check may still fail,
  because the built-in browser is off.
- Start-up animation: a plymouth theme from 1BB3/watch-dogs, without its first 35 pictures (a Motorola logo) and turned
  for a tablet held sideways. `make-boot-theme.py` makes it. Played on the tablet's own screen from the running system.
- To test plymouth: `rc-service tinydm stop` leaves sway running, so stop sway too, or desktops pile up.

## 2026-12-26: Turned itself off, video, auto-rotate

- The tablet turned itself off while a video was starting. It was not a crash: the log saved at shutdown showed
  `The system will power off now!` 20 seconds after the browser had started UPower. The battery driver reports -1 %,
  UPower takes that for empty and turns the tablet off. Fixed with `upower.conf`; the interface already estimates the
  charge from the voltage and turns off in time.
- Video: sound and speed are right, but the processor shows only about 22 of 60 frames a second at 480p and 18 at 720p.
  A hidden tab reports no dropped frames, so measure the visible one. YouTube asks for a login before it plays.
- The idle clock covered a video that wasn't full screen. Now the screen stays on while the browser on screen plays.
- "Exit full screen" shrinks to a faint corner button after three seconds.
- Auto-rotate: the bootloader has already loaded the sensor processor, so no kernel change was needed.
  `accbatch` and `accactive` switch the accelerometer on (udev rule), and `sensordata` gives mm/s2. Its event device
  stayed silent, so `rotate.sh` reads the value every 0.8 s. Tested with made-up values in all four directions; the
  home screen has an upright layout.
- Starting took about 3 minutes, and 180 seconds of it were one wait. The start-up picture (plymouth) opens the
  graphics chip, the driver asks for three firmware files we don't have, and the kernel waited 60 seconds for each
  because of `FW_LOADER_USER_HELPER_FALLBACK`. Switched off in `linux.config`. The interface now starts
  19 seconds after the kernel, instead of about 195.
- Komikku: found Pepper&Carrot with the on-screen keyboard and read a page. It lists almost no sources until a language
  is chosen, so `session.sh` sets English once. It also asks for the keyboard on every page; in Manga the keyboard now
  stays down until the Keyboard button in the top bar is pressed.
- Also new: PIN lock, night light, a choice of when the screen turns off, larger quick settings.

## 2026-12-26: Installed on the tablet

The owner unlocked the bootloader (this erased the tablet) and we installed our image without a backup.

How it went in:

1. Warning screen: restart with the cable in the PC and hold both volume buttons. A *long* press of Volume Up there
   unlocks; a short one goes to download mode.
2. `odin4` 7.3.1 (open source, built from source on Alpine) in WSL, through `usbipd-win`. That needs WSL's NAT network
   mode. `--check-only` first, then OrangeFox and a vbmeta with verification off. Android then restarted in a loop,
   and OrangeFox was never seen running.
3. `boot.img` written the same way. With no system found, our initramfs opened a shell over USB (serial and network),
   so no custom recovery was needed. The image went over the USB network into `userdata` (`nc` into `dd`, 6 minutes)
   and was read back: same checksum.
4. First start reached our home screen. `resize2fs` then made all 20.9 GB usable.

Works: screen, touch (by the owner's finger), Wi-Fi (joined WPA2, 10 of 10 pings), SSH over USB and Wi-Fi, brightness,
light off and on with `screen.sh`, theme change, notifications. Uses about 0.6 to 0.7 GB with Home open.

Fixed:

- USB network: replies after the first were corrupt, and carried kernel memory. The driver says it can send fragments but
  only sends the first part (`0003-usb-network-send-whole-packets.patch`).
- Wi-Fi: the driver drops WPA2 during the password check when PMF is offered. Turned off for `wlan0`.
- Battery showed -1%: the percentage comes from a program only Android has. Now estimated from the voltage.
- The backlight reports 0 at start, which the power button took for "off".

Not yet confirmed: sound (the player ran; nobody has said they heard it), Bluetooth pairing, the volume and power buttons
themselves, how long apps take to start, video, Spotify, battery life, sleep, repeated cold starts.

## 2026-12-26: First look at the built image, in an emulator

Our kernel, initramfs and image in QEMU on the PC, with a virtual 800x1340 screen and a fake touchscreen. Nothing was
installed on a tablet. QEMU is many times slower than normal hardware, so compare the times only with each other.

- Works: the interface starts by itself, touch lands correctly on the sideways panel in both directions, volume slider,
  on-screen keyboard, idle clock, Rnote, Komikku and Angelfish. Riff reaches its login page. Music, manga and the
  browser open together used about 590 MB.
- OpenGL drawn by the processor is far too slow. Rnote needed over 3 minutes to open, and the browser used 7 minutes of
  processor time without showing a page. With GTK's cairo and Qt's software drawing: about 25 seconds, and under 2
  minutes with the page shown.
- cairo drew Rnote's strokes as pink blocks because Rnote places them with a 4x4 matrix, which GTK treats as 3D.
  `flat-strokes.c` turns those into 2D ones.
- Rnote ignores fingers unless `touch-drawing` is on, and reads that only when it starts. This tablet has no pen sensor.
- The idle clock could appear on top of an app if you touched the screen while it was still starting.
- The firewall never started: `CONFIG_NF_TABLES_SET` was missing.
- After `output * power off`, sway's `power on` mostly failed ("Backend commit failed") and left a black screen. Cause
  not found. `screen.sh` switches the backlight instead, which is all our display driver does when it turns off. A touch
  wakes the screen after idling; after the power button, only the button does. Tested with a stand-in for the backlight.
- `pkill -f idle-clock.py` also hit swayidle, which has that name in its arguments and takes USR1 as "go idle now".
- sway turns touch off when `map_to_output` names a screen that isn't there. Our display driver's is `DSI-1`.

- The image also starts from inside a 22 GB partition named `userdata`, as on the tablet. The partition grew but its file
  system did not. `resize2fs /dev/loop0p2` on the running system fixed that in 4 seconds.
- The owner decided to install without a partition backup (stage 2). Stock firmware can bring Android back, but not the
  IMEI and calibration partitions, so nothing may write to those.

## 2026-12-25: Stress test of the preview

Run on the PC in a hidden copy with a fresh user. Nothing here was measured on a tablet.

- Survived about 700 random taps in three runs, 46 theme changes, 50 song changes a second and 8 links opened in
  2.4 seconds. The interface stayed between 68 and 82 MB.
- Eight apps plus five browser pages use about 1.5 GB, and nothing was closed under a 2 GB limit without swap.
  With a 650 MB limit the system closed the browser; the interface kept running.
- With 35% of one PC core, Calculator opened in 6 s and Komikku in 23 s. The tablet may be slower than that.
- Fixed: frozen apps could not be closed (a second tap on Close now offers to force it); the keyboard and idle clock
  stayed gone after a crash; an open T3 was not recognized, so tapping it opened another; a big manga library or a
  frozen music player could freeze the home screen; a damaged browser tab list stopped the browser opening; a missing
  drawing broke the home cards; apps showed a second close button for a new user; app names were unreadable on busy wallpapers.

## 2026-12-25: The mockup became the interface

- Replaced Phosh with sway and a small GTK shell (`shell/`) that draws the mockup's bars, home cards, search, open
  apps, quick settings and 23 themes around the real apps. Interface alone: about 0.1 GB, and no processor use when idle.
- Memory in the preview counts this session's programs against the tablet's 2.7 GB. It leaves out the kernel.
- Home shows real data: open apps and their memory, the song playing (MPRIS), the last manga (Komikku's database) and
  the last `.rnote` file. The music and manga cards were only seen empty.
- Angelfish 26.08.3 crashes when it is sent an address while running. `shell/browse.py` restarts it instead, and is
  the default for links in other apps.
- Riff says its Librespot login does not work for most Spotify accounts. The other one, Soloist, needs an extra
  program. Neither was tried, so Spotify playback is unproven.
- Startup took 20 seconds until the PC's own PATH was removed: Linux searched every Windows folder for each app.
- Not done: upright layout, volume and brightness, Wi-Fi picker, lock screen. Squeekboard takes half the screen
  here; it may differ on the tablet, whose real size it can read.

## 2026-12-25: Lighter browser, full app set, idle clock

- Browser memory on the PC with one Wikipedia page: Angelfish 546 MB, Firefox 859 MB, Firefox with one page
  process 598 MB, GNOME Web 645 MB, Falkon 539 MB. Badwolf (378 MB) had JavaScript off, so it does not compare.
  Chose Angelfish: made for touch, blocks ads, and opened YouTube's page and T3 Code's web app.
- Angelfish still takes about 930 MB on a YouTube page. Video playback was not tested.
- The preview now has Riff, Komikku, Rnote, T3 Code, clocks, weather, calculator, text editor and terminal.
- The idle clock is a small GTK program that only runs while it shows (about 60 MB). It does not show music
  or T3 threads yet, as the mockup does.
- Komikku's icon did nothing at first: `XDG_DATA_DIRS` was set after D-Bus started. Now set in `run.sh`.

## 2026-12-25: Komikku instead of a server

- Memory on the PC: Komikku 51.8.0 with an empty library 274 MB, the whole app. Suwayomi after using one
  source 470 MB, or 293 MB with smaller Java limits, and it still needs a browser on top.
- Komikku has its own sources and cannot use Mihon's extensions. About 100 of its 220 are active.
- Fetching a popular list worked for Pepper&Carrot, MangaDex, Weeb Central, MangaPill, MangaHere and TCB Scans.
  Comix, Asura Scans, MangaFire and ToonGod could not be judged from a script. Reading and downloading
  were not tested. It has an ARM build.
- The preview now shows Komikku. Suwayomi stays in the app list.

## 2026-12-25: Mihon sources in Suwayomi

- On the PC, Suwayomi v2.4.2373 accepted the Keiyoushi store (1,754 extensions), installed the
  Pepper&Carrot source and downloaded a chapter. Only that one source was tried.
- Its built-in browser (CEF) failed to start on Alpine: `no jawt in java.library.path`. Sources behind a
  Cloudflare check may need it. Suwayomi's issue list also has sources that work in Mihon but not there.
- Fallback to try: the real Mihon in Waydroid. Our kernel config has binder and binderfs, which it needs,
  but Android in a container costs memory. Not tried.

## 2026-12-25: Interface mockup

- Phosh worked, but its gestures were hard to discover: how to go home and close apps was not obvious.
- Built a tablet version of omarchy-phone with labelled Back, Home, Open apps and Close buttons, a
  memory box that closes apps, and no blur effects, since the tablet draws with its processor.
- It is a design, not the tablet's interface yet. Its apps are stand-ins for Firefox, Riff and Suwayomi.

## 2026-12-24: Kernel build and PC preview

- The stock kernel (4.19.325, `gta7lite_defconfig`) built on the first try with Clang 12.0.5.
- SM-T220 patches 0002 to 0005 applied unchanged. From 0001, the Bluetooth socket, `nl80211.h` and
  `Makefile` changes were already in this tree. We ported the touchscreen startup fix by hand and
  left out the `mt65xx_lcm_list.c`, `extract-cert.c` and `mtk_ion` changes, which are not needed.
- Build failures: an unused lock left by the audio patch; the `mtk_ion` change redefining
  `ion_phys_addr_t`; and a missing `CONFIG_BACKLIGHT_CLASS_DEVICE`. All fixed.
- Result: `4.19.325-t225n+` with `wmt_drv`, `wmt_wifi_chrdev`, `wlan_6765_axi` and
  `bt_drv_connac1x`, the module names the SM-T220 Wi-Fi loader expects. Not started on a tablet.
- Git on Windows changed the patches' line endings. `fetch-upstream.sh` now prevents that.
- Alpine's `riff` package is a diff viewer, not the Spotify app. The Spotify app is
  `dev.diegovsky.Riff` on Flathub, which has an ARM build.
- Riff hangs on its loading screen unless an unlocked `login` keyring exists. With one it reaches
  the login page, using about 97 MB. Login and playback not tested. Its Flatpak files take 1.7 GB.
- Rnote's strokes showed as solid pink blocks with `GSK_RENDERER=cairo`. `gl` fixes it, still
  drawn by the processor. The tablet image needs the same setting.
- Memory in the preview (x86 PC, software drawing): Phosh, keyboard and small services 310 MB,
  Suwayomi 450 MB, Firefox with four tabs 770 MB. The kernel and system services are not counted.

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
