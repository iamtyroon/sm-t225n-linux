# Install this on your own tablet

| Mark | Meaning |
|---|---|
| Proven | Done on our SM-T225N |
| Documented | Works for someone else, on this or a related model |
| Untested | Should work, but nobody has done it exactly like this |

**What to expect.** Most of a day, mainly building and downloading. You need a PC with Linux, or Windows with WSL, and about
40 GB of free space. We installed once, on one tablet, and fixed things on the running tablet afterwards. Nobody has
yet followed this page from start to finish, so read it all first. If something differs, stop and look in [LOG.md](LOG.md).

Only want to look? [Try the interface on a PC](#try-the-interface-on-a-pc-proven).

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
- `boot` is `mmcblk0p38` and `userdata` is `mmcblk0p51`

If USB charges but shows no data, flip the USB-C plug. That fixed it for us.

## 2. Build (Proven, except where noted)

Everything here runs as root in Alpine Linux 3.25. On Windows, use Alpine in WSL.

```sh
./scripts/fetch-upstream.sh          # needs bash, git and curl
sh scripts/setup-build-env.sh        # Debian 11 and Clang 12.0.5 in /opt/t225-build
sh scripts/build-kernel.sh linux     # about 15 GB of space
OUT=/root/tablet-out TIMEZONE=Europe/London sh scripts/build-image.sh
```

`OUT` must be outside this repo. You get:

| File | What it is |
|---|---|
| `$OUT/boot.img` | Kernel and starter, for the `boot` partition |
| `/opt/pmos/rootfs.img` | The system, about 6 GB, for the `userdata` partition |
| `$OUT/password.txt` | The password of the user `tablet` |
| `$OUT/ssh_key` | The key to log in with SSH. **Never publish these two** |

Note both checksums that the build prints at the end.

We built and installed the full image once, then made later changes on the running tablet. All our packages build with those
changes (`build-image.sh packages`, 2026-12-26), but a **complete new image has not been made or installed since**.

## 3. Back up (Documented)

Follow [BACKUP.md](BACKUP.md). We skipped this, at the owner's own risk. Samsung's firmware can bring Android back, but not
your IMEI and radio calibration if those partitions get damaged. Nothing on this page writes to them.

## 4. Unlock the bootloader (Proven)

**Erases everything and trips Knox permanently.** Remove your Google and Samsung accounts first.

1. In Developer options, turn on **OEM unlocking**.
2. Restart with the cable in the PC and hold **Volume Up + Volume Down** until a warning screen shows.
3. **Long-press Volume Up**, then confirm. A short press goes to download mode instead and unlocks nothing.
4. Let Android start once, and check that the tablet still works.

From now on every start shows a yellow warning. Press **Power** once to continue.

## 5. Write the kernel (Proven)

Use [odin4](https://github.com/Llucs/odin4) on Linux. Its ready-made version did not run on Alpine, so we built 7.3.1 from source.

<details><summary>On Windows: give the USB port to WSL</summary>

Install [usbipd-win](https://github.com/dorssel/usbipd-win). It needs WSL's NAT network mode, which is the default. When the
tablet is in download mode, in PowerShell as administrator the first time:

```powershell
usbipd list
usbipd bind --busid <bus id of 04e8:685d>
usbipd attach --wsl --busid <bus id>
```

After step 6 starts, the tablet is another device, `18d1:d001`. Bind and attach that one too.

</details>

1. Go to download mode: the same buttons as before, then a **short** press of Volume Up.
2. Check, then write:

```sh
cp "$OUT/boot.img" boot.img && tar -H ustar -cf boot.tar boot.img
odin4 -l                                  # must list the tablet
odin4 --check-only -a boot.tar
odin4 --reboot -a boot.tar
```

Before this we also wrote a `vbmeta` with verification turned off and a custom recovery (OrangeFox). Android then restarted
in a loop and the recovery never appeared, so it is not used here. **We don't know if the `vbmeta` is needed.** If the tablet
refuses to start our kernel, that is the first thing to look at.

## 6. Write the system (Proven)

With our kernel and no system, the tablet stops at a simple shell and appears on the PC as a USB network card. The tablet is
`172.16.42.1`.

```sh
telnet 172.16.42.1                        # on the PC: opens the tablet's shell
```

In that shell. **Check the name first. The wrong partition can ruin the tablet for good:**

```sh
grep PARTNAME /sys/class/block/mmcblk0p51/uevent     # must say userdata
nc -l -p 9000 | dd of=/dev/mmcblk0p51 bs=1M; sync
```

On the PC, in another window. It took 6 minutes:

```sh
nc -w 5 172.16.42.1 9000 < /opt/pmos/rootfs.img
stat -L -c %s /opt/pmos/rootfs.img        # the size, for the check below
```

Back in the tablet's shell, read it back. The result must equal the checksum from step 2:

```sh
echo 3 > /proc/sys/vm/drop_caches
dd if=/dev/mmcblk0p51 bs=4096 count=$((SIZE / 4096)) | sha256sum
reboot -f
```

Press Power at the yellow warning. The home screen should appear.

## 7. First start (Proven)

Over the cable:

```sh
ssh -i "$OUT/ssh_key" tablet@172.16.42.1
sudo resize2fs /dev/loop0p2               # use the whole storage; takes seconds
```

Then on the tablet: **Settings > Wi-Fi**, and set a PIN in quick settings (pull down from the top) if you want one. Without a
PIN, anyone who holds the tablet can use the accounts on it.

- **Keiyoushi:** open it, then **Browse > Extension**.
- **Spotify:** open Music and log in. Needs Premium. Not tried by us yet.

## 8. Everyday use

| Do | How |
|---|---|
| Home | Flick up from the bottom edge |
| Open apps | Swipe up slowly from the bottom edge, or stop on the way. Swipe sideways through the cards, tap one to open it, swipe it up to close it. The buttons below put another app beside it or fill the screen |
| Next or previous app | Swipe sideways along the bottom edge. Right is the older one |
| Back | Swipe in from the left or right edge |
| All apps | Swipe up on Home. Hold an app to put it on Home |
| Search | Swipe down on Home |
| Quick settings | Pull down from the top |
| Change Home | Hold anywhere on it: add, move or remove apps and widgets, add pages |
| More apps, themes | App Store and Themes, on Home |
| Screen off and on | Tap the power button. After a minute the tablet sleeps, and only that button wakes it |
| Turn off, restart | Hold the power button for a second |
| Is the cable good? | Plug it into a computer. A pop-up says whether data works. Quick settings shows it too |
| Is it off or asleep? | Tap the power button and wait 3 seconds. Still dark: it is off. Hold the button until the logo shows, then press it once at the yellow warning |

It stays awake while charging, playing sound, downloading or connected with SSH. **Alarms don't ring while it sleeps.**

## 9. Update without buttons (Proven)

The tablet must be awake and on Wi-Fi. This keeps your files.

```sh
export KEY=$OUT/ssh_key PASSWORD_FILE=$OUT/password.txt
scripts/update-tablet.sh <address>                    # our interface; open apps stay open
scripts/update-tablet.sh <address> kernel boot.img    # kernel; checks it and keeps the old one
```

After a kernel update, press Power at the yellow warning. The old kernel is kept in `/var/lib/boot-previous.img`. If a new one
does not start, write the old `boot.img` again as in step 5.

Apps and system, on the tablet: `flatpak update` and `sudo apk upgrade` (both untested here).

## Back to Android (Documented)

Flash Samsung's full firmware for your exact model. Never use one with an **older bootloader revision**; that can permanently
break the tablet. Knox stays tripped. See [BACKUP.md](BACKUP.md).

## Try the interface on a PC (Proven)

In the same Alpine system, with a graphical session (WSL has one built in):

```sh
apk add sway squeekboard angelfish plasma-integration breeze-icons rnote nautilus \
  gnome-text-editor gnome-console gnome-calculator gnome-clocks gnome-weather gnome-control-center gnome-backgrounds \
  adwaita-icon-theme mesa-dri-gallium mesa-gl mesa-egl font-noto font-noto-cjk font-noto-arabic \
  dbus flatpak gnome-keyring xdg-desktop-portal xdg-desktop-portal-gtk \
  swayidle wtype adwaita-fonts-sans gtk4-layer-shell py3-gobject3 py3-cairo font-jetbrains-mono
sh preview/run.sh
```

On Windows you can double-click `preview/open-preview.cmd` instead (WSL distro named `Alpine`).

For Spotify and manga (Komikku), after the first run, as the `tablet` user:

```sh
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user flathub dev.diegovsky.Riff info.febvre.Komikku
```

The idle clock shows after two minutes without a touch. To see it sooner, use quick settings (tap the Wi-Fi icon), or
start the preview with `IDLE_SECONDS=20 sh preview/run.sh`.

The gestures are the same as on the tablet, with the mouse button held down.

On Windows, move the window with **Win + Shift + arrow**. Moving it with a script stops clicks
from reaching it.

## If you use the third-party alpha image

We never used it. It has a published default password (`1234`). Change that, and regenerate the SSH host keys with
`rm /etc/ssh/ssh_host_* && ssh-keygen -A`, before connecting to any network.
