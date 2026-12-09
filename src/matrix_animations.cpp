#include "matrix_animations.h"
#include <string.h>

namespace MatrixAnim {
namespace {

// ----------------------------------------------------------------------------
// State (all static, ~110 bytes of RAM)
// ----------------------------------------------------------------------------
LedControl* mx = nullptr;
uint8_t frameBuf[8];
uint8_t shownBuf[8];
uint8_t baseIntensity = 6;   // user brightness
uint8_t curIntensity = 6;    // what the chip currently has
uint8_t wantIntensity = 6;   // chosen by the active animation each frame

AnimId current = AnimId::NONE;
AnimId baseAnim = AnimId::SELENA_IDLE;
unsigned long animStart = 0;
unsigned long lastRender = 0;
bool needRender = false;
uint16_t rngState = 0xACE1;

const unsigned long TICK_MS = 20;
const uint8_t NO_LOOP = 0xFF;

inline bool due(unsigned long now, unsigned long t) { return (long)(now - t) >= 0; }

uint16_t rnd16() {                       // xorshift16, period 65535
    rngState ^= rngState << 7;
    rngState ^= rngState >> 9;
    rngState ^= rngState << 8;
    return rngState;
}
unsigned long rndRange(unsigned long lo, unsigned long hi) {
    return lo + (rnd16() % (hi - lo + 1));
}

inline void setPx(uint8_t x, uint8_t y) { frameBuf[y & 7] |= (uint8_t)(0x80 >> (x & 7)); }

// 3x3 "Z" with its top-left at (x, y); y may be negative (clipped at the top).
void drawZ(int8_t x, int8_t y) {
    static const uint8_t Z[3] = { 0b111, 0b010, 0b111 };
    for (int8_t r = 0; r < 3; r++) {
        int8_t yy = y + r;
        if (yy < 0 || yy > 7) continue;
        frameBuf[yy] |= (uint8_t)(Z[r] << (5 - x));
    }
}

// Perimeter pixel i of a square ring (side x side, top-left at off,off),
// clockwise from the top-left corner. i in [0, 4*(side-1)).
void sqRingPos(uint8_t side, uint8_t off, uint8_t i, uint8_t& x, uint8_t& y) {
    uint8_t seg = side - 1;
    if (i < seg)             { x = off + i;                 y = off; }
    else if (i < 2 * seg)    { x = off + seg;               y = off + (i - seg); }
    else if (i < 3 * seg)    { x = off + seg - (i - 2*seg); y = off + seg; }
    else                     { x = off;                     y = off + seg - (i - 3*seg); }
}

// Bresenham line; with dither only every other pixel is drawn (dim trail look).
void drawLine(int8_t x0, int8_t y0, int8_t x1, int8_t y1, bool dither) {
    int8_t dx = x1 > x0 ? x1 - x0 : x0 - x1;
    int8_t dy = y1 > y0 ? y0 - y1 : y1 - y0;          // negative
    int8_t sx = x0 < x1 ? 1 : -1;
    int8_t sy = y0 < y1 ? 1 : -1;
    int8_t err = dx + dy;
    for (;;) {
        if (!dither || (((x0 + y0) & 1) == 0)) setPx((uint8_t)x0, (uint8_t)y0);
        if (x0 == x1 && y0 == y1) break;
        int8_t e2 = 2 * err;
        if (e2 >= dy) { err += dy; x0 += sx; }
        if (e2 <= dx) { err += dx; y0 += sy; }
    }
}

// ----------------------------------------------------------------------------
// Frame data. Rows 0..7 top to bottom, bit 7 = leftmost column.
// Face layout: eyes rows 1-3, gap row 4, mouth rows 5-7.
// All const -> stored in flash on the RA4M1 (no RAM cost).
// ----------------------------------------------------------------------------

// ---- IDLE poses -------------------------------------------------------------
enum { POSE_NEUTRAL = 0, POSE_LOOK_L, POSE_LOOK_R, POSE_SMILE, POSE_HAPPY };
const uint8_t IDLE_FRAMES[5][8] = {
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0, 0b00111100, 0 },          // neutral
    { 0, 0b11001100, 0b11001100, 0b11001100, 0, 0, 0b00111100, 0 },          // look left
    { 0, 0b00110011, 0b00110011, 0b00110011, 0, 0, 0b00111100, 0 },          // look right
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0, 0b01000010, 0b00111100 }, // smile
    { 0, 0, 0b01100110, 0b10011001, 0, 0, 0b01000010, 0b00111100 },          // happy ^ ^
};

// ---- SPEAKING mouth shapes (neutral eyes) -----------------------------------
const uint8_t SPEAK_FRAMES[4][8] = {
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0,          0b00111100, 0          }, // closed
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0,          0b00111100, 0b00111100 }, // slightly open
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0b00011000, 0b00100100, 0b00011000 }, // "o"
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0b00111100, 0b01000010, 0b00111100 }, // wide "O"
};

// ---- SLEEPING base frames (breathing) ---------------------------------------
const uint8_t SLEEP_FRAMES[2][8] = {
    { 0, 0, 0, 0b01100110, 0, 0, 0b00011000, 0          }, // exhale
    { 0, 0, 0, 0b01100110, 0, 0, 0b00011000, 0b00011000 }, // inhale
};

// ---- Frame sequences (bitmap animations) ------------------------------------
struct FrameSeq {
    const uint8_t (*frames)[8];
    const uint16_t* durMs;
    uint8_t count;
    uint8_t loopStart;     // first frame of the loop, or NO_LOOP for play-once
    const int8_t* intOffset;  // optional per-frame brightness offset (nullptr = none)
};

// LISTENING: widen (intro) then pulse loop between round and compact eyes.
const uint8_t LISTEN_FRAMES[][8] = {
    { 0, 0b01100110, 0b01100110, 0b01100110, 0,          0, 0b00011000, 0          }, // 0 neutral
    { 0, 0b01100110, 0b01100110, 0b01100110, 0b01100110, 0, 0b00011000, 0          }, // 1 taller
    { 0, 0b01100110, 0b11100111, 0b11100111, 0b01100110, 0, 0b00011000, 0          }, // 2 wide round
    { 0, 0b01100110, 0b11100111, 0b01100110, 0,          0, 0b00011000, 0          }, // 3 compact
    { 0, 0b01100110, 0b11100111, 0b11100111, 0b01100110, 0, 0b00011000, 0b00011000 }, // 4 round + mouth
    { 0, 0b01100110, 0b11100111, 0b01100110, 0,          0, 0b00011000, 0          }, // 5 compact
};
const uint16_t LISTEN_DUR[] = { 90, 90, 380, 200, 380, 200 };
const FrameSeq LISTEN_SEQ = { LISTEN_FRAMES, LISTEN_DUR,
                              sizeof(LISTEN_DUR) / sizeof(LISTEN_DUR[0]), 2, nullptr };

// THINKING: look up, then eyes drift right/left while "..." builds up.
const uint8_t THINK_FRAMES[][8] = {
    { 0,          0b01100110, 0b01100110, 0b01100110, 0, 0, 0b00111100, 0 }, // 0 neutral
    { 0b01100110, 0b01100110, 0b01100110, 0,          0, 0, 0b00011000, 0 }, // 1 eyes up
    { 0b00110011, 0b00110011, 0b00110011, 0,          0, 0, 0b00000000, 0 }, // 2 up-right
    { 0b00110011, 0b00110011, 0b00110011, 0,          0, 0, 0b00100000, 0 }, // 3 .
    { 0b00110011, 0b00110011, 0b00110011, 0,          0, 0, 0b00101000, 0 }, // 4 ..
    { 0b00110011, 0b00110011, 0b00110011, 0,          0, 0, 0b00101010, 0 }, // 5 ...
    { 0b11001100, 0b11001100, 0b11001100, 0,          0, 0, 0b00000000, 0 }, // 6 up-left
    { 0b11001100, 0b11001100, 0b11001100, 0,          0, 0, 0b00100000, 0 }, // 7 .
    { 0b11001100, 0b11001100, 0b11001100, 0,          0, 0, 0b00101000, 0 }, // 8 ..
    { 0b11001100, 0b11001100, 0b11001100, 0,          0, 0, 0b00101010, 0 }, // 9 ...
};
const uint16_t THINK_DUR[] = { 90, 90, 260, 260, 260, 420, 260, 260, 260, 420 };
const FrameSeq THINK_SEQ = { THINK_FRAMES, THINK_DUR,
                             sizeof(THINK_DUR) / sizeof(THINK_DUR[0]), 2, nullptr };

// ---- Squid Game-inspired 8x8 sequences ------------------------------------
const uint8_t RED_LIGHT_FRAMES[][8] = {
    { 0x18, 0x18, 0x3C, 0x5A, 0x18, 0x18, 0x24, 0x66 }
};
const uint16_t STATIC_DUR[] = { 1000 };
const FrameSeq RED_LIGHT_SEQ = { RED_LIGHT_FRAMES, STATIC_DUR, 1, 0, nullptr };

const uint8_t GREEN_LIGHT_FRAMES[][8] = {
    { 0x18, 0x1A, 0x3E, 0x58, 0x18, 0x38, 0x24, 0x06 },
    { 0x18, 0x18, 0x3C, 0x18, 0x5A, 0x18, 0x24, 0x66 },
    { 0x18, 0x58, 0x7C, 0x1A, 0x18, 0x1C, 0x24, 0x60 },
    { 0x18, 0x18, 0x3C, 0x18, 0x5A, 0x18, 0x24, 0x66 }
};
const uint16_t GREEN_LIGHT_DUR[] = { 150, 150, 150, 150 };
const FrameSeq GREEN_LIGHT_SEQ = { GREEN_LIGHT_FRAMES, GREEN_LIGHT_DUR, 4, 0, nullptr };

const uint8_t DOLL_STARE_FRAMES[][8] = {
    { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },
    { 0x00, 0x00, 0x00, 0x00, 0xE7, 0x00, 0x00, 0x00 },
    { 0x00, 0x00, 0x00, 0xE7, 0xE7, 0xE7, 0x00, 0x00 },
    { 0x00, 0x00, 0x81, 0xE7, 0xA5, 0xE7, 0x00, 0x00 },
    { 0x00, 0x00, 0x81, 0xE7, 0x63, 0xE7, 0x00, 0x00 },
    { 0x00, 0x00, 0x81, 0xE7, 0x63, 0xE7, 0x00, 0x00 },
    { 0x00, 0x00, 0x81, 0xE7, 0xA5, 0xE7, 0x00, 0x00 },
    { 0x00, 0x00, 0x81, 0xE7, 0xC6, 0xE7, 0x00, 0x00 },
    { 0x00, 0x00, 0x81, 0xE7, 0xC6, 0xE7, 0x00, 0x00 },
    { 0x00, 0x00, 0x81, 0xE7, 0xA5, 0xE7, 0x00, 0x00 },
    { 0x00, 0x00, 0x00, 0x00, 0xE7, 0x00, 0x00, 0x00 }
};
const uint16_t DOLL_STARE_DUR[] = {
    180, 180, 180, 180, 180, 180, 180, 180, 180, 180, 180
};
const FrameSeq DOLL_STARE_SEQ = { DOLL_STARE_FRAMES, DOLL_STARE_DUR, 11, 0, nullptr };

const uint8_t DOLL_TURN_FRAMES[][8] = {
    { 0x3C, 0x7E, 0xF7, 0xF7, 0xFF, 0xFF, 0x7E, 0x3C },
    { 0x3C, 0x7E, 0xF7, 0xF7, 0xFF, 0xFF, 0x7E, 0x3C },
    { 0x3C, 0x7E, 0xFF, 0xFD, 0xFD, 0xFD, 0x7E, 0x3C },
    { 0x3C, 0x7E, 0xFC, 0xF4, 0xF1, 0xF2, 0x7C, 0x38 },
    { 0x3C, 0x7E, 0xF3, 0xEB, 0xE1, 0xED, 0x62, 0x3C },
    { 0x3C, 0x7E, 0xE7, 0xA5, 0x81, 0x99, 0x42, 0x3C }
};
const uint16_t DOLL_TURN_DUR[] = { 220, 220, 220, 220, 220, 220 };
const FrameSeq DOLL_TURN_SEQ = {
    DOLL_TURN_FRAMES, DOLL_TURN_DUR, 6, NO_LOOP, nullptr
};

const uint8_t CIRCLE_SYMBOL_FRAMES[][8] = {
    { 0x3C, 0x42, 0x81, 0x81, 0x81, 0x81, 0x42, 0x3C }
};
const uint8_t TRIANGLE_SYMBOL_FRAMES[][8] = {
    { 0x18, 0x24, 0x24, 0x42, 0x42, 0x81, 0x81, 0xFF }
};
const uint8_t SQUARE_SYMBOL_FRAMES[][8] = {
    { 0xFF, 0x81, 0x81, 0x81, 0x81, 0x81, 0x81, 0xFF }
};
const FrameSeq CIRCLE_SYMBOL_SEQ = { CIRCLE_SYMBOL_FRAMES, STATIC_DUR, 1, 0, nullptr };
const FrameSeq TRIANGLE_SYMBOL_SEQ = { TRIANGLE_SYMBOL_FRAMES, STATIC_DUR, 1, 0, nullptr };
const FrameSeq SQUARE_SYMBOL_SEQ = { SQUARE_SYMBOL_FRAMES, STATIC_DUR, 1, 0, nullptr };

const uint8_t COUNTDOWN_FRAMES[][8] = {
    { 0x7E, 0x40, 0x40, 0x7C, 0x02, 0x02, 0x42, 0x3C },
    { 0x04, 0x0C, 0x14, 0x24, 0x7E, 0x04, 0x04, 0x04 },
    { 0x3C, 0x42, 0x02, 0x1C, 0x02, 0x02, 0x42, 0x3C },
    { 0x3C, 0x42, 0x02, 0x04, 0x08, 0x10, 0x20, 0x7E },
    { 0x08, 0x18, 0x08, 0x08, 0x08, 0x08, 0x08, 0x3C }
};
const uint16_t COUNTDOWN_DUR[] = { 1000, 1000, 1000, 1000, 1000 };
const FrameSeq COUNTDOWN_SEQ = {
    COUNTDOWN_FRAMES, COUNTDOWN_DUR, 5, NO_LOOP, nullptr
};

const uint8_t ELIMINATED_FRAMES[][8] = {
    { 0x3C, 0x7E, 0x99, 0x99, 0x66, 0x3C, 0x24, 0x00 },
    { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },
    { 0x3C, 0x7E, 0x99, 0x99, 0x66, 0x3C, 0x24, 0x00 },
    { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },
    { 0x3C, 0x7E, 0x99, 0x99, 0x66, 0x3C, 0x24, 0x00 },
    { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },
    { 0x3C, 0x7E, 0x99, 0x99, 0x66, 0x3C, 0x24, 0x00 }
};
const uint16_t ELIMINATED_DUR[] = { 150, 150, 150, 150, 150, 150, 150 };
const FrameSeq ELIMINATED_SEQ = {
    ELIMINATED_FRAMES, ELIMINATED_DUR, 7, NO_LOOP, nullptr
};

const uint8_t SURVIVAL_FRAMES[][8] = {
    { 0x18, 0x18, 0x3C, 0x5A, 0x18, 0x18, 0x24, 0x66 },
    { 0x18, 0x18, 0xFF, 0x18, 0x18, 0x18, 0x24, 0x66 },
    { 0x00, 0x99, 0x5A, 0x3C, 0x18, 0x18, 0x24, 0x66 },
    { 0x99, 0x5A, 0x3C, 0x18, 0x18, 0x24, 0x42, 0x00 },
    { 0x00, 0x99, 0x5A, 0x3C, 0x18, 0x18, 0x24, 0x66 },
    { 0x99, 0x5A, 0x3C, 0x18, 0x18, 0x24, 0x42, 0x00 },
    { 0x00, 0x99, 0x5A, 0x3C, 0x18, 0x18, 0x24, 0x66 }
};
const uint16_t SURVIVAL_DUR[] = { 150, 150, 150, 150, 150, 150, 150 };
const FrameSeq SURVIVAL_SEQ = {
    SURVIVAL_FRAMES, SURVIVAL_DUR, 7, NO_LOOP, nullptr
};

const uint8_t NO_HUG_FRAMES[][8] = {
    { 0x18, 0x3C, 0x66, 0x3C, 0x18, 0x24, 0x42, 0x00 },
    { 0x18, 0x3C, 0x66, 0x3C, 0x5A, 0x24, 0x42, 0x00 },
    { 0x18, 0x3C, 0x66, 0x3C, 0x24, 0x18, 0x24, 0x00 },
    { 0x18, 0x3C, 0x66, 0x3C, 0x24, 0x18, 0x24, 0x00 },
    { 0x18, 0x3C, 0x66, 0x3C, 0x5A, 0x24, 0x42, 0x00 },
};
const uint16_t NO_HUG_DUR[] = { 180, 220, 220, 1180, 200 };
const FrameSeq NO_HUG_SEQ = {
    NO_HUG_FRAMES, NO_HUG_DUR, 5, NO_LOOP, nullptr
};

const uint8_t LOVE_HUG_FRAMES[][8] = {
    { 0x18, 0x3C, 0x66, 0x3C, 0x18, 0x24, 0x42, 0x00 },
    { 0x18, 0x3C, 0x66, 0x3C, 0x66, 0x42, 0x24, 0x00 },
    { 0x24, 0x3C, 0x66, 0x3C, 0x5A, 0x66, 0x42, 0x00 },
    { 0x24, 0x18, 0x3C, 0x66, 0x18, 0x7E, 0x3C, 0x18 },
    { 0x42, 0x18, 0x3C, 0x66, 0x18, 0x7E, 0x3C, 0x18 },
    { 0x24, 0x18, 0x3C, 0x66, 0x18, 0x7E, 0x3C, 0x18 },
};
const uint16_t LOVE_HUG_DUR[] = { 150, 200, 250, 1000, 250, 150 };
const FrameSeq LOVE_HUG_SEQ = {
    LOVE_HUG_FRAMES, LOVE_HUG_DUR, 6, NO_LOOP, nullptr
};

// SURPRISED: play once - widen, mouth opens, hold, relax.
const uint8_t SURPRISE_FRAMES[][8] = {
    { 0,          0b01100110, 0b01100110, 0b01100110, 0, 0,          0b00111100, 0          }, // 0 neutral
    { 0b01100110, 0b01100110, 0b01100110, 0b01100110, 0, 0,          0b00011000, 0          }, // 1 eyes jump up/taller
    { 0b01100110, 0b11100111, 0b11100111, 0b01100110, 0, 0b00011000, 0b00100100, 0b00011000 }, // 2 round + "o"
    { 0b01100110, 0b11100111, 0b11100111, 0b01100110, 0, 0b00111100, 0b01000010, 0b00111100 }, // 3 round + wide "O"
    { 0b01100110, 0b01100110, 0b01100110, 0b01100110, 0, 0b00011000, 0b00100100, 0b00011000 }, // 4 relax
    { 0,          0b01100110, 0b01100110, 0b01100110, 0, 0,          0b00011000, 0          }, // 5 settle
    { 0,          0b01100110, 0b01100110, 0b01100110, 0, 0,          0b00111100, 0          }, // 6 neutral
};
const uint16_t SURPRISE_DUR[] = { 60, 60, 80, 1300, 100, 80, 90 };
const FrameSeq SURPRISE_SEQ = { SURPRISE_FRAMES, SURPRISE_DUR,
                                sizeof(SURPRISE_DUR) / sizeof(SURPRISE_DUR[0]), NO_LOOP, nullptr };

// ----------------------------------------------------------------------------
// Animation table
// ----------------------------------------------------------------------------
// ============================================================================
// HORROR animations
// ============================================================================

// ---- CREEPY_EYES: fade in from the dark, slanted ring eyes, blink, stare -----
// 0 dark | 1 faint pupils | 2 slits | 3 lower lids | 4 solid | 5 open (loop) ...
const uint8_t CREEPY_FRAMES[][8] = {
    { 0, 0, 0,          0,          0,          0, 0, 0 }, //  0 dark
    { 0, 0, 0,          0b01000010, 0,          0, 0, 0 }, //  1 faint glints
    { 0, 0, 0,          0b11100111, 0,          0, 0, 0 }, //  2 slits
    { 0, 0, 0,          0b11100111, 0b01100110, 0, 0, 0 }, //  3 lower lids
    { 0, 0, 0b11000011, 0b11100111, 0b01100110, 0, 0, 0 }, //  4 solid glare
    { 0, 0, 0b11000011, 0b10100101, 0b01100110, 0, 0, 0 }, //  5 OPEN (hollow pupil)
    { 0, 0, 0,          0b11100111, 0b01100110, 0, 0, 0 }, //  6 lid half down
    { 0, 0, 0,          0b11100111, 0,          0, 0, 0 }, //  7 closed
    { 0, 0, 0,          0b11100111, 0b01100110, 0, 0, 0 }, //  8 lid half up
    { 0, 0, 0b11000011, 0b10100101, 0b01100110, 0, 0, 0 }, //  9 open
    { 0, 0, 0,          0b11100111, 0b01100110, 0, 0, 0 }, // 10 half
    { 0, 0, 0,          0b11100111, 0,          0, 0, 0 }, // 11 closed
    { 0, 0, 0,          0b11100111, 0b01100110, 0, 0, 0 }, // 12 half
    { 0, 0, 0b11000011, 0b10100101, 0b01100110, 0, 0, 0 }, // 13 open (brief)
    { 0, 0, 0,          0b11100111, 0b01100110, 0, 0, 0 }, // 14 half
    { 0, 0, 0,          0b11100111, 0,          0, 0, 0 }, // 15 closed
    { 0, 0, 0,          0b11100111, 0b01100110, 0, 0, 0 }, // 16 half
};
const uint16_t CREEPY_DUR[] = { 800, 600, 600, 500, 500, 1800, 70, 110, 70, 2600,
                                60, 90, 60, 140, 60, 90, 60 };
const int8_t CREEPY_INT[] = { 0, -5, -4, -3, -2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2 };
const FrameSeq CREEPY_SEQ = { CREEPY_FRAMES, CREEPY_DUR,
                              sizeof(CREEPY_DUR) / sizeof(CREEPY_DUR[0]), 5, CREEPY_INT };

// ---- EVIL_SMILE: neutral face -> eyes shrink to pinpricks, grin stretches ----
const uint8_t EVIL_FRAMES[][8] = {
    { 0, 0b01100110, 0b01100110, 0b01100110, 0,          0,          0b00111100, 0          }, // 0 neutral
    { 0, 0b01100110, 0b01100110, 0b01100110, 0,          0,          0b01000010, 0b00111100 }, // 1 faint smile
    { 0, 0,          0b01100110, 0b01100110, 0,          0b10000001, 0b01000010, 0b00111100 }, // 2 eyes narrow, wide smile
    { 0, 0,          0b01100110, 0b01100110, 0,          0b10000001, 0b01111110, 0b00111100 }, // 3 teeth
    { 0, 0,          0b01000010, 0b01000010, 0,          0b10000001, 0b01111110, 0b00111100 }, // 4 pinprick eyes
    { 0, 0,          0b01000010, 0b01000010, 0b10000001, 0b10000001, 0b01111110, 0b00111100 }, // 5 grin up the cheeks
    { 0, 0,          0,          0,          0b10000001, 0b10000001, 0b01111110, 0b00111100 }, // 6 eyes blink out
};
const uint16_t EVIL_DUR[] = { 1800, 800, 700, 600, 1100, 1800, 120 };
const FrameSeq EVIL_SEQ = { EVIL_FRAMES, EVIL_DUR,
                            sizeof(EVIL_DUR) / sizeof(EVIL_DUR[0]), 0, nullptr };

// ---- GLITCH_FACE: tears, inversion, dissolve, scanline rebuild ---------------
const uint8_t GLITCH_FRAMES[][8] = {
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0, 0b00111100, 0 }, //  0 clean
    { 0, 0b01100110, 0b00011001, 0b01100110, 0, 0, 0b00111100, 0 }, //  1 tear (row 2 slides)
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0, 0b00111100, 0 }, //  2 clean
    { 0, 0b00110011, 0b01100110, 0b11001100, 0, 0, 0b00111100, 0 }, //  3 tear (rows 1/3 split)
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0, 0b00111100, 0 }, //  4 clean
    { 0, 0b11001100, 0b00011001, 0b10011000, 0, 0, 0b00011110, 0 }, //  5 shear
    { 0, 0b10011001, 0,          0b10011001, 0, 0, 0b11000011, 0 }, //  6 inverted rows
    { 0, 0,          0,          0b01100110, 0b01100110, 0b01100110, 0, 0 }, //  7 face slips down
    { 0, 0b01000010, 0b00100100, 0b01000010, 0, 0, 0b00101000, 0 }, //  8 dissolving
    { 0, 0,          0b00000100, 0,          0, 0, 0b00001000, 0 }, //  9 almost gone
    { 0, 0,          0,          0,          0, 0, 0,          0 }, // 10 void
    { 0, 0b01100110, 0,          0,          0, 0, 0,          0 }, // 11 rebuild: row 1
    { 0, 0b01100110, 0b01100110, 0,          0, 0, 0,          0 }, // 12 row 2
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0, 0,          0 }, // 13 eyes complete
    { 0, 0b01100110, 0b01100110, 0b01100110, 0, 0, 0b00001111, 0 }, // 14 mouth, misplaced
    { 0, 0b01100110, 0b00110011, 0b01100110, 0, 0, 0b00111100, 0 }, // 15 last twitch
};
const uint16_t GLITCH_DUR[] = { 1500, 70, 90, 60, 1100, 60, 70, 60, 90, 110, 260,
                                90, 90, 90, 80, 60 };
const FrameSeq GLITCH_SEQ = { GLITCH_FRAMES, GLITCH_DUR,
                              sizeof(GLITCH_DUR) / sizeof(GLITCH_DUR[0]), 0, nullptr };

// ---- HEARTBEAT: small / medium / large heart, two beats with uneven rests ----
#define HB_S { 0, 0, 0,          0b00100100, 0b00111100, 0b00011000, 0,          0 }
#define HB_M { 0, 0, 0b01100110, 0b01111110, 0b00111100, 0b00011000, 0,          0 }
#define HB_L { 0, 0b01100110, 0b11111111, 0b11111111, 0b01111110, 0b00111100, 0b00011000, 0 }
const uint8_t HEART_FRAMES[][8] = {
    HB_S, HB_M, HB_L, HB_M, HB_S, HB_M, HB_L, HB_M, HB_S,    // beat 1, short rest
          HB_M, HB_L, HB_M, HB_S, HB_M, HB_L, HB_M, HB_S,    // beat 2, long rest
};
const uint16_t HEART_DUR[] = { 200, 70, 140, 90, 80, 70, 110, 100, 350,
                                    70, 140, 90, 80, 70, 110, 100, 900 };
const int8_t HEART_INT[]   = { -2, 0, 4, 0, -2, 0, 4, 0, -2,
                                   0, 4, 0, -2, 0, 4, 0, -2 };
const FrameSeq HEART_SEQ = { HEART_FRAMES, HEART_DUR,
                             sizeof(HEART_DUR) / sizeof(HEART_DUR[0]), 0, HEART_INT };

// ---- SKELETON_DANCE: 5-wide sprite (rows 0-2 skull, 3-7 body), swaying -------
struct DanceStep { int8_t off; uint8_t pose; uint8_t jaw; };
const uint8_t DANCE_SKULL[3]   = { 0b01110, 0b10101, 0b01110 };
const uint8_t DANCE_JAW_OPEN   = 0b01010;                     // rattling teeth
const uint8_t DANCE_BODY[4][5] = {
    { 0b00100, 0b01110, 0b10101, 0b00100, 0b01010 },          // 0 standing
    { 0b10100, 0b01110, 0b00101, 0b00100, 0b01001 },          // 1 left arm up
    { 0b00101, 0b01110, 0b10100, 0b00100, 0b10010 },          // 2 right arm up
    { 0b10101, 0b01110, 0b00100, 0b00100, 0b01010 },          // 3 both arms up
};
const DanceStep DANCE_STEPS[] = {
    { 1, 0, 0 }, { 2, 1, 1 }, { 3, 3, 0 }, { 2, 2, 1 },
    { 1, 0, 0 }, { 0, 2, 1 }, { 0, 3, 0 }, { 1, 1, 1 },
};
const unsigned long DANCE_BEAT_MS = 240;

void renderHorrorSkeletonDance(unsigned long now) {
    unsigned long n = sizeof(DANCE_STEPS) / sizeof(DANCE_STEPS[0]);
    const DanceStep& s = DANCE_STEPS[((now - animStart) / DANCE_BEAT_MS) % n];
    uint8_t sh = 3 - s.off;                                   // off 0..3 keeps it on-screen
    frameBuf[0] = (uint8_t)(DANCE_SKULL[0] << sh);
    frameBuf[1] = (uint8_t)(DANCE_SKULL[1] << sh);
    frameBuf[2] = (uint8_t)((s.jaw ? DANCE_JAW_OPEN : DANCE_SKULL[2]) << sh);
    for (uint8_t r = 0; r < 5; r++) frameBuf[3 + r] = (uint8_t)(DANCE_BODY[s.pose][r] << sh);
}

// ---- SKULL_REVEAL: ordered-dither fade-in + brightness ramp ------------------
const uint8_t SKULL_FRAME[8] = {
    0b00111100, 0b01111110, 0b10011001, 0b10011001,
    0b11100111, 0b01111110, 0b01011010, 0b00111100,
};
const uint8_t SKULL_JAW_FRAME[8] = {                          // jaw dropped
    0b00111100, 0b01111110, 0b10011001, 0b10011001,
    0b11100111, 0b01111110, 0b00000000, 0b01011010,
};
const uint8_t BAYER4[4][4] = {
    {  0,  8,  2, 10 }, { 12,  4, 14,  6 }, {  3, 11,  1,  9 }, { 15,  7, 13,  5 },
};
const unsigned long SKULL_REVEAL_MS = 3200, SKULL_HOLD_MS = 2600,
                    SKULL_FADE_MS = 1600,   SKULL_DARK_MS = 1200;

void renderHorrorSkullReveal(unsigned long now) {
    const unsigned long total = SKULL_REVEAL_MS + SKULL_HOLD_MS + SKULL_FADE_MS + SKULL_DARK_MS;
    unsigned long t = (now - animStart) % total;
    unsigned long top = baseIntensity + 3;
    if (top > 15) top = 15;
    const uint8_t* src = SKULL_FRAME;
    int level = 0;                                            // 0..16 dither threshold

    if (t < SKULL_REVEAL_MS) {
        level = (int)(t * 17 / SKULL_REVEAL_MS);
        wantIntensity = (uint8_t)(1 + (top - 1) * t / SKULL_REVEAL_MS);
    } else if ((t -= SKULL_REVEAL_MS) < SKULL_HOLD_MS) {
        level = 16;
        wantIntensity = (uint8_t)top;
        if ((t >= 900 && t < 1050) || (t >= 1200 && t < 1350)) src = SKULL_JAW_FRAME;  // clack-clack
    } else if ((t -= SKULL_HOLD_MS) < SKULL_FADE_MS) {
        level = 16 - (int)(t * 17 / SKULL_FADE_MS);
        wantIntensity = (uint8_t)(top - (top - 1) * t / SKULL_FADE_MS);
    } else {
        return;                                               // darkness
    }
    for (uint8_t y = 0; y < 8; y++) {
        for (uint8_t x = 0; x < 8; x++) {
            if ((src[y] & (0x80 >> x)) && (level >= 16 || BAYER4[y & 3][x & 3] < level)) setPx(x, y);
        }
    }
}

// ============================================================================
// CYBERDECK SYSTEM animations (pure visuals - no sensor access)
// ============================================================================

inline uint8_t tri16(unsigned long p) { p &= 15; return (uint8_t)(p < 8 ? p : 16 - p); }  // 0..8..0

// ---- RADAR_SCAN: sweep line around the 28-pixel border, dithered trail, blips ----
struct Blip { uint8_t x, y, ring; };
const Blip RADAR_BLIPS[] = { { 5, 2, 7 }, { 2, 5, 21 }, { 6, 5, 13 }, { 1, 2, 27 } };

void renderSysRadarScan(unsigned long now) {
    unsigned long t = now - animStart;
    int head = (int)((t / 80) % 28);
    for (uint8_t b = 0; b < sizeof(RADAR_BLIPS) / sizeof(RADAR_BLIPS[0]); b++) {
        int age = (head + 28 - RADAR_BLIPS[b].ring) % 28;      // steps since the sweep passed
        if (age < 14) setPx(RADAR_BLIPS[b].x, RADAR_BLIPS[b].y);
    }
    for (int k = 4; k >= 0; k -= 2) {                          // trail first, head last
        uint8_t x, y;
        sqRingPos(8, 0, (uint8_t)((head + 28 - k) % 28), x, y);
        drawLine(x > 3 ? 4 : 3, y > 3 ? 4 : 3, x, y, k > 0);
    }
}

// ---- LOADING: 6-pixel comet around a 6x6 ring, pulsing core ----
void renderSysLoading(unsigned long now) {
    unsigned long t = now - animStart;
    int head = (int)((t / 55) % 20);
    for (int k = 0; k < 6; k++) {
        uint8_t x, y;
        sqRingPos(6, 1, (uint8_t)((head + 20 - k) % 20), x, y);
        setPx(x, y);
    }
    if (((t / 250) & 1) == 0) { setPx(3, 3); setPx(4, 3); setPx(3, 4); setPx(4, 4); }
}

// ---- VOICE_WAVES: mirrored bars, ripple travels outward from the centre,
//      overall amplitude slowly breathes ----
void renderSysVoiceWaves(unsigned long now) {
    unsigned long t = now - animStart;
    unsigned long phase = t / 70;
    uint8_t env = 1 + (tri16(t / 500) * 2) / 8;                // 1..3
    for (uint8_t c = 0; c < 8; c++) {
        uint8_t d = c < 4 ? 3 - c : c - 4;                     // distance from centre
        uint8_t hh = (uint8_t)(1 + (tri16(phase + 48 - d * 3) * env) / 8);   // 1..4
        for (int8_t y = 4 - hh; y <= 3 + hh; y++) setPx(c, y);
    }
}

// ---- DATA_STREAM: per-column falling drops with a flickering "bit" tail ----
const uint8_t STREAM_STEP_MS[8] = { 80, 120, 60, 100, 140, 70, 110, 90 };
const uint8_t STREAM_PHASE[8]   = {  0,   5,  9,   2,  11,  7,   3, 13 };

void renderSysDataStream(unsigned long now) {
    unsigned long t = now - animStart;
    for (uint8_t x = 0; x < 8; x++) {
        int pos = (int)(((t / STREAM_STEP_MS[x]) + STREAM_PHASE[x]) % 14);
        for (int k = 0; k < 4; k++) {
            int yy = pos - k;
            if (yy < 0 || yy > 7) continue;
            if (k < 2 || ((x * 5 + yy * 3 + (int)(t / 180)) & 3) != 0) setPx(x, (uint8_t)yy);
        }
    }
}

// ---- SIGNAL_LOST: 3 signal bars + X, dropping out and flickering ----
const uint8_t SIGNAL_FRAMES[][8] = {
    { 0b00000101, 0b00000010, 0b00001101, 0b00001000, 0b00101000, 0b00101000, 0b10101000, 0b10101000 }, //  0 full + X
    { 0,          0,          0b00001000, 0b00001000, 0b00101000, 0b00101000, 0b10101000, 0b10101000 }, //  1 full, X off
    { 0b00000101, 0b00000010, 0b00001101, 0b00001000, 0b00101000, 0b00101000, 0b10101000, 0b10101000 }, //  2 full + X
    { 0b00000101, 0b00000010, 0b00001101, 0,          0b00101000, 0b00100000, 0b10101000, 0b10100000 }, //  3 bar 3 breaking up
    { 0,          0,          0,          0,          0b00100000, 0b00100000, 0b10100000, 0b10100000 }, //  4 bar 3 gone
    { 0b00000101, 0b00000010, 0b00000101, 0,          0b00100000, 0b00100000, 0b10100000, 0b10100000 }, //  5 + X
    { 0,          0,          0,          0,          0,          0,          0b10000000, 0b10000000 }, //  6 one bar left
    { 0b00000101, 0b00000010, 0b00000101, 0,          0,          0,          0b10000000, 0b10000000 }, //  7 + X
    { 0,          0,          0,          0,          0,          0,          0b10000000, 0b10000000 }, //  8 X off
    { 0,          0,          0,          0,          0b00100000, 0,          0b10100000, 0b10000000 }, //  9 flicker: bar 2 tries
    { 0,          0,          0,          0,          0b00100000, 0b00100000, 0b10100000, 0b10100000 }, // 10 bar 2 back
};
const uint16_t SIGNAL_DUR[] = { 700, 150, 120, 180, 250, 250, 300, 500, 400, 150, 150 };
const FrameSeq SIGNAL_SEQ = { SIGNAL_FRAMES, SIGNAL_DUR,
                              sizeof(SIGNAL_DUR) / sizeof(SIGNAL_DUR[0]), 0, nullptr };

// ---- WARNING: triangle with "!" - three quick flashes, then a pause ----
#define WARN_T { 0b00011000, 0b00100100, 0b00100100, 0b01100110, 0b01100110, 0b11111111, 0b11100111, 0b11111111 }
#define WARN_0 { 0, 0, 0, 0, 0, 0, 0, 0 }
const uint8_t WARN_FRAMES[][8] = { WARN_T, WARN_0, WARN_T, WARN_0, WARN_T, WARN_0 };
const uint16_t WARN_DUR[] = { 250, 130, 250, 130, 250, 550 };
const int8_t WARN_INT[]   = {   4,   0,   4,   0,   4,   0 };
const FrameSeq WARN_SEQ = { WARN_FRAMES, WARN_DUR,
                            sizeof(WARN_DUR) / sizeof(WARN_DUR[0]), 0, WARN_INT };

// ---- SYSTEM_BOOT (one-shot): scattered fill + brightness ramp, flash, blank,
//      border traces clockwise, core lights = "ready". Returns true when finished.
bool renderSystemBoot(unsigned long now) {
    const unsigned long FILL = 1400, FLASH = 200, GAP = 150, RING = 700, CORE = 300, HOLD = 400;
    unsigned long t = now - animStart;
    if (t < FILL) {
        uint8_t n = (uint8_t)(t * 64 / FILL);
        for (uint8_t i = 0; i < n; i++) {
            uint8_t pos = (uint8_t)((i * 37) & 63);            // 37 is coprime with 64
            setPx(pos & 7, pos >> 3);
        }
        wantIntensity = (uint8_t)(1 + (unsigned long)(baseIntensity ? baseIntensity - 1 : 0) * t / FILL);
    } else if (t < FILL + FLASH) {
        memset(frameBuf, 0xFF, 8);
        wantIntensity = baseIntensity + 4 > 15 ? 15 : baseIntensity + 4;
    } else if (t >= FILL + FLASH + GAP) {
        unsigned long u = t - (FILL + FLASH + GAP);
        uint8_t n = u < RING ? (uint8_t)(u * 28 / RING) : 28;
        for (uint8_t i = 0; i < n; i++) {
            uint8_t x, y;
            sqRingPos(8, 0, i, x, y);
            setPx(x, y);
        }
        if (u >= RING) { setPx(3, 3); setPx(4, 3); setPx(3, 4); setPx(4, 4); }
    }
    return t >= FILL + FLASH + GAP + RING + CORE + HOLD;
}

// ---- ULTRASONIC_SCAN: sonar arcs from a bottom-centre transducer pair, an
//      object catches the wavefront, then an echo ring returns and the sensor
//      flashes ("detection pulse"). Purely visual - the firmware owns the sensors.
void drawArc(int R) {                                          // ring of radius R/2 pixels
    int lo = (R - 1) * (R - 1), hi = (R + 1) * (R + 1);
    for (int y = 0; y < 8; y++) {
        for (int x = 0; x < 8; x++) {
            int dx = 2 * x - 7, dy = 2 * y - 15;
            int d2 = dx * dx + dy * dy;
            if (d2 >= lo && d2 <= hi) setPx((uint8_t)x, (uint8_t)y);
        }
    }
}

void renderSysUltrasonicScan(unsigned long now) {
    const unsigned long STEP = 70, EMIT_STEPS = 17, ECHO_STEPS = 9, HOLD = 400;
    const unsigned long EMIT_MS = EMIT_STEPS * STEP, ECHO_MS = ECHO_STEPS * STEP;
    unsigned long t = (now - animStart) % (EMIT_MS + ECHO_MS + HOLD);
    bool object = false, sensor = true;

    if (t < EMIT_MS) {
        int R = 2 + (int)(t / STEP);                           // 2..18
        drawArc(R);
        if (R - 6 >= 2) drawArc(R - 6);                        // trailing ring
        object = R >= 10;
    } else if (t < EMIT_MS + ECHO_MS) {
        int R = 11 - (int)((t - EMIT_MS) / STEP);              // 11..3, contracting
        drawArc(R);
        object = ((t / 140) & 1) == 0;                         // object pulses
        wantIntensity = baseIntensity + 3 > 15 ? 15 : baseIntensity + 3;
    } else {
        object = true;
        sensor = ((t / 100) & 1) == 0;                         // sensor blinks: detection
        wantIntensity = baseIntensity + 3 > 15 ? 15 : baseIntensity + 3;
    }
    if (sensor) { setPx(2, 7); setPx(5, 7); }
    if (object) { setPx(5, 2); setPx(6, 2); setPx(5, 3); setPx(6, 3); }
}

enum Kind : uint8_t { K_SEQ, K_IDLE, K_SPEAK, K_SLEEP, K_DANCE, K_SKULL,
                  K_RADAR, K_LOADING, K_VOICE, K_STREAM, K_BOOT, K_ULTRA };
struct AnimDesc {
    const char* name;
    Kind kind;
    const FrameSeq* seq;
    bool once;
};
const AnimDesc ANIMS[] = {
    { "IDLE",      K_IDLE,  nullptr,        false },
    { "LISTENING", K_SEQ,   &LISTEN_SEQ,    false },
    { "THINKING",  K_SEQ,   &THINK_SEQ,     false },
    { "SPEAKING",  K_SPEAK, nullptr,        false },
    { "SLEEPING",  K_SLEEP, nullptr,        false },
    { "SURPRISED", K_SEQ,   &SURPRISE_SEQ,  true  },
    { "CREEPY_EYES",     K_SEQ,   &CREEPY_SEQ, false },
    { "SKULL_REVEAL",    K_SKULL, nullptr,     false },
    { "SKELETON_DANCE",  K_DANCE, nullptr,     false },
    { "EVIL_SMILE",      K_SEQ,   &EVIL_SEQ,   false },
    { "GLITCH_FACE",     K_SEQ,   &GLITCH_SEQ, false },
    { "HEARTBEAT",       K_SEQ,   &HEART_SEQ,  false },
    { "RADAR_SCAN",      K_RADAR,   nullptr,      false },
    { "LOADING",         K_LOADING, nullptr,      false },
    { "VOICE_WAVES",     K_VOICE,   nullptr,      false },
    { "DATA_STREAM",     K_STREAM,  nullptr,      false },
    { "SIGNAL_LOST",     K_SEQ,     &SIGNAL_SEQ,  false },
    { "SYSTEM_BOOT",     K_BOOT,    nullptr,      true  },   // one-shot
    { "WARNING",         K_SEQ,     &WARN_SEQ,    false },
    { "ULTRASONIC_SCAN", K_ULTRA,   nullptr,      false },
    { "RED_LIGHT",       K_SEQ,     &RED_LIGHT_SEQ,       false },
    { "GREEN_LIGHT",     K_SEQ,     &GREEN_LIGHT_SEQ,     false },
    { "DOLL_STARE",      K_SEQ,     &DOLL_STARE_SEQ,      false },
    { "DOLL_TURN",       K_SEQ,     &DOLL_TURN_SEQ,       true  },
    { "CIRCLE_SYMBOL",   K_SEQ,     &CIRCLE_SYMBOL_SEQ,   false },
    { "TRIANGLE_SYMBOL", K_SEQ,     &TRIANGLE_SYMBOL_SEQ, false },
    { "SQUARE_SYMBOL",   K_SEQ,     &SQUARE_SYMBOL_SEQ,   false },
    { "COUNTDOWN",       K_SEQ,     &COUNTDOWN_SEQ,       true  },
    { "ELIMINATED",      K_SEQ,     &ELIMINATED_SEQ,      true  },
    { "SURVIVAL",        K_SEQ,     &SURVIVAL_SEQ,        true  },
    { "NO_HUG",          K_SEQ,     &NO_HUG_SEQ,          true  },
    { "LOVE_HUG",        K_SEQ,     &LOVE_HUG_SEQ,        true  },
};
static_assert(sizeof(ANIMS) / sizeof(ANIMS[0]) == (size_t)AnimId::COUNT,
              "ANIMS table must match AnimId enum");

bool validId(AnimId id) { return (uint8_t)id < (uint8_t)AnimId::COUNT; }

// ----------------------------------------------------------------------------
// Shared blink helper (idle + speaking). Eyes are rows 1-3.
// ----------------------------------------------------------------------------
struct Blinker { bool active; unsigned long start; unsigned long next; } blinker;

void blinkReset(unsigned long now) {
    blinker.active = false;
    blinker.next = now + rndRange(1500, 3500);
}
void blinkApply(uint8_t* f, unsigned long now) {
    if (!blinker.active) {
        if (!due(now, blinker.next)) return;
        blinker.active = true;
        blinker.start = now;
    }
    unsigned long b = now - blinker.start;
    if (b < 60)       { f[1] = 0; }                 // lid half down
    else if (b < 150) { f[1] = 0; f[2] = 0; }       // closed (row 3 stays as lash line)
    else if (b < 210) { f[1] = 0; }                 // lid half up
    else {
        blinker.active = false;                     // ~14%: quick double blink
        blinker.next = now + ((rnd16() % 100) < 14 ? 180UL : rndRange(2200, 5200));
    }
}

// ----------------------------------------------------------------------------
// Per-animation state + render functions
// ----------------------------------------------------------------------------
struct { uint8_t pose; bool pendingHappy; unsigned long nextPose, poseEnd; } idle;
struct { uint8_t shape; unsigned long nextStep; } speak;
struct { bool active; unsigned long start, next; } zz;

void renderSelenaIdle(unsigned long now) {
    if (idle.pose == POSE_NEUTRAL) {
        if (due(now, idle.nextPose)) {
            uint8_t pick = 1 + (rnd16() % 4);               // 1..4
            if (pick == POSE_HAPPY) {                       // smile first, then happy
                idle.pose = POSE_SMILE;
                idle.pendingHappy = true;
                idle.poseEnd = now + 350;
            } else {
                idle.pose = pick;
                idle.poseEnd = now + (pick == POSE_SMILE ? rndRange(1400, 2400)
                                                         : rndRange(900, 1800));
            }
        }
    } else if (due(now, idle.poseEnd)) {
        if (idle.pendingHappy) {
            idle.pose = POSE_HAPPY;
            idle.pendingHappy = false;
            idle.poseEnd = now + rndRange(1200, 2000);
        } else if (idle.pose == POSE_HAPPY) {               // relax via smile
            idle.pose = POSE_SMILE;
            idle.poseEnd = now + 300;
        } else {
            idle.pose = POSE_NEUTRAL;
            idle.nextPose = now + rndRange(4000, 8000);
        }
    }
    memcpy(frameBuf, IDLE_FRAMES[idle.pose], 8);
    if (idle.pose != POSE_HAPPY) blinkApply(frameBuf, now);
}

void renderSelenaSpeaking(unsigned long now) {
    if (due(now, speak.nextStep)) {
        uint8_t r = rnd16() % 100;
        switch (speak.shape) {
            case 0:
                if (r < 18) { speak.nextStep = now + rndRange(240, 420); }   // pause between words
                else        { speak.shape = 1; speak.nextStep = now + rndRange(80, 130); }
                break;
            case 1:
                speak.shape = (r < 25) ? 0 : 2;
                speak.nextStep = now + (speak.shape == 0 ? rndRange(90, 170) : rndRange(80, 140));
                break;
            case 2:
                speak.shape = (r < 45) ? 1 : 3;
                speak.nextStep = now + rndRange(80, 140);
                break;
            default:
                speak.shape = 2;
                speak.nextStep = now + rndRange(90, 150);
                break;
        }
    }
    memcpy(frameBuf, SPEAK_FRAMES[speak.shape], 8);
    blinkApply(frameBuf, now);
}

void renderSelenaSleeping(unsigned long now) {
    unsigned long t = now - animStart;
    if (t < 250) {                                          // eyelids droop
        memcpy(frameBuf, SPEAK_FRAMES[0], 8);
        frameBuf[1] = 0;
    } else {
        memcpy(frameBuf, SLEEP_FRAMES[((t - 250) % 2600) < 1500 ? 0 : 1], 8);
    }
    if (!zz.active && due(now, zz.next)) { zz.active = true; zz.start = now; }
    if (zz.active) {
        unsigned long step = (now - zz.start) / 380;
        switch (step) {
            case 0:  setPx(6, 2);  break;                   // tiny dot
            case 1:  setPx(7, 1);  break;                   // drifts up-right
            case 2:  drawZ(5, 0);  break;                   // full Z
            case 3:  drawZ(5, -1); break;                   // floats out the top
            case 4:  drawZ(5, -2); break;
            default:
                zz.active = false;
                zz.next = now + rndRange(1500, 3500);
                break;
        }
    }
}

// Which frame of a sequence is showing at time t? Sets done for finished one-shots.
uint8_t seqFrameIndex(const FrameSeq& s, unsigned long t, bool& done) {
    done = false;
    uint8_t ls = (s.loopStart == NO_LOOP) ? s.count : s.loopStart;
    unsigned long intro = 0;
    for (uint8_t i = 0; i < ls; i++) intro += s.durMs[i];

    unsigned long pos;
    uint8_t i;
    if (t < intro) {
        pos = t; i = 0;
    } else if (ls >= s.count) {
        done = true;
        return s.count - 1;
    } else {
        unsigned long loopLen = 0;
        for (i = ls; i < s.count; i++) loopLen += s.durMs[i];
        pos = (t - intro) % loopLen;
        i = ls;
    }
    while (pos >= s.durMs[i]) { pos -= s.durMs[i]; i++; }
    return i;
}

// ----------------------------------------------------------------------------
// Display output: only send rows that changed.
// ----------------------------------------------------------------------------
void flushFrame() {
    for (uint8_t r = 0; r < 8; r++) {
        if (frameBuf[r] != shownBuf[r]) {
            mx->setRow(0, r, frameBuf[r]);
            shownBuf[r] = frameBuf[r];
        }
    }
}

void applyIntensity(uint8_t v) {
    if (v > 15) v = 15;
    if (v != curIntensity) {
        mx->setIntensity(0, v);
        curIntensity = v;
    }
}

void startAnimation(AnimId id) {
    unsigned long now = millis();
    current = id;
    animStart = now;
    needRender = true;
    switch (ANIMS[(uint8_t)id].kind) {
        case K_IDLE:
            idle.pose = POSE_NEUTRAL;
            idle.pendingHappy = false;
            idle.nextPose = now + rndRange(3500, 7000);
            idle.poseEnd = now;
            blinkReset(now);
            break;
        case K_SPEAK:
            speak.shape = 0;
            speak.nextStep = now + 100;
            blinkReset(now);
            break;
        case K_SLEEP:
            zz.active = false;
            zz.next = now + 1400;
            break;
        default:
            break;
    }
}

}  // namespace

// ============================================================================
// Public API
// ============================================================================
void initialize(LedControl& matrix, uint8_t intensity) {
    mx = &matrix;
    rngState ^= (uint16_t)micros();
    if (rngState == 0) rngState = 0xACE1;
    mx->shutdown(0, false);
    baseIntensity = intensity > 15 ? 15 : intensity;
    curIntensity = baseIntensity;
    wantIntensity = baseIntensity;
    mx->setIntensity(0, baseIntensity);
    mx->clearDisplay(0);
    memset(frameBuf, 0, sizeof(frameBuf));
    memset(shownBuf, 0, sizeof(shownBuf));
    current = AnimId::NONE;
    needRender = false;
}

void update() {
    if (!mx || current == AnimId::NONE) return;

    unsigned long now = millis();
    if (!needRender && (now - lastRender) < TICK_MS) return;
    needRender = false;
    lastRender = now;

    const AnimDesc& d = ANIMS[(uint8_t)current];
    bool done = false;

    memset(frameBuf, 0, sizeof(frameBuf));
    wantIntensity = baseIntensity;
    switch (d.kind) {
        case K_IDLE:  renderSelenaIdle(now);             break;
        case K_SPEAK: renderSelenaSpeaking(now);         break;
        case K_SLEEP: renderSelenaSleeping(now);         break;
        case K_DANCE: renderHorrorSkeletonDance(now);    break;
        case K_SKULL: renderHorrorSkullReveal(now);      break;
        case K_RADAR:   renderSysRadarScan(now);         break;
        case K_LOADING: renderSysLoading(now);           break;
        case K_VOICE:   renderSysVoiceWaves(now);        break;
        case K_STREAM:  renderSysDataStream(now);        break;
        case K_BOOT:    done = renderSystemBoot(now);    break;
        case K_ULTRA:   renderSysUltrasonicScan(now);    break;
        case K_SEQ: {
            uint8_t i = seqFrameIndex(*d.seq, now - animStart, done);
            memcpy(frameBuf, d.seq->frames[i], 8);
            if (d.seq->intOffset) {
                int v = (int)baseIntensity + d.seq->intOffset[i];
                wantIntensity = (uint8_t)(v < 0 ? 0 : (v > 15 ? 15 : v));
            }
            break;
        }
    }
    applyIntensity(wantIntensity);
    flushFrame();

    // A finished one-shot returns to the base animation (unless it IS the base).
    if (done && d.once && current != baseAnim) startAnimation(baseAnim);
}

void playAnimation(AnimId id) {
    if (!mx || !validId(id)) return;
    startAnimation(id);
}

void setAnimation(AnimId id) {
    if (!mx || !validId(id)) return;
    baseAnim = id;
    startAnimation(id);
}

void triggerAnimation(AnimId id) {
    if (!validId(id)) return;
    if (ANIMS[(uint8_t)id].once) playAnimation(id);
    else setAnimation(id);
}

void stopAnimation() {
    if (!mx) return;
    current = AnimId::NONE;
    memset(frameBuf, 0, sizeof(frameBuf));
    flushFrame();
    applyIntensity(baseIntensity);
}

AnimId getCurrentAnimation() { return current; }
AnimId getBaseAnimation()    { return baseAnim; }
bool   isOneShot(AnimId id)  { return validId(id) && ANIMS[(uint8_t)id].once; }

void setBrightness(uint8_t intensity) {
    baseIntensity = intensity > 15 ? 15 : intensity;
    if (mx) applyIntensity(baseIntensity);
}

const char* animationName(AnimId id) {
    return validId(id) ? ANIMS[(uint8_t)id].name : "NONE";
}

AnimId animationFromName(const char* name) {
    if (!name) return AnimId::NONE;
    if (strncmp(name, "SELENA_", 7) == 0) name += 7;
    else if (strncmp(name, "HORROR_", 7) == 0) name += 7;
    else if (strncmp(name, "SYS_", 4) == 0) name += 4;
    else if (strncmp(name, "SQUID_", 6) == 0) name += 6;
    if (strcmp(name, "BOOT") == 0) name = "SYSTEM_BOOT";
    for (uint8_t i = 0; i < (uint8_t)AnimId::COUNT; i++) {
        if (strcmp(name, ANIMS[i].name) == 0) return (AnimId)i;
    }
    return AnimId::NONE;
}

void selenaIdle()      { playAnimation(AnimId::SELENA_IDLE); }
void selenaListening() { playAnimation(AnimId::SELENA_LISTENING); }
void selenaThinking()  { playAnimation(AnimId::SELENA_THINKING); }
void selenaSpeaking()  { playAnimation(AnimId::SELENA_SPEAKING); }
void selenaSleeping()  { playAnimation(AnimId::SELENA_SLEEPING); }
void selenaSurprised() { playAnimation(AnimId::SELENA_SURPRISED); }

void horrorCreepyEyes()     { playAnimation(AnimId::HORROR_CREEPY_EYES); }
void horrorSkullReveal()    { playAnimation(AnimId::HORROR_SKULL_REVEAL); }
void horrorSkeletonDance()  { playAnimation(AnimId::HORROR_SKELETON_DANCE); }
void horrorEvilSmile()      { playAnimation(AnimId::HORROR_EVIL_SMILE); }
void horrorGlitchFace()     { playAnimation(AnimId::HORROR_GLITCH_FACE); }
void horrorHeartbeat()      { playAnimation(AnimId::HORROR_HEARTBEAT); }

void sysRadarScan()         { playAnimation(AnimId::SYS_RADAR_SCAN); }
void sysLoading()           { playAnimation(AnimId::SYS_LOADING); }
void sysVoiceWaves()        { playAnimation(AnimId::SYS_VOICE_WAVES); }
void sysDataStream()        { playAnimation(AnimId::SYS_DATA_STREAM); }
void sysSignalLost()        { playAnimation(AnimId::SYS_SIGNAL_LOST); }
void sysSystemBoot()        { playAnimation(AnimId::SYS_BOOT); }
void sysWarning()           { playAnimation(AnimId::SYS_WARNING); }
void sysUltrasonicScan()    { playAnimation(AnimId::SYS_ULTRASONIC_SCAN); }

}  // namespace MatrixAnim
