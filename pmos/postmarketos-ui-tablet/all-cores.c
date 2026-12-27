// Lets everything that draws with pixman (sway, GTK through cairo) use all processor cores.
// There is no graphics driver on this tablet, and pixman works on one core. This library is loaded before it (LD_PRELOAD),
// takes over its drawing calls, cuts big ones into strips, and draws the strips side by side.
// Built without a C library of its own, so the same file works in Alpine (musl) and in Flatpak apps (glibc). Nothing here may
// depend on the size of their types: hence the simple locks, and the roomy attribute below.
// It also keeps the memory of big temporary pictures for the next one: getting 4 MB from the kernel takes 6 ms every time.
// And it makes GTK redraw only what changed, and the browser scroll and play video faster; see the end.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/futex.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stddef.h>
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
static void enlarge(int row, int rows);
static struct { // the job
  enum { DRAW, FILL, ENLARGE } kind;
  int op;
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
    if (job.kind == ENLARGE)
      enlarge(row, rows);
    else if (job.kind == FILL)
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
      job.kind = DRAW, job.op = op, job.src = src, job.mask = mask, job.dst = dst;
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
    job.kind = FILL, job.bits = bits, job.stride = stride, job.bpp = bpp, job.x = x, job.y = y, job.w = w, job.color = color, job.end = h;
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

#ifdef __aarch64__
#include <arm_neon.h>

// The browser is changed in memory while it starts, in three places. Only where exactly the known bytes are: another version is left alone
// and is slow again. Then look for the same bytes elsewhere in it.
enum { TILES = 0x832888, BLUR = 0xa64bdcb, PIPELINE = 0x8df820, PAGE = 4096 }; // qt6-qtwebengine 6.140.0-r7

// 1. It cuts a page into tiles. Moving one should be a copy, but Skia does that only for a tile that starts in the corner of its
// picture, and these have an edge of one pixel around them. All others go through its general way, which works out for every pixel where
// it comes from: 20 ms for a screen, and this is what made scrolling stutter. Skia has a switch for this (SK_DRAWBITMAPRECT_FAST_OFFSET
// in SkBitmapDevice::drawImageRect), but Alpine's Qt is built without it, and building that takes a day.
// So the question "does it start in the corner?" is replaced by "does it lie on whole pixels?", as the switch does.
static const uint32_t corner[16] = {0xbd4093fe, 0x1e2023c8, 0x54001a41, 0xbd4097fd, 0x1e2023a8, 0x540019e1, 0xbd4143fc, 0xbd409bfb,
                                    0x5e21db9c, 0x1e3b2380, 0x54001941, 0xbd4147fa, 0xbd409ff9, 0x5e21db5a, 0x1e392340, 0x540018a1};
static const uint32_t whole[16] = {
    0x3dc027fe, // ldr q30, [sp, #0x90]   the part of the picture that is wanted: left, top, right, bottom
    0x3dc057fd, // ldr q29, [sp, #0x150]  the same in whole pixels
    0x4e21dbbd, // scvtf v29.4s, v29.4s
    0x4e3de7de, // fcmeq v30.4s, v30.4s, v29.4s
    0x6eb1abde, // uminv s30, v30.4s
    0x1e2603c0, // fmov w0, s30
    0x340019c0, // cbz w0, the general way
    0x14000009, // b the copy
    0xd503201f, 0xd503201f, 0xd503201f, 0xd503201f, 0xd503201f, 0xd503201f, 0xd503201f, 0xd503201f, // never reached
};

// 2. Frosted glass (backdrop-filter) blurs everything behind it again for every picture. Without a graphics chip a page with it got
// 2 pictures a second, and 19 without. So the browser no longer knows the word, and pages use what they have for such browsers.
static const char blur[16] = "backdrop-filter", no_blur[16] = "backdrop-f1lter";

// 3. Skia draws a picture in another size, such as a video, with a list of steps that it runs for every eight pixels. Alpine's build of
// them is slow: 12 pictures a second for a video on the whole screen. This recognizes that one list and does its work
// with vector instructions, on all cores. All other lists run as before.
enum { SEED = 0x8ce0e0, MATRIX = 0x8ce9c0, SMOOTH = 0x8ece40, SWAP = 0x8cc5c0, OPAQUE = 0x8ce4a0, STORE = 0x8eccc0, END = 0x8cc400 };
enum { WIDEST = 4096 };
typedef struct {
  char *what;
  const void *with;
} step;
typedef void pipeline(size_t, size_t, size_t, size_t, step *, void *, size_t, uint8_t *);
struct source {
  const uint32_t *pixels;
  int stride;
  float w, h;
};
struct target {
  uint32_t *pixels;
  int stride;
};
static pipeline *real_pipeline;
static char *engine;
static int alone; // the processes that show pages may not start threads of ours
struct scaled {
  struct source from;
  struct target to;
  const float *matrix; // width, height, left, top
  int x, y, w;
  uint32_t opaque;
  int32_t at[WIDEST];   // for each column: the left one of the two pixels it lies between
  uint8_t part[WIDEST]; // and how much of the right one, of 128
};
static struct scaled big, *shared = &big; // for all cores; the lock is held

static int32_t between(float at, int size, uint8_t *part) {
  if (!(at > 0)) // also if it isn't a number
    return *part = 0;
  if (at >= size - 1)
    return *part = 128, size - 2;
  int32_t whole = at;
  *part = (at - whole) * 128 + .5f;
  return whole;
}

static void across(const struct scaled *s, int row, uint32_t *out) { // one row of the source, in the new width
  const uint32_t *in = s->from.pixels + (ptrdiff_t)row * s->from.stride;
  int i = 0;
  for (; i + 2 <= s->w; i += 2) {
    uint32x2_t a = vld1_u32(in + s->at[i]), b = vld1_u32(in + s->at[i + 1]);
    uint8x8_t left = vreinterpret_u8_u32(vzip1_u32(a, b)), right = vreinterpret_u8_u32(vzip2_u32(a, b));
    uint8x8_t part = vext_u8(vdup_n_u8(s->part[i]), vdup_n_u8(s->part[i + 1]), 4);
    vst1_u32(out + i, vreinterpret_u32_u8(vrshrn_n_u16(vmlal_u8(vmull_u8(left, vsub_u8(vdup_n_u8(128), part)), right, part), 7)));
  }
  for (; i < s->w; i++) {
    uint8x8_t a = vld1_u8((const uint8_t *)(in + s->at[i]));
    uint8x8_t b = vext_u8(a, a, 4), part = vdup_n_u8(s->part[i]);
    vst1_lane_u32(out + i, vreinterpret_u32_u8(vrshrn_n_u16(vmlal_u8(vmull_u8(a, vsub_u8(vdup_n_u8(128), part)), b, part), 7)), 0);
  }
}

static void scale(const struct scaled *s, int row, int rows) {
  uint32_t lines[2][WIDEST], *upper = lines[0], *lower = lines[1];
  int have = -9; // the source row in "upper"; the next one is in "lower"
  for (int y = s->y + row; y < s->y + row + rows; y++) {
    uint8_t part;
    int want = between((y + .5f) * s->matrix[1] + s->matrix[3] - .5f, s->from.h, &part);
    if (want == have + 1) {
      uint32_t *t = upper;
      upper = lower, lower = t;
      across(s, want + 1, lower);
    } else if (want != have)
      across(s, want, upper), across(s, want + 1, lower);
    have = want;
    uint32_t *out = s->to.pixels + (ptrdiff_t)y * s->to.stride + s->x;
    uint8x8_t b = vdup_n_u8(part), a = vdup_n_u8(128 - part);
    uint32x4_t opaque = vdupq_n_u32(s->opaque);
    int i = 0;
    for (; i + 4 <= s->w; i += 4) {
      uint8x16_t u = vreinterpretq_u8_u32(vld1q_u32(upper + i)), l = vreinterpretq_u8_u32(vld1q_u32(lower + i));
      uint8x8_t first = vrshrn_n_u16(vmlal_u8(vmull_u8(vget_low_u8(u), a), vget_low_u8(l), b), 7);
      uint8x8_t second = vrshrn_n_u16(vmlal_u8(vmull_u8(vget_high_u8(u), a), vget_high_u8(l), b), 7);
      vst1q_u32(out + i, vorrq_u32(vreinterpretq_u32_u8(vcombine_u8(first, second)), opaque));
    }
    for (; i < s->w; i++) {
      uint8x8_t u = vreinterpret_u8_u32(vdup_n_u32(upper[i])), l = vreinterpret_u8_u32(vdup_n_u32(lower[i]));
      out[i] = vget_lane_u32(vreinterpret_u32_u8(vrshrn_n_u16(vmlal_u8(vmull_u8(u, a), l, b), 7)), 0) | s->opaque;
    }
  }
}
static void enlarge(int row, int rows) { scale(shared, row, rows); }

static int known(const step *p, struct scaled *s) { // is it the list for a picture in another size?
  const step *q = p;
  int swaps = 0;
  if ((q++)->what != engine + SEED || q->what != engine + MATRIX)
    return 0;
  s->matrix = (q++)->with;
  if (q->what != engine + SMOOTH)
    return 0;
  s->from = *(const struct source *)(q++)->with, s->opaque = 0;
  for (;; q++)
    if (q->what == engine + SWAP)
      swaps++;
    else if (q->what == engine + OPAQUE)
      s->opaque = 0xff000000; // red and blue may be swapped, this isn't
    else
      break;
  if (swaps % 2 || q->what != engine + STORE || q[1].what != engine + END)
    return 0;
  s->to = *(const struct target *)q->with;
  return s->from.w >= 2 && s->from.h >= 2;
}

static void our_pipeline(size_t x, size_t y, size_t right, size_t bottom, step *p, void *a, size_t b, uint8_t *c) {
  struct scaled small, *s = &small;
  int w = right - x, h = bottom - y, together_ = 0;
  if (x >= right || y >= bottom || w < 8 || w > WIDEST || !known(p, s))
    return real_pipeline(x, y, right, bottom, p, a, b, c);
  if (!alone && (int64_t)w * h >= SMALL && h >= 2 * STRIP && ours()) {
    big.from = s->from, big.to = s->to, big.matrix = s->matrix, big.opaque = s->opaque;
    s = &big, together_ = 1;
  }
  s->x = x, s->y = y, s->w = w;
  for (int i = 0; i < w; i++)
    s->at[i] = between((s->x + i + .5f) * s->matrix[0] + s->matrix[2] - .5f, s->from.w, &s->part[i]);
  if (!together_)
    return scale(s, 0, h);
  job.kind = ENLARGE, job.end = h;
  together();
  atomic_flag_clear(&one);
}

static void fresh(void *code, size_t size) { // the processor may still hold the old words. The ready-made function for this is in a library we don't have
  __asm__ volatile("dc cvau, %0\n dc cvau, %1\n dsb ish\n ic ivau, %0\n ic ivau, %1\n dsb ish\n isb" ::"r"(code), "r"((char *)code + size - 1));
}

static int amend(char *base, size_t at, const void *was, const void *now, size_t size) {
  char *here = base + at, *page = here - (uintptr_t)here % PAGE, there[64];
  struct { // the library may be shorter than expected, so ask the kernel instead of reading beyond its end
    const void *at;
    size_t size;
  } from = {here, size}, to = {there, size};
  if (syscall(SYS_process_vm_readv, getpid(), &to, 1, &from, 1, 0) != (long)size)
    return 0;
  for (size_t i = 0; i < size; i++)
    if (there[i] != ((const char *)was)[i])
      return 0;
  if (mprotect(page, PAGE, PROT_READ | PROT_WRITE)) // no other thread runs yet
    return 0;
  for (size_t i = 0; i < size; i++)
    ((volatile char *)here)[i] = ((const char *)now)[i];
  fresh(here, size);
  return !mprotect(page, PAGE, PROT_READ | PROT_EXEC);
}

static void hook(char *base) { // puts our_pipeline before the one that is there
  static const uint32_t was[4] = {0xd503233f, 0xa9b87bfd, 0xf10000ff, 0x910003fd}; // paciasp; stp x29, x30, [sp, #-0x80]!; cmp x7, #0; mov x29, sp
  uint32_t *way = mmap(NULL, PAGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0); // to the real one: its beginning, and a jump behind that
  if (way == MAP_FAILED)
    return;
  struct {
    uint32_t load, jump; // ldr x16, the address that follows; br x16
    void *to;
  } there = {0x58000050, 0xd61f0200, base + PIPELINE + sizeof was}, here = {0x58000050, 0xd61f0200, (void *)our_pipeline};
  for (int i = 0; i < 4; i++)
    way[i] = was[i], way[i + 4] = ((uint32_t *)&there)[i];
  fresh(way, 32);
  if (mprotect(way, PAGE, PROT_READ | PROT_EXEC))
    return;
  real_pipeline = (pipeline *)way, engine = base;
  amend(base, PIPELINE, was, &here, sizeof was);
}

__attribute__((constructor)) static void begin(void) {
  void *browser = dlopen("libQt6WebEngineCore.so.6", RTLD_NOW | RTLD_NOLOAD);
  Dl_info where;
  if (!browser || !dladdr(dlsym(browser, "_Z17qWebEngineVersionv"), &where))
    return;
  char words[256];
  int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC), n = read(fd, words, sizeof words);
  close(fd);
  for (int i = 0; i + 7 <= n; i++)
    alone |= words[i] == '-' && words[i + 1] == '-' && words[i + 2] == 't' && words[i + 3] == 'y' && words[i + 4] == 'p' && words[i + 5] == 'e' && words[i + 6] == '=';
  if (amend(where.dli_fbase, TILES, corner, whole, sizeof corner)) // then it is the version we know
    hook(where.dli_fbase);
  amend(where.dli_fbase, BLUR, blur, no_blur, sizeof blur);
}
#else
static void enlarge(int row, int rows) {}
#endif
