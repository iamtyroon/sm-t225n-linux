# Backup and restore

**Status: not yet tried on an SM-T225N.** The commands come from a
[guide proven on the SM-T227U](https://github.com/srnoth/galaxy-tab-a7-lite-lineageos/blob/4fc50c40c2d2da0ead101d969a9d46d1b52c8fa9/docs/conversion-playbook.md),
a closely related model. If BootROM mode does not work on yours, stop: do not unlock.

## Never upload a backup

It contains your IMEI, radio calibration and device keys. Publishing it exposes your
tablet's identity, and writing it to someone else's tablet can break theirs. Keep it
encrypted, in two places, offline. `.gitignore` blocks common image files, but check
`git status` before every commit.

## Back up

Use a real Linux computer or a live USB, not a virtual machine.

1. Install mtkclient at the commit in [SOURCES.md](SOURCES.md).
2. Turn the tablet fully off and unplug it.
3. Start the command below. It waits for the tablet.
4. Hold **Volume Up**, plug in USB, and keep holding until it connects.

```bash
python mtk.py rl ~/t225n-backup/pass1 --skip userdata
```

Turn the tablet off, enter the mode again, then save the preloader:

```bash
python mtk.py r preloader ~/t225n-backup/preloader.bin --parttype boot1
```

Repeat the first command into `pass2` and compare:

```bash
diff <(cd ~/t225n-backup/pass1 && sha256sum *) <(cd ~/t225n-backup/pass2 && sha256sum *) && echo MATCH
```

No `MATCH` means no reliable backup. If Android ran between the passes, some partitions can
differ legitimately, so do both passes without starting Android.

`userdata` is skipped. Copy your personal files off separately.

## Restore

- **One partition:** `python mtk.py w boot ~/t225n-backup/pass1/boot.bin`
- **All of Android:** flash the full stock firmware for your exact model with Odin. Never use
  firmware with an **older bootloader revision**; that can permanently break the tablet.
- `efs`, `nvram`, `nvdata` and the other identity partitions: restore only from **this
  tablet's own backup**, and only if they are damaged.

Knox stays tripped after a restore.
