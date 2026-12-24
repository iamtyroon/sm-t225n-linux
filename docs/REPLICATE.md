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
