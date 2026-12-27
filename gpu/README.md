# The graphics chip (experiment)

The PowerVR GE8320 can draw in this Linux, with Samsung's own Android driver. The interface doesn't use it: drawing on all
processor cores ([all-cores.c](../pmos/postmarketos-ui-tablet/all-cores.c)) already reaches the screen's 60 frames a second.

| One heavy shader over the full screen, 800x1340 | Frames a second |
|---|---|
| Directly on the chip, at its top speed of 680 MHz | 61 |
| Processor, all eight cores (llvmpipe) | 38 |
| Linux program on the chip, through virgl | 30 |

## How it works

1. Installing this Linux replaces only the user data, so Android's `system` and `vendor` are still in the `super` partition.
   `android-corner.sh` opens them read-only and makes a small Android environment of them.
2. Our kernel already has the kernel half of the driver, in exactly the same version (1.13@5776728). It needs the firmware:
   copy `rgx.fw` and `rgx.sh` from `vendor/firmware` to `/lib/firmware/postmarketos` and restart. Without it, the first
   program that opens the chip leaves the driver in a "bad state" until the next start.
3. `bridge.c` sits between the driver library and the kernel. The library creates render targets with an old call that the
   kernel refuses since a security fix, because it took bare memory addresses. The bridge makes the new call instead: it
   remembers the handles of the memory, and puts protected memory in place first. The kernel's check stays on.
4. For normal Linux programs, `virgl_test_server` runs in the Android environment, and Mesa's `virpipe` driver talks to it.
   We used `virglrenderer-bin` 1.3.0-3 and `libepoxy` 1.5.10-3 from Termux. They look for `libEGL.so.1` and `libGLESv2.so.2`
   in Termux's `lib` folder: link those to `libEGL_mtk.so` and `libGLESv2_mtk.so` in `/vendor/lib64/egl`.

Build the bridge without a C library, for `LD_PRELOAD` inside the Android environment:

```sh
zig cc -target aarch64-linux-musl -O2 -w -fPIC -fno-builtin -mno-outline-atomics -fno-stack-protector -fno-sanitize=all -c -o bridge.o bridge.c
zig ld.lld -shared -z max-page-size=4096 -o libpvrbridge.so bridge.o
```

`shader-test.c` made the numbers above. On the Linux side it needs `EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1
GALLIUM_DRIVER=virpipe VTEST_SOCKET_NAME=...`.

## Not done

- Tested with two small programs only. Not with real apps, long use, sleep, or battery measurements.
- Everything ran as root. Anything for daily use needs its own user with access to the chip only.
- Unbinding and binding the driver while the system runs crashed the tablet. It restarted by itself.
