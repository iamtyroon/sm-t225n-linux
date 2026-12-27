// Lets everything that draws with pixman (sway, GTK through cairo) use all processor cores.
// There is no graphics driver on this tablet, and pixman works on one core. This library is loaded before it (LD_PRELOAD),
// takes over its drawing calls, cuts big ones into strips, and draws the strips side by side.
// Built without a C library of its own, so the same file works in Alpine (musl) and in Flatpak apps (glibc). Nothing here may
// depend on the size of their types: hence the simple locks, and the roomy attribute below.
// It also keeps the memory of big temporary pictures for the next one: getting 4 MB from the kernel takes 6 ms every time.
// And it makes GTK redraw only what changed, and the browser copy what only moved; see the end.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <linux/futex.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

enum { SMALL = 24000, STRIP = 24, MAX = 7, WATCH = 60 }; // pixels, rows, helpers, microseconds to look for more work before sleeping
enum { BIG = 1 << 20, HUGE = 32 << 20, KEPT = 2, KEEP = 2 }; // bytes, bytes, how many pictures, seconds

typedef void image;
typedef void composite(int, image *, image *, image *, int32_t, int32_t, int32_t, int32_t, int32_t, int32_t, int32_t, int32_t);
typedef image *create(int, int, int, uint32_t *, int);
typedef int fill(uint32_t *, int, int, int, int, int, int, uint32_t);

static composite *real_composite; // all are looked up, so programs without pixman don't load it
static fill *real_fill;
static uint32_t *(*data_of)(image *);
static int (*height_of)(image *);
static create *real_create;
static void (*when_destroyed)(image *, void (*)(image *, void *), void *);
static struct { // the job
  int fill, op;
  image *src, *mask, *dst;
  int32_t sx, sy, mx, my, dx, dy, w;
  uint32_t *bits, color;
  int stride, bpp, x, y;
  int end;
} job;
static atomic_int next_row, open_, inside, turn, sleeping;
static int helpers = -1;
static atomic_int found;
static atomic_flag one = ATOMIC_FLAG_INIT; // one job at a time; a second program thread draws alone meanwhile
static pid_t owner;

static void nap(atomic_int *at, int while_, int at_most) {
  struct timespec t = {KEEP + 1, 0};
  syscall(SYS_futex, at, FUTEX_WAIT_PRIVATE, while_, at_most ? &t : NULL, NULL, 0);
}
static void wake(atomic_int *at, int n) { syscall(SYS_futex, at, FUTEX_WAKE_PRIVATE, n, NULL, NULL, 0); }
static int64_t micros(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}

static void strips(void) {
  int row;
  while ((row = atomic_fetch_add(&next_row, STRIP)) < job.end) {
    int rows = job.end - row < STRIP ? job.end - row : STRIP;
    if (job.fill)
      real_fill(job.bits, job.stride, job.bpp, job.x, job.y + row, job.w, rows, job.color);
    else
      real_composite(job.op, job.src, job.mask, job.dst, job.sx, job.sy + row, job.mx, job.my + row, job.dx, job.dy + row, job.w, rows);
  }
}

struct block { // before the pixels
  size_t size;
  int64_t since;
  char room[4096 - 16];
};
static struct block *kept[KEPT];
static atomic_flag shelf = ATOMIC_FLAG_INIT; // only held for a few instructions

static void give_back(image *_, void *at) {
  struct block *b = at;
  b->since = micros();
  while (atomic_flag_test_and_set(&shelf))
    ;
  for (int i = 0; i < KEPT && b; i++)
    if (!kept[i] || kept[i]->size < b->size) {
      struct block *smaller = kept[i];
      kept[i] = b, b = smaller;
    }
  atomic_flag_clear(&shelf);
  if (b)
    munmap(b, b->size);
}

static struct block *take(size_t size) {
  struct block *b = NULL;
  while (atomic_flag_test_and_set(&shelf))
    ;
  for (int i = 0; i < KEPT && !b; i++)
    if (kept[i] && kept[i]->size >= size && kept[i]->size <= 2 * size)
      b = kept[i], kept[i] = NULL;
  atomic_flag_clear(&shelf);
  if (b)
    return b;
  b = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (b == MAP_FAILED)
    return NULL;
  b->size = size;
  return b;
}

static int tidy(void) { // unmaps what nobody used for a while; is anything left?
  int left = 0;
  while (atomic_flag_test_and_set(&shelf))
    ;
  for (int i = 0; i < KEPT; i++)
    if (kept[i]) {
      if (micros() - kept[i]->since > KEEP * 1000000LL)
        munmap(kept[i], kept[i]->size), kept[i] = NULL;
      else
        left = 1;
    }
  atomic_flag_clear(&shelf);
  return left;
}

// Asks for at least this much processor speed (of 1024) while this thread runs. Otherwise the speed only goes up after the
// first pictures of a swipe came too late. Programs it starts don't get this.
static void hurry(void) {
  struct {
    uint32_t size, policy;
    uint64_t flags;
    int32_t nice;
    uint32_t priority;
    uint64_t runtime, deadline, period;
    uint32_t least, most;
  } a = {.size = 56, .flags = 0x01 | 0x08 | 0x10 | 0x20 /* reset on fork, keep policy, keep parameters, least speed */, .least = 700};
  syscall(SYS_sched_setattr, 0, &a, 0); // older kernels refuse; then it is only slower
}

static void *helper(void *tidies) {
  int seen = 0;
  hurry();
  for (;;) {
    int64_t since = micros();
    while (atomic_load(&turn) == seen) {
      if (micros() - since < WATCH) {
#ifdef __aarch64__
        __asm__ volatile("yield");
#endif
        continue;
      }
      atomic_fetch_add(&sleeping, 1);
      nap(&turn, seen, tidies && tidy());
      atomic_fetch_sub(&sleeping, 1);
    }
    seen = atomic_load(&turn);
    atomic_fetch_add(&inside, 1);
    if (atomic_load(&open_)) // else it is done already: nobody waits for a helper that comes late
      strips();
    if (atomic_fetch_sub(&inside, 1) == 1)
      wake(&inside, 1);
  }
  return NULL;
}

static void start(void) {
  owner = getpid();
  helpers = 0;
  hurry();
  long cores = sysconf(_SC_NPROCESSORS_ONLN) - 1;
  if (getenv("ALL_CORES"))
    cores = atoi(getenv("ALL_CORES")) - 1;
  sigset_t all, old;
  sigfillset(&all);
  pthread_sigmask(SIG_BLOCK, &all, &old); // signals are for the program itself
  union {
    pthread_attr_t a;
    char room[256];
  } small;
  pthread_attr_init(&small.a);
  pthread_attr_setstacksize(&small.a, 256 * 1024); // pixman keeps rows of pixels on the stack
  pthread_attr_setdetachstate(&small.a, PTHREAD_CREATE_DETACHED);
  for (int i = 0; i < cores && i < MAX; i++) {
    pthread_t t;
    helpers += !pthread_create(&t, &small.a, helper, i ? NULL : &t);
  }
  pthread_sigmask(SIG_SETMASK, &old, NULL);
}

// Everyone who is there draws, then this waits for those still at it. The job is set and the lock is held.
static void together(void) {
  atomic_store(&next_row, 0);
  atomic_store(&open_, 1);
  atomic_fetch_add(&turn, 1);
  if (atomic_load(&sleeping))
    wake(&turn, INT_MAX);
  strips();
  atomic_store(&open_, 0);
  int left;
  int64_t since = micros();
  while ((left = atomic_load(&inside)))
    if (micros() - since > WATCH)
      nap(&inside, left, 0);
}

static int ours(void) { // may the helpers do this one? Then the lock is held.
  if (atomic_flag_test_and_set(&one))
    return 0;
  if (helpers < 0)
    start();
  if (helpers > 0 && owner == getpid()) // after a fork the helpers are gone
    return 1;
  atomic_flag_clear(&one);
  return 0;
}

static void find(void) { // on first use: Python, for one, loads pixman long after this library
  if (atomic_load(&found))
    return;
  void *pixman = dlopen("libpixman-1.so.0", RTLD_NOW | RTLD_NOLOAD);
  real_fill = (fill *)dlsym(pixman, "pixman_fill");
  data_of = (uint32_t * (*)(image *)) dlsym(pixman, "pixman_image_get_data");
  height_of = (int (*)(image *))dlsym(pixman, "pixman_image_get_height");
  real_create = (create *)dlsym(pixman, "pixman_image_create_bits");
  when_destroyed = (void (*)(image *, void (*)(image *, void *), void *))dlsym(pixman, "pixman_image_set_destroy_function");
  real_composite = (composite *)dlsym(pixman, "pixman_image_composite32");
  atomic_store(&found, 1); // twice at the same time does no harm
}
void pixman_image_composite32(int op, image *src, image *mask, image *dst, int32_t sx, int32_t sy, int32_t mx, int32_t my, int32_t dx, int32_t dy, int32_t w, int32_t h) {
  find();
  if ((int64_t)w * h >= SMALL && h >= 2 * STRIP) {
    int from = dy < 0 ? -dy : 0, tall = height_of(dst), to = dy + (int64_t)h > tall ? tall - dy : h;
    uint32_t *a = data_of(src), *b = data_of(dst);
    if (to - from >= 2 * STRIP && a != b && ours()) { // not when a picture is moved within itself
      real_composite(op, src, mask, dst, sx, sy, mx, my, dx, dy, 0, 0); // draws nothing, but prepares the pictures, which isn't safe side by side
      job.fill = 0, job.op = op, job.src = src, job.mask = mask, job.dst = dst;
      job.sx = sx, job.sy = sy + from, job.mx = mx, job.my = my + from, job.dx = dx, job.dy = dy + from, job.w = w, job.end = to - from;
      together();
      atomic_flag_clear(&one);
      return;
    }
  }
  real_composite(op, src, mask, dst, sx, sy, mx, my, dx, dy, w, h);
}

int pixman_fill(uint32_t *bits, int stride, int bpp, int x, int y, int w, int h, uint32_t color) {
  find();
  if ((int64_t)w * h >= SMALL * 4 && h >= 2 * STRIP && (bpp == 32 || bpp == 16 || bpp == 8) && ours()) {
    job.fill = 1, job.bits = bits, job.stride = stride, job.bpp = bpp, job.x = x, job.y = y, job.w = w, job.color = color, job.end = h;
    together();
    atomic_flag_clear(&one);
    return 1;
  }
  return real_fill(bits, stride, bpp, x, y, w, h, color);
}

image *pixman_image_create_bits(int format, int w, int h, uint32_t *bits, int stride) {
  find();
  int64_t row = ((int64_t)w * (format >> 24) + 31) / 32 * 4; // as pixman does; the first byte of a format is its bits per pixel
  if (!bits && w > 0 && h > 0 && row * h >= BIG && row * h <= HUGE && helpers > 0 && owner == getpid() && format >> 24 == 32) {
    struct block *b = take(sizeof(struct block) + row * h);
    if (b) {
      uint32_t *pixels = (uint32_t *)(b + 1);
      pixman_fill(pixels, row / 4, 32, 0, 0, w, h, 0);
      image *made = real_create(format, w, h, pixels, row);
      if (made) {
        when_destroyed(made, give_back, b);
        return made;
      }
      munmap(b, b->size);
    }
  }
  return real_create(format, w, h, bits, stride);
}

// GTK draws into two pictures in turn, and notes for each what changed while the other was in use. But it notes all it redrew, which
// includes the notes of the other one. So once everything was drawn, everything is drawn again each time, even for a pressed button:
// 50 ms here, in which the finger waits. (gdkcairocontext-wayland.c, begin_frame, in 4.24 and later. Elsewhere it goes unseen:
// with a graphics chip the compositor gives the picture back at once, and GTK needs only one.)
// So: when GTK adds a picture's notes to what changed now, remember what changed, and note only that.
// This needs font hinting off (session.sh): it makes letters a pixel taller than GTK and cairo think, and bits of old text stay.
typedef void region;
static __thread region *fetched, *redrawn, *changed; // the notes GTK looked at last; what it redraws now, and why
static void *(*real_data)(void *, const void *);
static int (*real_union)(region *, const region *);
static region *(*real_copy)(const region *);
static void (*real_destroy)(region *);

static void find_cairo(void) {
  if (real_destroy)
    return;
  void *cairo = dlopen("libcairo.so.2", RTLD_NOW | RTLD_NOLOAD);
  real_data = (void *(*)(void *, const void *))dlsym(cairo, "cairo_surface_get_user_data");
  real_union = (int (*)(region *, const region *))dlsym(cairo, "cairo_region_union");
  real_copy = (region * (*)(const region *)) dlsym(cairo, "cairo_region_copy");
  real_destroy = (void (*)(region *))dlsym(cairo, "cairo_region_destroy");
}

void *cairo_surface_get_user_data(void *surface, const void *key) {
  find_cairo();
  return fetched = real_data(surface, key);
}

int cairo_region_union(region *to, const region *with) {
  find_cairo();
  if (with && with == fetched && to != with) {
    real_destroy(changed); // nothing, or left from a frame that wasn't finished
    changed = real_copy(to), redrawn = to;
  } else if (changed && with == redrawn && to == fetched)
    with = changed;
  return real_union(to, with);
}

region *cairo_region_copy(const region *of) { // GTK's first note for a picture
  find_cairo();
  return real_copy(changed && of == redrawn && !fetched ? changed : of);
}

void cairo_region_destroy(region *r) {
  find_cairo();
  if (r && r == redrawn)
    real_destroy(changed), changed = redrawn = NULL;
  if (r == fetched)
    fetched = NULL;
  real_destroy(r);
}

// The browser cuts a page into tiles. Moving one should be a copy, but Skia does that only for a tile that starts in the corner of its
// picture, and these have an edge of one pixel around them. All others go through its general way, which works out for every pixel where
// it comes from: 20 ms for a screen, and this is what made scrolling stutter. Skia has a switch for this (SK_DRAWBITMAPRECT_FAST_OFFSET
// in SkBitmapDevice::drawImageRect), but Alpine's Qt is built without it, and building that takes a day.
// So the question "does it start in the corner?" is replaced in memory by "does it lie on whole pixels?", as the switch does. Only if
// exactly the known code is there: another version of the browser is left alone and is slow again. Then look for these 16 words in it.
static void whole_tiles(void) {
  enum { AT = 0x832888, PAGE = 4096 }; // qt6-qtwebengine 6.140.0-r7
  static const uint32_t corner[16] = {0xbd4093fe, 0x1e2023c8, 0x54001a41, 0xbd4097fd, 0x1e2023a8, 0x540019e1, 0xbd4143fc, 0xbd409bfb,
                                      0x5e21db9c, 0x1e3b2380, 0x54001941, 0xbd4147fa, 0xbd409ff9, 0x5e21db5a, 0x1e392340, 0x540018a1};
  static const uint32_t whole[8] = {
      0x3dc027fe, // ldr q30, [sp, #0x90]   the part of the picture that is wanted: left, top, right, bottom
      0x3dc057fd, // ldr q29, [sp, #0x150]  the same in whole pixels
      0x4e21dbbd, // scvtf v29.4s, v29.4s
      0x4e3de7de, // fcmeq v30.4s, v30.4s, v29.4s
      0x6eb1abde, // uminv s30, v30.4s
      0x1e2603c0, // fmov w0, s30
      0x340019c0, // cbz w0, the general way
      0x14000009, // b the copy
  };
  void *browser = dlopen("libQt6WebEngineCore.so.6", RTLD_NOW | RTLD_NOLOAD);
  Dl_info where;
  if (!browser || !dladdr(dlsym(browser, "_Z17qWebEngineVersionv"), &where))
    return;
  const char *code = (char *)where.dli_fbase + AT, *page = code - (uintptr_t)code % PAGE;
  struct { // the library may be shorter than expected, so ask the kernel instead of reading beyond its end
    const void *at;
    size_t size;
  } from = {code, sizeof corner}, to;
  uint32_t there[16];
  to.at = there, to.size = sizeof there;
  if (syscall(SYS_process_vm_readv, getpid(), &to, 1, &from, 1, 0) != sizeof there)
    return;
  for (int i = 0; i < 16; i++)
    if (there[i] != corner[i])
      return;
  if (mprotect((void *)page, PAGE, PROT_READ | PROT_WRITE)) // no other thread runs yet
    return;
  for (int i = 0; i < 8; i++)
    ((volatile uint32_t *)code)[i] = whole[i];
#ifdef __aarch64__ // the processor may still hold the old words; the ready-made function for this is in a library we don't have
  __asm__ volatile("dc cvau, %0\n dc cvau, %1\n dsb ish\n ic ivau, %0\n ic ivau, %1\n dsb ish\n isb" ::"r"(code), "r"(code + sizeof whole - 4));
#endif
  mprotect((void *)page, PAGE, PROT_READ | PROT_EXEC);
}
__attribute__((constructor)) static void begin(void) { whole_tiles(); }
