// The start-up animation with its sound, and the "shutting down" screen. No libraries, so it also runs in the initramfs.
//   gta7lite-splash boot      animation and sound ("boot quiet": no sound); TERM fades out and lets the desktop have the screen
//   gta7lite-splash off       "SHUTTING DOWN" and three dots, until the power goes
//   gta7lite-splash render boot|off FROM TO   60 grey 800x1340 pictures a second to stdout, to look at on a PC
//   gta7lite-splash sound     only the sound
//   gta7lite-splash bench     how long one picture takes
#include <fcntl.h>
#include <math.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
#include <drm/drm.h>
#include <sound/asound.h>

enum { PW = 800, PH = 1340 };         // the panel stands upright
#define CX 670.f                      // everything below is drawn 1340 wide and 800 high, as the tablet is held
#define CY 400.f
#define PI 3.14159265f

static uint8_t grey[PH][PW];
static uint32_t colour[256];
// Each core draws the whole picture, but only its own rows: every CORES-th strip of 16.
enum { CORES = 6 };
static __thread int core;
static __thread float zoom = 1, shake_x, shake_y;
#define MINE(y) ((y) / 16 % CORES == core)
static volatile sig_atomic_t leaving;

static float clamp(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
static float part(float t, float from, float to) { return clamp((t - from) / (to - from)); }
static float smooth(float v) { return v * v * (3 - 2 * v); }
static float out(float v) { v = 1 - v; return 1 - v * v * v; }
static float noise(int n) { uint32_t h = n * 2654435761u; h ^= h >> 15; h *= 2246822519u; h ^= h >> 13; return (h & 0xffff) / 65535.f; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }

// ---- drawing: soft lines with a glow, brightest wins

static void line(float ax, float ay, float bx, float by, float width, float light) {
  if (light <= 0.004f) return;
  ax = CX + (ax - CX) * zoom + shake_x, bx = CX + (bx - CX) * zoom + shake_x;
  ay = CY + (ay - CY) * zoom + shake_y, by = CY + (by - CY) * zoom + shake_y;
  float x0 = ay, y0 = PH - 1 - ax, dx = by - ay, dy = ax - bx; // turned a quarter
  float half = width * zoom / 2, reach = half + 11, length2 = dx * dx + dy * dy, length = sqrtf(length2);
  int top = fmaxf(0, floorf(fminf(y0, y0 + dy) - reach)), bottom = fminf(PH - 1, ceilf(fmaxf(y0, y0 + dy) + reach));
  float left = fminf(x0, x0 + dx) - reach, right = fmaxf(x0, x0 + dx) + reach;
  float slope = fabsf(dy) > 1e-3f ? dx / dy : 0, wide = fabsf(dy) > 1e-3f ? reach * length / fabsf(dy) : 1e9f;
  for (int y = top; y <= bottom; y++) {
    if (!MINE(y)) { y |= 15; continue; }
    float middle = x0 + (y - y0) * slope;
    int from = fmaxf(0, fmaxf(left, middle - wide)), to = fminf(PW - 1, fminf(right, middle + wide) + 1);
    for (int x = from; x <= to; x++) {
      float px = x - x0, py = y - y0, along = length2 > 0 ? clamp((px * dx + py * dy) / length2) : 0;
      px -= along * dx, py -= along * dy;
      float away2 = px * px + py * py;
      if (away2 >= reach * reach) continue;
      float away = sqrtf(away2), glow = 1 - away / reach, v = fmaxf(clamp(half + .5f - away), .3f * glow * glow);
      int level = v * light * 255;
      if (level > grey[y][x]) grey[y][x] = level > 255 ? 255 : level;
    }
  }
}

static void bar(float x, float y, float w, float h, float light) {
  if (w >= 1) for (float i = 1.5f; i < h; i += 3) line(x + 1, y + i, x + w - 1, y + i, 3.4f, light);
}

static void arc(float r, float from, float to, float width, float light) {
  int n = ceilf(fabsf(to - from) / (2 * PI) * 72);
  for (int i = 0; i < n; i++) {
    float a = from + (to - from) * i / n, b = from + (to - from) * (i + 1) / n;
    line(CX + r * cosf(a), CY + r * sinf(a), CX + r * cosf(b), CY + r * sinf(b), width, light);
  }
}

// letters as strokes on a grid of 4 by 6: pairs of digits are points, a space lifts the pen
static const char *const LETTERS[26] = {
  "060110304146 0343", "00063645443342413000 0333", "4130100105163645", "00063645413000", "40000646 0333", "400006 0333",
  "41301001051636454323", "0006 4046 0343", "2026", "404536160504", "0006 400346", "000646", "0600234046", "06004640",
  "103041453616050110", "060030414233 3303", "103041453616050110 2446", "060030414233 3303 2346",
  "413010010213334445361605", "0040 2026", "000516364540", "002640", "0016233640", "0046 4006", "0023 4023 2326", "00400646"};

static void letter(char c, float x, float y, float size, float width, float light) {
  if (c < 'A' || c > 'Z') return;
  float u = size / 6, px = -1, py = 0;
  for (const char *p = LETTERS[c - 'A']; *p; p += 2) {
    if (*p == ' ') { px = -1; p--; continue; }
    float nx = x + (p[0] - '0') * u, ny = y + (p[1] - '0') * u;
    if (px >= 0) line(px, py, nx, ny, width, light);
    px = nx, py = ny;
  }
}

// text that settles from random letters, from left to right, while `done` goes from 0 to 1
static void text(const char *s, float x, float y, float size, float gap, float done, float t, float light) {
  int n = strlen(s);
  for (int i = 0; i < n; i++, x += size * 4 / 6 + gap) {
    float mine = done * (n + 7) - i;
    if (mine <= 0 || s[i] == ' ') continue;
    letter(mine >= 7 ? s[i] : 'A' + (int)(noise(i * 77 + (int)(t * 22)) * 25.9f), x, y, size, size / 13, light * (mine >= 7 ? 1 : .55f));
  }
}
static float text_width(const char *s, float size, float gap) { return strlen(s) * (size * 4 / 6 + gap) - gap; }

// ---- the pictures

// A cube of lines. Seen from its corner it is a hexagon, which is where it comes to rest.
static void cube(float r, float turn, float drawn, float light) {
  static const uint8_t edge[12][2] = {{0,1},{1,3},{3,2},{2,0},{0,4},{1,5},{3,7},{2,6},{4,5},{5,7},{7,6},{6,4}};
  float x[8], y[8], z[8], tilt = .6154797f + sinf(turn) * .5f, a = PI / 4 + turn * 2;
  for (int i = 0; i < 8; i++) {
    float px = i & 1 ? 1 : -1, py = i & 2 ? 1 : -1, pz = i & 4 ? 1 : -1;
    float qx = px * cosf(a) + pz * sinf(a), qz = pz * cosf(a) - px * sinf(a);
    float qy = py * cosf(tilt) - qz * sinf(tilt);
    qz = py * sinf(tilt) + qz * cosf(tilt);
    x[i] = CX + qx * r * .6124f, y[i] = CY + qy * r * .6124f, z[i] = qz;
  }
  for (int i = 0; i < 12; i++) {
    float grow = smooth(clamp(drawn * 6 - i * 5 / 12.f));
    int p = edge[i][0], q = edge[i][1];
    if (grow > 0) line(x[p], y[p], x[p] + (x[q] - x[p]) * grow, y[p] + (y[q] - y[p]) * grow, 3, light * (.78f + .13f * (z[p] + z[q]) / 2));
  }
  for (int i = 0; i < 8; i++) line(x[i], y[i], x[i], y[i], 8, light * clamp(drawn * 6 - i * .6f));
}

// a ring of 72 marks
static void marks(float r, float turn, float shown, float light) {
  for (int i = 0; i < 72 * shown; i++) {
    float a = turn + i * PI / 36, l = i % 6 ? 6 : 15;
    line(CX + r * cosf(a), CY + r * sinf(a), CX + (r + l) * cosf(a), CY + (r + l) * sinf(a), 2, light * (i % 6 ? .4f : .8f));
  }
}

enum { NODES = 54 };
static float node_x[NODES], node_y[NODES], node_far[NODES];
static int friend[NODES][2];
static int over_words(float x, float y) { return x > 370 && x < 970 && y > 625; }
static void city(void) { // points all over the screen, each joined to its two nearest
  for (int i = 0, seed = 1; i < NODES; seed++) {
    float x = 40 + noise(seed * 2) * 1260, y = 40 + noise(seed * 2 + 1) * 720, far = hypotf(x - CX, y - CY);
    int ok = far > 265 && !over_words(x, y);
    for (int k = 0; k < i; k++) ok &= hypotf(x - node_x[k], y - node_y[k]) > 82 || seed > 4000;
    if (ok) node_x[i] = x, node_y[i] = y, node_far[i++] = far;
  }
  for (int i = 0; i < NODES; i++)
    for (int f = 0; f < 2; f++) {
      float best = 1e9f;
      for (int k = 0; k < NODES; k++) {
        float d = hypotf(node_x[i] - node_x[k], node_y[i] - node_y[k]);
        for (int s = 1; s < 20; s++) if (over_words(node_x[i] + (node_x[k] - node_x[i]) * s / 20, node_y[i] + (node_y[k] - node_y[i]) * s / 20)) d = 1e9f;
        if (k != i && !(f && k == friend[i][0]) && d < best) best = d, friend[i][f] = k;
      }
    }
}
static void network(float t, float light, float pull) { // t: since the shock wave set off; pull 1: all sucked into the middle
  for (int i = 0; i < NODES; i++) {
    float on = part(t, (node_far[i] - 170) / 900, (node_far[i] - 170) / 900 + .25f), k = 1 - pull;
    if (!on) continue;
    float x = CX + (node_x[i] - CX) * k, y = CY + (node_y[i] - CY) * k, flash = 1 + 1.6f * (1 - part(t, node_far[i] / 900, node_far[i] / 900 + .7f));
    float s = i % 4 ? 3 : 9;
    if (i % 4) line(x, y, x, y, 6, light * .6f * on * flash);
    else line(x - s, y - s, x + s, y - s, 2, light * .6f * flash), line(x + s, y - s, x + s, y + s, 2, light * .6f * flash),
         line(x + s, y + s, x - s, y + s, 2, light * .6f * flash), line(x - s, y + s, x - s, y - s, 2, light * .6f * flash);
    for (int f = 0; f < 2; f++) {
      int n = friend[i][f];
      float grow = smooth(part(t, node_far[i] / 900 + .15f, node_far[i] / 900 + .6f));
      float bx = CX + (node_x[n] - CX) * k, by = CY + (node_y[n] - CY) * k;
      line(x, y, x + (bx - x) * grow, y + (by - y) * grow, 1.6f, light * .3f);
      float run = fmodf(t * .55f + noise(i * 9 + f), 1.6f); // a message on its way
      if (grow == 1 && run < 1) line(x + (bx - x) * run, y + (by - y) * run, x + (bx - x) * clamp(run + .06f), y + (by - y) * clamp(run + .06f), 3.4f, light * .95f);
    }
  }
}

static void dots(float x, float y, float gap, float size, float t, float light) {
  for (int i = 0; i < 3; i++) {
    float wave = .5f + .5f * sinf(t * 2 * PI / 1.4f - i * .9f);
    line(x + i * gap, y - 5 * wave, x + i * gap, y - 5 * wave, size, light * (.25f + .75f * wave));
  }
}

// These times are also in scripts/make-boot-sound.sh. Change both.
#define SHOCK 3.2f
#define GLITCH 7.0f
#define LAND 7.9f
static __thread int torn; // how far apart the strips of the picture are
static void boot(float t) {
  float hit = t > LAND ? t - LAND : t - SHOCK, kick = hit >= 0 ? expf(-hit * 6) : 0;
  float pull = t < LAND ? powf(part(t, GLITCH + .25f, LAND), 3) : 0;
  zoom = 1 + .1f * kick + .03f * smooth(part(t, 2.2f, SHOCK)) * (t < SHOCK);
  shake_x = kick * 9 * sinf(t * 71), shake_y = kick * 9 * sinf(t * 53);
  torn = (t > GLITCH && t < GLITCH + .2f) || (t > GLITCH + .3f && t < GLITCH + .42f) || (t > SHOCK && t < SHOCK + .1f);

  if (t < LAND) {
    float k = 1 - pull;
    // a point opens into a line, and closes into the ring
    float open = out(part(t, .1f, .5f)) * (1 - smooth(part(t, .55f, .95f)));
    line(CX - 420 * open, CY, CX + 420 * open, CY, 3, 1 - part(t, .8f, .95f));
    arc(190 * k, -PI / 2, -PI / 2 + 2 * PI * smooth(part(t, .6f, 1.5f)), 3, .95f);
    marks(210 * k, t * .25f, smooth(part(t, 1, 1.9f)), .9f * k);
    float spin = smooth(part(t, 1.7f, SHOCK)) * PI / 2 + (t > SHOCK ? (t - SHOCK) * .55f : 0);
    cube(150 * k, spin, part(t, .9f, 1.9f), 1);
    if (t > SHOCK) {
      float r = 190 + 1000 * out(part(t, SHOCK, SHOCK + 1.1f));
      arc(r, 0, 2 * PI, 3, 1 - part(t, SHOCK, SHOCK + .9f));
      network(t - SHOCK, 1 - pull * .5f, pull);
    }
    // the loading words, below the ring
    static const char words[] = "SYSTEM LOADING";
    float w = text_width(words, 30, 11), x = CX - w / 2, on = 1 - part(t, GLITCH + .2f, GLITCH + .5f);
    text(words, x, 664, 30, 11, part(t, 4, 5.1f), t, on);
    for (int i = 0; i < 3; i++) {
      float fill = smooth(part(t, 5.2f + i * .25f, 6.4f + i * .25f));
      bar(x, 716 + i * 13, w * fill * (1 - .22f * i), 7, on * (.95f - i * .25f));
    }
  } else {
    float s = t - LAND, breath = .5f + .5f * sinf(s * 2 * PI / 3.2f - PI / 2);
    float r = 120 + 900 * out(part(s, 0, 1));
    arc(r, 0, 2 * PI, 4, 1 - part(s, 0, .8f));
    network(s + .9f, .42f * part(s, 0, .5f), 0);
    float size = .55f + .45f * out(part(s, 0, .45f));
    arc(190 * size, 0, 2 * PI, 3 + breath, .8f + .2f * breath);
    marks(210 * size, s * .25f, 1, .9f);
    cube(150 * size, PI + s * .45f, 1, 1);
    static const char words[] = "WELCOME";
    text(words, CX - text_width(words, 38, 18) / 2, 664, 38, 18, part(s, .15f, .9f), t, 1);
    dots(CX - 26, 744, 26, 8, s, part(s, 1.6f, 2.2f));
  }
}

static void off(float t) {
  static const char words[] = "SHUTTING DOWN";
  float w = text_width(words, 40, 15), in = smooth(part(t, 0, .35f)), x = CX - (w + 90) / 2;
  text(words, x, CY - 20, 40, 15, 1, t, in);
  dots(x + w + 34, CY + 18, 24, 8, t, in);
}

static void picture(int shutting, float t) {
  for (int y = core * 16; y < PH; y += CORES * 16) memset(grey[y], 0, (PH - y < 16 ? PH - y : 16) * PW);
  zoom = 1, shake_x = shake_y = torn = 0;
  shutting ? off(t) : boot(t);
}

// grey to screen colours; while torn, strips of the picture slip sideways and red and blue come apart
static void paint(uint8_t *to, int pitch, float t, float light) {
  int slip[PW] = {0};
  if (torn)
    for (int x = 0, n = t * 24, i = 0; x < PW; i++) {
      int wide = 14 + noise(n * 31 + i) * 90, by = noise(n * 57 + i * 3) < .45f ? (noise(n * 91 + i) - .5f) * 150 : 0;
      for (; wide-- && x < PW; x++) slip[x] = by;
    }
  uint32_t map[256];
  for (int i = 0; i < 256; i++) map[i] = colour[(int)(i * light)];
  for (int y = 0; y < PH; y++) {
    if (!MINE(y)) { y |= 15; continue; }
    uint32_t *row = (uint32_t *)(to + y * pitch);
    if (!torn) { for (int x = 0; x < PW; x++) row[x] = map[grey[y][x]]; continue; }
    for (int x = 0; x < PW; x++) {
      int r = y + slip[x] + 7, b = y + slip[x] - 7;
      r = r < 0 ? 0 : r >= PH ? PH - 1 : r, b = b < 0 ? 0 : b >= PH ? PH - 1 : b;
      row[x] = (map[grey[r][x]] & 0xff0000) | (map[grey[b][x]] & 0x00ffff);
    }
  }
}

static struct { int shutting, pitch; float t, light; uint8_t *to; } job;
static pthread_barrier_t gate;
static void share(void) {
  picture(job.shutting, job.t);
  pthread_barrier_wait(&gate); // torn strips are copied from all over the picture
  paint(job.to, job.pitch, job.t, job.light);
  pthread_barrier_wait(&gate);
}
static void *helper(void *number) {
  for (core = (intptr_t)number;;) pthread_barrier_wait(&gate), share();
  return NULL;
}
static void helpers(void) {
  pthread_t id;
  pthread_barrier_init(&gate, 0, CORES);
  for (intptr_t i = 1; i < CORES; i++) if (pthread_create(&id, 0, helper, (void *)i)) exit(1);
}
static void draw(int shutting, float t, uint8_t *to, int pitch, float light) {
  job.shutting = shutting, job.t = t, job.to = to, job.pitch = pitch, job.light = light;
  pthread_barrier_wait(&gate), share();
}

// ---- sound: straight to the driver, 48000 Hz, one channel sent to both speakers

static const _Alignas(int16_t) unsigned char sound_file[] = {
#embed "splash.raw"
};
static double began;

static void control(int fd, const char *name, long value, int is_choice) {
  struct snd_ctl_elem_value v = {.id.iface = SNDRV_CTL_ELEM_IFACE_MIXER};
  strncpy((char *)v.id.name, name, sizeof v.id.name - 1);
  if (is_choice) v.value.enumerated.item[0] = value; else v.value.integer.value[0] = value;
  if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_WRITE, &v) < 0) perror(name);
}

static void range(struct snd_pcm_hw_params *p, int what, unsigned value) {
  p->intervals[what - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL] = (struct snd_interval){.min = value, .max = value, .integer = 1};
}
static void only(struct snd_pcm_hw_params *p, int what, unsigned value) {
  struct snd_mask *m = &p->masks[what - SNDRV_PCM_HW_PARAM_FIRST_MASK];
  memset(m, 0, sizeof *m), m->bits[value >> 5] = 1u << (value & 31);
}

static void *play(void *unused) {
  enum { CHUNK = 2048, CHUNKS = 4 };
  int ctl = open("/dev/snd/controlC0", O_RDWR | O_CLOEXEC), pcm = -1;
  for (int i = 0; i < 100 && ctl < 0 && !leaving; i++) usleep(50000), ctl = open("/dev/snd/controlC0", O_RDWR | O_CLOEXEC);
  if (ctl < 0) return perror("sound"), NULL;
  // the same as gta7lite-sound does
  static const char *const gain[] = {"Headset_PGAL_GAIN", "Headset_PGAR_GAIN"}, *const amp[] = {"Audio_Amp_R_Switch", "Audio_Amp_L_Switch", "Ext_Speaker_Amp_Switch"};
  for (int i = 0; i < 2; i++) control(ctl, gain[i], 8, 1);
  for (int i = 0; i < 3; i++) control(ctl, amp[i], 1, 1);
  close(ctl);
  pcm = open("/dev/snd/pcmC0D0p", O_RDWR | O_CLOEXEC);
  if (pcm < 0) return perror("sound"), NULL;
  struct snd_pcm_hw_params p = {.rmask = ~0u, .info = ~0u};
  memset(p.masks, 0xff, sizeof p.masks);
  for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_INTERVAL - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL; i++) p.intervals[i].max = ~0u;
  only(&p, SNDRV_PCM_HW_PARAM_ACCESS, SNDRV_PCM_ACCESS_RW_INTERLEAVED);
  only(&p, SNDRV_PCM_HW_PARAM_FORMAT, SNDRV_PCM_FORMAT_S16_LE);
  only(&p, SNDRV_PCM_HW_PARAM_SUBFORMAT, SNDRV_PCM_SUBFORMAT_STD);
  range(&p, SNDRV_PCM_HW_PARAM_CHANNELS, 2), range(&p, SNDRV_PCM_HW_PARAM_RATE, 48000);
  range(&p, SNDRV_PCM_HW_PARAM_PERIOD_SIZE, CHUNK), range(&p, SNDRV_PCM_HW_PARAM_PERIODS, CHUNKS);
  if (ioctl(pcm, SNDRV_PCM_IOCTL_HW_PARAMS, &p) < 0) return perror("sound settings"), close(pcm), NULL;
  struct snd_pcm_sw_params s = {.period_step = 1, .avail_min = CHUNK, .start_threshold = CHUNK, .stop_threshold = CHUNK * CHUNKS, .boundary = CHUNK * CHUNKS};
  while (s.boundary * 2 <= 0x7fffffffUL - CHUNK * CHUNKS) s.boundary *= 2;
  if (ioctl(pcm, SNDRV_PCM_IOCTL_SW_PARAMS, &s) < 0 || ioctl(pcm, SNDRV_PCM_IOCTL_PREPARE) < 0) return perror("sound start"), close(pcm), NULL;

  static int16_t both[CHUNK][2];
  const int16_t *sound = (const int16_t *)sound_file;
  double left = 0; // when the fade-out began
  while (!began) usleep(1000);
  for (long at = (now() - began) * 48000, total = sizeof sound_file / 2; at < total; at += CHUNK) {
    if (leaving && !left) left = now();
    float volume = left ? 1 - part(now() - left, 0, .35f) : 1;
    if (volume == 0) break;
    for (int i = 0; i < CHUNK; i++) both[i][0] = both[i][1] = at + i < total ? sound[at + i] * volume : 0;
    struct snd_xferi x = {.buf = both, .frames = CHUNK};
    if (ioctl(pcm, SNDRV_PCM_IOCTL_WRITEI_FRAMES, &x) < 0) { // ran dry: skip what was missed
      perror("sound write");
      if (ioctl(pcm, SNDRV_PCM_IOCTL_PREPARE) < 0) { perror("sound restart"); break; }
      at = (now() - began) * 48000 - CHUNK;
    }
  }
  if (!left) ioctl(pcm, SNDRV_PCM_IOCTL_DRAIN);
  fprintf(stderr, "sound until %.1f s\n", now() - began);
  close(pcm);
  return NULL;
}

// ---- the screen

static struct { uint32_t id; uint8_t *mem; int pitch; } page[3]; // one on screen, one waiting for the screen, one being drawn
static void *u(void *p) { return p; }
#define PTR(p) ((uint64_t)(uintptr_t)u(p))

static int screen(uint32_t *crtc) {
  // card0 is the screen. Never open card1: it is the graphics chip, and waits a minute for a file that is not there.
  int fd = -1;
  for (int i = 0; i < 100 && fd < 0; i++) if ((fd = open("/dev/dri/card0", O_RDWR | O_CLOEXEC)) < 0) usleep(100000);
  if (fd < 0) return perror("screen"), -1;
  for (int i = 0; ioctl(fd, DRM_IOCTL_SET_MASTER, 0) < 0; i++) { // the desktop may still have it
    if (i == 200) return perror("screen is taken"), -1;
    usleep(50000);
  }
  uint32_t crtcs[4], connectors[4];
  struct drm_mode_card_res res = {.crtc_id_ptr = PTR(crtcs), .connector_id_ptr = PTR(connectors), .count_crtcs = 4, .count_connectors = 4};
  if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0 || !res.count_crtcs || !res.count_connectors) return perror("screen"), -1;
  struct drm_mode_modeinfo modes[8];
  struct drm_mode_get_connector c = {.connector_id = connectors[0]};
  if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c) < 0) return perror("screen"), -1; // this finds the modes
  c = (struct drm_mode_get_connector){.connector_id = connectors[0], .modes_ptr = PTR(modes), .count_modes = 8};
  if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c) < 0 || !c.count_modes) return perror("screen"), -1;
  for (int i = 0; i < 3; i++) {
    struct drm_mode_create_dumb d = {.width = PW, .height = PH, .bpp = 32};
    if (ioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &d) < 0) return perror("picture"), -1;
    struct drm_mode_fb_cmd2 f = {.width = PW, .height = PH, .pixel_format = 0x34325258 /* XR24 */, .handles = {d.handle}, .pitches = {d.pitch}};
    struct drm_mode_map_dumb m = {.handle = d.handle};
    if (ioctl(fd, DRM_IOCTL_MODE_ADDFB2, &f) < 0 || ioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &m) < 0) return perror("picture"), -1;
    page[i].id = f.fb_id, page[i].pitch = d.pitch;
    page[i].mem = mmap(0, d.size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, m.offset);
    if (page[i].mem == MAP_FAILED) return perror("picture"), -1;
    memset(page[i].mem, 0, d.size);
  }
  struct drm_mode_crtc set = {.crtc_id = *crtc = crtcs[0], .fb_id = page[0].id, .set_connectors_ptr = PTR(connectors), .count_connectors = 1, .mode_valid = 1, .mode = modes[0]};
  if (ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &set) < 0) return perror("screen mode"), -1;
  return fd;
}

static void leave(int s) { leaving = 1; }

int main(int argc, char **argv) {
  const char *what = argc > 1 ? argv[1] : "";
  int shutting = !strcmp(what, "off") || (argc > 2 && !strcmp(argv[2], "off"));
  for (int i = 0; i < 256; i++) { // dark blue glow, white lines
    float v = i / 255.f;
    colour[i] = (int)(255 * powf(v, 1.5f)) << 16 | (int)(255 * powf(v, 1.08f)) << 8 | (int)(255 * powf(v, .9f));
  }
  city();
  setpriority(PRIO_PROCESS, 0, -10);
  helpers();
  if (!strcmp(what, "render") && argc > 4) {
    static uint8_t shown[PH][PW][4];
    for (int f = atof(argv[3]) * 60; f < atof(argv[4]) * 60; f++) {
      draw(shutting, f / 60.f, shown[0][0], PW * 4, 1);
      if (!fwrite(shown, sizeof shown, 1, stdout)) return 1;
    }
    return 0;
  }
  if (!strcmp(what, "bench")) {
    static uint8_t shown[PH][PW][4];
    double worst = 0, start = now();
    for (int f = 0; f < 200; f++) {
      double t = now();
      draw(0, f * .06f, shown[0][0], PW * 4, 1);
      if (now() - t > worst) worst = now() - t;
    }
    return printf("%.1f ms a picture, the slowest %.1f\n", (now() - start) * 5, worst * 1000), 0;
  }
  if (!strcmp(what, "sound")) return began = now(), play(0), 0;
  if (strcmp(what, "boot") && !shutting) return fprintf(stderr, "usage: %s boot|off\n", argv[0]), 2;

  signal(SIGTERM, shutting ? SIG_IGN : leave);
  signal(SIGHUP, SIG_IGN);
  if (!shutting) freopen("/dev/gta7lite-splash.log", "w", stderr), setlinebuf(stderr); // of all folders, only /dev outlives the initramfs
  // The driver waits for the screen twice for every picture, which halves the smoothness of everything. Once is enough.
  FILE *twice = fopen("/sys/module/t220_simpledrm/parameters/vsync", "w");
  if (twice) fputs("N", twice), fclose(twice);
  uint32_t crtc;
  int fd = screen(&crtc), frames = 0;
  if (fd < 0) return 1;
  pthread_t player;
  int playing = !shutting && argc < 3 && !pthread_create(&player, 0, play, 0);
  double left = 0, start = now();
  began = start;
  char event[64];
  for (int back = 1, waiting = 0;; back = (back + 1) % 3, frames++) {
    double t = now();
    if (leaving && !left) left = t;
    float light = left ? 1 - part(t - left, 0, .4f) : 1;
    draw(shutting, t - start, page[back].mem, page[back].pitch, light);
    if (waiting && read(fd, event, sizeof event) < 0) usleep(16000);
    struct drm_mode_crtc_page_flip flip = {.crtc_id = crtc, .fb_id = page[back].id, .flags = DRM_MODE_PAGE_FLIP_EVENT};
    waiting = ioctl(fd, DRM_IOCTL_MODE_PAGE_FLIP, &flip) == 0;
    if (!waiting) usleep(16000);
    if (light == 0) break;
  }
  if (playing) pthread_join(player, 0);
  fprintf(stderr, "%.1f pictures a second, from %.1f s to %.1f s after the kernel\n", frames / (now() - start), start, now());
  ioctl(fd, DRM_IOCTL_DROP_MASTER, 0); // the desktop can start. Closing now would switch the light off, so wait until it has drawn
  sleep(20);
  return 0;
}
