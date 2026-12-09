#pragma once
// ============================================================================
// MatrixAnim - non-blocking face / horror animations for a MAX7219 8x8 matrix.
// Uses the LedControl library only. No heap, no delay(), no Serial, no pinMode.
// The LedControl object (and therefore the pins) stays owned by uno_main.cpp.
// ============================================================================
#include <Arduino.h>
#include <LedControl.h>

namespace MatrixAnim {

enum class AnimId : uint8_t {
    // --- SELENA expressions ---
    SELENA_IDLE = 0,        // blinking eyes, occasional glance / smile / happy
    SELENA_LISTENING,       // wide round eyes with a gentle pulse
    SELENA_THINKING,        // eyes look up and sideways, "..." dots build up
    SELENA_SPEAKING,        // mouth opens/closes with a natural, random rhythm
    SELENA_SLEEPING,        // closed eyes, breathing mouth, floating Z
    SELENA_SURPRISED,       // one-shot: eyes widen, mouth opens, then relaxes
    // --- Horror ---
    HORROR_CREEPY_EYES,     // eyes fade in from the dark, blink, stare
    HORROR_SKULL_REVEAL,    // skull dithers in from darkness, jaw clacks, fades
    HORROR_SKELETON_DANCE,  // tiny skeleton sways side to side, jaw rattling
    HORROR_EVIL_SMILE,      // normal face slowly grows an unsettling grin
    HORROR_GLITCH_FACE,     // face tears, dissolves and rebuilds
    HORROR_HEARTBEAT,       // pixel heart "lub-dub" with an uneven pause
    // --- Cyberdeck system (visual feedback only; no sensor code) ---
    SYS_RADAR_SCAN,         // rotating radar sweep with fading trail and blips
    SYS_LOADING,            // spinning comet on a ring
    SYS_VOICE_WAVES,        // mirrored bars rippling outward from the centre
    SYS_DATA_STREAM,        // falling "digital rain" columns
    SYS_SIGNAL_LOST,        // signal bars + X, dropping out and flickering
    SYS_BOOT,               // one-shot startup (name: SYSTEM_BOOT)
    SYS_WARNING,            // flashing warning triangle
    SYS_ULTRASONIC_SCAN,    // sonar arcs, object, echo and detection pulse
    // --- Squid Game-inspired ---
    RED_LIGHT,
    GREEN_LIGHT,
    DOLL_STARE,
    DOLL_TURN,              // one-shot
    CIRCLE_SYMBOL,
    TRIANGLE_SYMBOL,
    SQUARE_SYMBOL,
    COUNTDOWN,              // one-shot
    ELIMINATED,             // one-shot
    SURVIVAL,               // one-shot
    NO_HUG,                 // one-shot playful rejection gesture
    LOVE_HUG,               // one-shot open-arms hug with hearts
    COUNT,
    NONE = 0xFF
};

// Call once from setup(). Powers up the matrix, sets brightness (0-15) and
// clears it. Nothing is drawn until an animation is started.
void initialize(LedControl& matrix, uint8_t intensity = 6);

// Call every loop(). Returns immediately unless a frame is due (~20 ms tick).
void update();

// Start an animation right now, interrupting whatever is running.
//  - Looping animations keep running until replaced.
//  - One-shot animations return to the base animation when done.
void playAnimation(AnimId id);

// Set the persistent "base" animation and start it. One-shot animations used
// here simply hold their last frame when they finish.
void setAnimation(AnimId id);

// One-shot -> playAnimation(), looping -> setAnimation().
void triggerAnimation(AnimId id);

// Halt playback and blank the display. Start again with play/set/trigger.
void stopAnimation();

AnimId getCurrentAnimation();   // NONE when stopped
AnimId getBaseAnimation();
bool   isOneShot(AnimId id);

// Base brightness 0..15. Some horror animations modulate brightness around
// this value (fade-ins, heartbeat) and always return to it.
void   setBrightness(uint8_t intensity);

// Name helpers: "IDLE", "CREEPY_EYES", "RADAR_SCAN", "SYSTEM_BOOT", ...
// Category prefixes are accepted; "BOOT" aliases SYSTEM_BOOT.
const char* animationName(AnimId id);
AnimId      animationFromName(const char* name);

// One clearly named entry point per animation (each = playAnimation).
void selenaIdle();
void selenaListening();
void selenaThinking();
void selenaSpeaking();
void selenaSleeping();
void selenaSurprised();

void horrorCreepyEyes();
void horrorSkullReveal();
void horrorSkeletonDance();
void horrorEvilSmile();
void horrorGlitchFace();
void horrorHeartbeat();

void sysRadarScan();
void sysLoading();
void sysVoiceWaves();
void sysDataStream();
void sysSignalLost();
void sysSystemBoot();        // one-shot: returns to the base animation
void sysWarning();
void sysUltrasonicScan();

}  // namespace MatrixAnim
