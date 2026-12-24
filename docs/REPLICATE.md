# Replicate this on your own tablet

This guide grows as steps are proven. **It is not complete enough to install from yet.**

| Mark | Meaning |
|---|---|
| Proven | Done on our SM-T225N |
| Documented | Works for someone else, on this or a related model |
| Not ready | Not written or not tried |

## 1. Check that your tablet matches (Proven)

Turn on Developer options and USB debugging, then run:

```bash
adb shell getprop ro.product.model
adb shell getprop ro.board.platform
adb shell getprop ro.boot.bootloader
adb shell getevent -lp
adb shell ls -l /dev/block/by-name
```

Continue only if:

- the model is `SM-T225N`. Other models can differ
- the platform is `mt6765`
- `getevent` lists `himax-touchscreen`. Samsung fitted several touch chips to this model
- `userdata` is `mmcblk0p51`

If USB charges but shows no data, flip the USB-C plug. That fixed it for us.

## 2. Get the sources (Proven for the default set; kernel and images not yet downloaded with this script)

On Linux, WSL or Git Bash:

```bash
./scripts/fetch-upstream.sh            # patches, guides and tools
./scripts/fetch-upstream.sh kernel     # kernel source; use a Linux filesystem
./scripts/fetch-upstream.sh images     # test images, about 1 GB
```

Files land in `upstream/`, which Git ignores. Versions are pinned and downloads are checked.

### Build the kernel (Proven)

Run as root in Alpine Linux 3.25. On Windows, Alpine in WSL works. Needs about 15 GB of space.

```sh
sh scripts/setup-build-env.sh       # Debian 11 and Clang 12.0.5 in /opt/t225-build
sh scripts/build-kernel.sh stock    # optional: the unmodified kernel
sh scripts/build-kernel.sh linux    # patched, with Wi-Fi and Bluetooth modules
```

Results land in `/opt/t225-build/out/linux`. They have **not been started on a tablet yet**.

### Preview the interface (Proven)

In the same Alpine system, with a graphical session (WSL has one built in):

```sh
apk add phosh phoc stevia phosh-mobile-settings firefox-esr rnote nautilus \
  gnome-text-editor gnome-console gnome-calculator gnome-control-center gnome-backgrounds \
  adwaita-icon-theme mesa-dri-gallium mesa-gl mesa-egl font-noto font-noto-cjk font-noto-arabic \
  dbus flatpak gnome-keyring xdg-desktop-portal xdg-desktop-portal-gtk openjdk21-jre-headless
sh preview/run.sh
```

On Windows you can double-click `preview/open-preview.cmd` instead (WSL distro named `Alpine`).

For Spotify and manga (Komikku), after the first run, as the `tablet` user:

```sh
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user flathub dev.diegovsky.Riff info.febvre.Komikku
```

Only if you need Mihon's extensions: for the Manga icon in the app list, put
[Suwayomi's `.jar`](https://github.com/Suwayomi/Suwayomi-Server/releases) (tested: v2.4.2373) at
`/opt/suwayomi/Suwayomi-Server.jar`. It runs Mihon's extensions. To get your sources:

1. Open **Settings > Browse > Extension stores** and add your store's address. Keiyoushi's is
   `https://github.com/keiyoushi/extensions/raw/repo/index.pb`.
2. Install sources under **Browse > Extensions**.
3. To bring your library over, make a backup in Mihon and restore it in Suwayomi's settings.

Controls: drag up from the line at the bottom for home and open apps; tap an app's card to return
to it; drag the card up to close it; drag down from the top bar for quick settings.

On Windows, move the window with **Win + Shift + arrow**. Moving it with a script stops clicks
from reaching it.

## 3. Back up (Documented)

Follow [BACKUP.md](BACKUP.md). Do not continue without two matching backups.

## 4. Unlock the bootloader (Documented)

**Erases everything and trips Knox permanently.** Remove your Google and Samsung accounts first.

1. In Developer options, turn on **OEM unlocking**.
2. Turn the tablet off. Hold **Volume Up + Volume Down** and plug in USB.
3. At the warning screen, **long-press Volume Up**, then press Volume Up to confirm.
4. Let Android start once, and connect to Wi-Fi.

## 5. Install a custom recovery (Not ready)

A recovery for the SM-T225 exists, but its author warns that touch depends on the panel and
firmware. Keep a USB mouse and adapter handy. Exact steps will follow once tested.

## 6. Install Linux (Not ready)

## 7. Wi-Fi and sound (Not ready)

## 8. Apps (Not ready)

## If you use the third-party alpha image

It has a published default password (`1234`). Change it, and regenerate the SSH host keys with
`rm /etc/ssh/ssh_host_* && ssh-keygen -A`, before connecting to any network.
