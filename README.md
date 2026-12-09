# SELENA CYBERDECK

**SELENA is a laptop-hosted, local-AI cyberdeck that combines conversational intelligence, voice, persistent memory, a web dashboard, two independent USB-connected microcontrollers, sensors, LCD and RGB feedback, an animated LED matrix, and several interactive physical modes.**

> **Documentation status:** This README describes the implementation found in the SELENA project workspace as of December 2026. Features are labeled by implementation status. Hardware-dependent behavior is not claimed as physically tested unless source code or an existing test suite establishes it.

## Table of Contents

1. [About SELENA](#about-selena)
2. [The Story Behind Her Creation](#the-story-behind-her-creation)
3. [Who Is SELENA? Personality and Attitude](#who-is-selena-personality-and-attitude)
4. [Implemented Features](#implemented-features)
5. [System Architecture](#system-architecture)
6. [Hardware Overview](#hardware-overview)
7. [Complete Hardware Connections](#complete-hardware-connections)
8. [Software Architecture](#software-architecture)
9. [Operating Modes](#operating-modes)
10. [Dashboard](#dashboard)
11. [Technology Stack](#technology-stack)
12. [Project Directory Structure](#project-directory-structure)
13. [Installation Prerequisites](#installation-prerequisites)
14. [Fresh Windows Installation](#fresh-windows-installation)
15. [Firmware Upload](#firmware-upload)
16. [Launching SELENA](#launching-selena)
17. [Using SELENA](#using-selena)
18. [API and Communication Protocols](#api-and-communication-protocols)
19. [Testing](#testing)
20. [Troubleshooting](#troubleshooting)
21. [Privacy and Security](#privacy-and-security)
22. [Roadmap](#roadmap)
23. [Credits](#credits)
24. [License](#license)

## About SELENA

SELENA is not a browser-only chatbot and not a single-board gadget. It is a **two-controller, laptop-coordinated personal assistant**:

- **Python** runs the assistant, Ollama client, Vosk voice recognizer, text-to-speech, memory, HTTP API, WebSocket server, mode logic, and serial coordination.
- **ESP32 DOIT DevKit V1** renders an I2C LCD, status colors, display text, and a boot sequence. It also acts as the physical mode-selector and voice-activation button.
- **Arduino UNO R4 Minima** reads ultrasonic sensors, DHT11 temperature/humidity, and light level; debounces two physical buttons; drives a MAX7219 8x8 LED matrix; and sounds a buzzer.
- **FastAPI** hosts the dashboard and JSON/WebSocket interface at `127.0.0.1:8000`.
- **Ollama** supplies local language-model inference using `nova-phi3`, created from Phi-3 Mini in the project Modelfile.

The ESP32 and UNO do **not** communicate directly. They are attached to the laptop independently through separate USB serial ports. The Python backend reads and writes each controller and becomes the central arbiter for mode changes, assistant state, telemetry, and animation commands.

### Status legend

- **Implemented:** present and exercised by source code or automated tests.
- **Hardware-dependent:** implemented in source, but final behavior depends on wiring and physical hardware.
- **Partial:** implementation exists but has environment or integration limitations.
- **Experimental:** a working concept whose reliability has not been established across hardware combinations.
- **Planned:** proposed only; no implementation claim is made.

## The Story Behind Her Creation

### A creative origin story

Imagine a desk where a voice assistant is more than a rectangular chat window. The idea behind SELENA began with a simple question: **what if the assistant could have a room presence?**

The fictional vision is of an assistant who can look idle, listen, think, and speak, while the desk itself reacts. Her blue idle light means she is waiting. Green means she is listening. Orange means she is processing. Purple means she is speaking. An 8x8 face on the UNO matrix can blink, glance, think, smile, or signal surprise. Sensors and buttons turn the conversation from a purely digital exchange into a small physical relationship.

From this perspective, SELENA was imagined as a companion interface rather than a conventional command-line tool:

1. The chatbot becomes a persistent desktop identity.
2. The desktop becomes a cyberdeck with an LCD and status light.
3. Physical input becomes as important as keyboard input.
4. Local AI becomes private infrastructure controlled by the user.
5. The same assistant can switch from normal conversation to games, Morse input, or music.

### How the implementation evolved

The repository evidence shows a **software-to-hardware integration project**, but it does not record a factual dated development timeline. The following is a description of the architecture rather than an invented historical milestone:

- The core assistant was implemented as a Python process using an Ollama chat API, persistent conversation state, and memory.
- Voice input was added with Vosk and a local Windows sound device.
- Speech output was added with `pyttsx3`, initially with Windows voice support.
- An ESP32 firmware was added for LCD, RGB feedback, and mode/voice buttons.
- An UNO R4 firmware was added for sensors and the MAX7219 matrix.
- Mode arbitration, Morse decoding, music playback, and the Squid Game controller were moved into Python so both boards could remain independent.
- A FastAPI dashboard and WebSocket layer connected browser interaction to the same backend.

Legacy identifiers such as `NovaState` and “NOVA” in console and protocol text remain in some ESP32-era code. The public assistant identity and API name in this implementation are **SELENA**.

### Why local AI

SELENA uses Ollama because conversation inference can run on the same Windows machine:

- No chat request is sent to an external inference API by the source code.
- The selected model is `nova-phi3`, based on `phi3:mini`.
- Voice recognition uses a local Vosk model.
- Memory is stored locally in JSON.
- The HTTP and WebSocket UI is hosted locally.

**This makes the core assistant substantially local, but not fully offline:** Ollama and Vosk model files must be downloaded, software and package dependencies must be obtained initially, and the dashboard loads Tailwind CSS and Google fonts from CDNs when it uses those external assets.

### Why two microcontrollers

The two-board design separates responsibilities:

- The ESP32 has strong serial and GPIO support for I2C and RGB control and is used for the LCD and mode-selector button.
- The UNO R4 uses the Arduino ecosystem libraries for DHT and matrix control and reads the ultrasonic sensors and buttons in dedicated firmware.
- Each board can be reset or reconnected independently.
- Python avoids implementing one monolithic firmware protocol for unrelated peripherals.
- A laptop remains the reliable coordination point for AI, Ollama, audio, the browser, and stateful modes.

## Who Is SELENA? Personality and Attitude

### Implemented conversational personality

SELENA’s system prompt defines her as:

- Warm and natural.
- Friendly and lightly playful.
- Sweet without being childish.
- Intelligent and concise.
- Able to understand follow-up questions from in-memory conversation history.
- Instructed to use saved memories when relevant.
- Instructed not to claim feelings or personal experiences.
- Instructed not to invent personal information.

The prompt is implemented in `serial_bridge.py`; a maximum of 10 conversation entries is retained in that in-memory history (five user/assistant exchanges).

### Implemented memory and expression

SELENA remembers selected facts in `python/memory.json`. The implementation recognizes preferences, goals, education, projects, interests, routines, tools, and general facts. Memory extraction happens before a chat request is sent to Ollama, and relevant memories are injected into the system prompt.

The memory manager:

- Persists up to 100 memories by default.
- Uses categorized, keyed records with UUIDs and timestamps.
- Rejects password, PIN, API-key, secret, token, credit-card, debit-card, account, login, and similar sensitive patterns.
- Supports manual, search, category, export, update, and delete operations.
- Creates backup copies when it detects corrupt or structurally invalid memory files.

> Personality is represented by behavior, not sentience. SELENA does not currently have emotions, consciousness, self-awareness, or biological experiences.

### Hardware personality feedback

**ESP32 LCD and RGB**

- Blue: idle.
- Green: listening.
- Orange: thinking/transcribing.
- Purple: speaking.
- Mode selection can show `SELECT MODE` and a mode name.
- Active mode can show `MODE ACTIVE` and a mode name.
- Morse mode can show the accumulated word on the LCD.

**UNO 8x8 matrix**

The matrix supports separate SELENA faces for idle, listening, thinking, speaking, sleeping, and surprise, as well as system and game animations. It runs non-blocking frame updates every 20 ms in the firmware.

**Desktop dashboard**

The dashboard updates through HTTP polling and WebSockets. It reflects assistant state, selected mode, voice transcription, hardware telemetry, memory operations, Morse text, and event notifications.

### Implemented versus future personality

**Implemented:** conversational tone prompt, memory, voice, in-memory follow-up context, button surprise reaction, physical state colors, LCD messages, and matrix expressions.

**Planned or not yet implemented:** persistent emotional profiles, autonomous daily behavior, personalized wake-word training, on-device camera/face recognition, customizable voice profiles, and verified physical hugging. Hug Detection is implemented through ultrasonic range behavior, but it is not a touch/embrace sensor.

## Implemented Features

### 1. Local AI conversation — **Implemented**

The dashboard and terminal send text to `process_message()`. It sets the assistant to `THINKING`, calls Ollama, stores the exchange in in-memory history, sets `SPEAKING`, and sends the answer to `pyttsx3`.

### 2. Ollama integration — **Implemented**

Requests go to `http://localhost:11434/api/chat` using the local `nova-phi3` model. The request contains the system prompt, recent conversation, and current user message. Responses are non-streaming.

### 3. Phi-3 Mini model configuration — **Implemented**

The Modelfile is:

```text
FROM phi3:mini
PARAMETER num_ctx 2048
PARAMETER num_batch 128
```

The implementation creates and uses the local Ollama model name `nova-phi3`.

### 4. Persistent memory — **Implemented**

Memory is stored at `python/memory.json`, with backups for corruption and migration in the same folder. The current API, terminal commands, and memory manager support add, search, stats, category listing, export, and deletion operations.

### 5. Voice recognition through Vosk — **Implemented, hardware-dependent**

The backend loads a nested Vosk model directory and captures PCM audio. It recognizes final and partial text, publishes interim/final voice updates, stops after 1.5 seconds of silence once speech is detected, times out after 8 seconds if no speech starts, and stops at 15 seconds maximum.

### 6. Text-to-speech through pyttsx3 — **Implemented, hardware-dependent**

TTS runs in a serialized worker thread. It prefers the named Microsoft Zira Desktop voice when available, falls back to the current Windows voice, uses rate `175` and volume `1.0`, and pauses relevant Squid/Music playback while speaking.

### 7. Microphone input — **Implemented, hardware-dependent**

The code searches sounddevice input devices for a name containing `Microphone Array`. It uses the device’s native sample rate and one or two input channels. Voice recognition is not guaranteed with a headset or renamed device.

### 8. SELENA dashboard — **Implemented**

The dashboard is a static Tailwind/HTML/CSS/JavaScript interface at `/`. It submits chat and voice requests, polls status and sensors, opens a WebSocket, and displays real-time updates.

### 9. Real-time hardware telemetry — **Implemented**

The UNO sends JSON telemetry every 500 ms. The backend caches and broadcasts it, and the dashboard shows ultrasonic, DHT, and LDR readings.

### 10. ESP32 LCD — **Hardware-dependent**

The ESP32 firmware drives a 16x2 I2C LCD at address `0x27`, with custom characters, boot progress, scrolling text, and animated listening/thinking/speaking states.

### 11. RGB status indication — **Hardware-dependent**

Three GPIO channels provide active-high RGB output and smoothly approach target colors. Listening, thinking, speaking, idle, and mode override states have defined behavior.

### 12. Button interactions — **Hardware-dependent**

- **ESP32 D18:** debounced; hold duration is sent after release. Under 2 seconds is short; 2 seconds or more is long.
- **UNO D2:** main button, dot in Morse mode, game elimination trigger during red, hidden sequence input.
- **UNO D3:** mode button, dash in Morse mode, hidden sequence confirmation, Squid cancellation.

### 13. Arduino sensor monitoring — **Hardware-dependent**

The UNO polls ultrasonic sensors and LDR; DHT11 runs approximately every 2 seconds; telemetry is sent every 500 ms.

### 14. Hug Detection — **Experimental and hardware-dependent**

Valid ultrasonic readings below 20 cm by default trigger the Hug path. Sensor 1 produces `NO_HUG`; sensor 2 produces `LOVE_HUG`. A 3-second default cooldown prevents immediate retriggers. Detection is valid only in normal SELENA hardware mode and while SELENA is idle/not busy. This is proximity logic, not contact or embrace sensing.

### 15. LED matrix animations — **Implemented, hardware-dependent**

The UNO Matrix implementation includes blinking/idle faces, listening, thinking, speaking, sleeping, surprise, horror/system states, Squid symbols/phases, elimination/survival, and hug animations.

### 16. Squid Game mode — **Implemented, partially hardware-dependent**

A 3-second intro is followed by five rounds by default. Every green phase lasts 5 seconds and every red phase lasts 3 seconds. The UNO matrix and ESP32 RGB change phase; the laptop plays/pause the collected MP3.

### 17. Morse Code mode — **Implemented, hardware-dependent**

UNO D2 represents dots and D3 represents dashes. A 1-second gap commits a letter, a 3-second gap commits and speaks a word. Decoded text is shown on the ESP32 and published through WebSockets.

### 18. Music mode — **Implemented**

The UNO D2/D3 and matrix do not control play/pause directly in Music mode. Selecting MUSIC starts one non-looping MP3. Selecting another mode stops it.

### 19. Backend state management — **Implemented**

The Python backend maintains assistant states, mode state, lock-protected interaction state, replay-safe serial commands, and mode selection state.

### 20. USB serial communication — **Implemented**

ESP32 and UNO each use 115200-baud newline-delimited serial protocols. The ESP32 uses text commands and button duration events. The UNO uses JSON telemetry/events/acks plus text animation and mode commands.

### 21. WebSocket updates — **Implemented**

The `/ws` endpoint broadcasts assistant states, voice updates, Morse updates, mode updates, hardware updates, and conversation messages.

## System Architecture

### High-level architecture

```mermaid
flowchart LR
    User["Keyboard / Browser / Microphone"] --> Dashboard["FastAPI Dashboard"]
    User --> Mic["Windows Microphone"]
    Dashboard -->|"HTTP /api/*"| API["Python API server"]
    Dashboard <-->|"WebSocket /ws"| API
    API --> Serial["Serial bridge"]
    Mic --> Vosk["Vosk recognition"]
    Vosk --> Serial
    Serial --> Ollama["Ollama localhost:11434"]
    Serial --> TTS["pyttsx3 / Windows TTS"]
    Serial --> Memory["memory.json"]
    Serial -->|"115200 baud"| ESP32["ESP32 DOIT"]
    Serial -->|"115200 baud"| UNO["UNO R4 Minima"]
    ESP32 --> LCD["16x2 I2C LCD"]
    ESP32 --> RGB["RGB status LED"]
    ESP32 --> EButton["Mode / voice button"]
    UNO --> Sensors["HC-SR04 / DHT11 / LDR"]
    UNO --> UButtons["Main / mode buttons"]
    UNO --> Matrix["MAX7219 8x8"]
    UNO --> Buzzer["Buzzer"]
    TTS --> Speakers["Laptop speakers"]
    Serial --> Audio["pygame MP3 output"]
    Audio --> Speakers
```

### AI conversation data flow

```mermaid
sequenceDiagram
    participant U as User
    participant D as Dashboard
    participant B as Python Backend
    participant M as MemoryManager
    participant O as Ollama
    participant T as pyttsx3
    participant E as ESP32
    participant N as UNO

    U->>D: Enter message
    D->>B: POST /api/chat
    B->>M: Extract/save supported facts
    B->>M: Find relevant memories
    B->>E: ANIM:THINKING
    B->>N: ANIM:THINKING
    B->>O: Chat payload with prompt/history/memory
    O-->>B: Generated answer
    B->>B: Append conversation exchange
    B->>E: ANIM:SPEAKING + display text
    B->>N: ANIM:SPEAKING
    B->>T: Queue answer
    T-->>U: Spoken audio
```

### Voice interaction data flow

```mermaid
flowchart TD
    Button["ESP32 short press or dashboard mic button"] --> Lock["Acquire voice session lock"]
    Lock --> Listen["set LISTENING"]
    Listen --> Mic["sounddevice input stream"]
    Mic --> Mono["Convert 1/2 channels to mono"]
    Mono --> Vosk["Vosk recognizer"]
    Vosk -->|"partial"| WS["WebSocket voice_update"]
    Vosk -->|"final / silence / timeout"| Text["Recognized text"]
    Text --> Mem["Save supported memory facts"]
    Text --> AI["Ollama / nova-phi3"]
    AI --> State["SPEAKING state"]
    State --> TTS["pyttsx3 worker"]
    TTS --> Speakers["Laptop speakers"]
```

### Telemetry data flow

```mermaid
sequenceDiagram
    participant U as UNO firmware
    participant C as UnoController
    participant B as Python backend
    participant H as HugDetector
    participant W as WebSocket

    U->>C: JSON telemetry every 500 ms
    C->>C: Decode/cache telemetry
    C->>B: Telemetry callback
    B->>W: hardware_update
    B->>H: Validity + distance + DHT + LDR
    H-->>B: Entering sensor or no event
    B->>U: NO_HUG / LOVE_HUG (if eligible)
```

### Mode synchronization flow

```mermaid
flowchart LR
    ESP["ESP32 released-button duration"] --> MM["ModeManager"]
    UNO["UNO button event"] --> MM
    MM -->|"selection|mode|cancel"| Sync["Mode synchronization"]
    Sync --> E["ESP32 MODE/RGB commands"]
    Sync --> U["UNO MODE/ANIM commands"]
    Sync --> Audio["Audio policy"]
    Sync --> Game["SquidGame"]
    Sync --> Morse["MorseDecoder"]
    Sync --> WS["mode_update / morse_update"]
```

## Hardware Overview

### A. ESP32 DOIT DevKit V1

The firmware targets `espressif32` / `esp32doit-devkit-v1` in PlatformIO with the Arduino framework. `monitor_speed` is 115200.

Relevant electrical characteristics:

- ESP32 GPIO logic is **3.3V**, and pins are not 5V tolerant.
- SDA/SCL must not have a 5V pull-up network.
- The firmware opens `Serial` at 115200 baud.
- The I2C LCD is initialized at address `0x27`.
- GPIO 18 uses `INPUT_PULLUP`, so the external button should connect GPIO 18 to ground.
- RGB output pins use `analogWrite`, and are active-high in the source behavior.

### B. Arduino UNO R4 Minima

The firmware targets `renesas-ra` / `uno_r4_minima` in PlatformIO with the Arduino framework. `monitor_speed` is 115200.

It uses:

- DHT sensor library for DHT11.
- LedControl for a single MAX7219 matrix.
- Internal pull-ups on D2/D3.
- `tone()` for the buzzer.
- A 45 ms button debounce.
- A 500 ms telemetry interval.
- A 2-second DHT polling interval.
- A 25 ms ultrasonic timeout in `pulseIn`.

## Complete Hardware Connections

### ESP32 connection table

| Component / signal | ESP32 connection | Firmware behavior |
|---|---:|---|
| LCD SDA | GPIO 21 | `Wire.begin(21, 22)` |
| LCD SCL | GPIO 22 | 16x2 I2C LCD |
| LCD address | `0x27` | LiquidCrystal_I2C constructor |
| LCD supply | Confirm compatible supply | Existing guide describes 5V supply and 3.3V I2C compatibility |
| LCD ground | GND | Common ground |
| Activation/mode button | GPIO 18 | Internal pull-up; switch to GND |
| RGB red | GPIO 25 | Through current-limiting resistor |
| RGB green | GPIO 26 | Through current-limiting resistor |
| RGB blue | GPIO 27 | Through current-limiting resistor |
| Serial TX/RX | USB | 115200 baud |

Button behavior:

- Press and release: firmware reports elapsed milliseconds as `BUTTON:<duration>`.
- Debounce delay: 50 ms.
- Short press: under 2 seconds.
- Long press: 2 seconds or more.
- Short press in SELENA mode: starts voice input.
- Long press: starts mode selection.
- During selection, short presses cycle modes and a long press confirms.

LCD/mode synchronization:

- `MODE:SELENA` restores normal LCD state.
- `MODE:SELECT:<mode>` shows the selection.
- `MODE:ACTIVE:<mode>` shows the active mode.
- `MODE:TEXT:<text>` shows text while mode display is active.
- `ANIM:<state>` changes LCD state animation.
- `LEVEL:<0..255>` updates the speaking visualization.
- `RGB:<AUTO|RED|GREEN|BLUE|PURPLE|ORANGE>` changes RGB behavior.
- `DISPLAY:<text>` scrolls text for up to 80 transmitted characters.

### UNO R4 connection table

| Component | UNO R4 pin | Firmware behavior |
|---|---:|---|
| Ultrasonic sensor 1 TRIG | D9 | Pulse for 10 microseconds |
| Ultrasonic sensor 1 ECHO | D10 | `pulseIn(HIGH, 25000)` |
| Ultrasonic sensor 2 TRIG | D7 | Pulse for 10 microseconds |
| Ultrasonic sensor 2 ECHO | D8 | `pulseIn(HIGH, 25000)` |
| DHT11 data | D4 | Updated every 2 seconds |
| LDR analog output | A0 | 0-1023 analog reading |
| MAX7219 DIN | D11 | LedControl data |
| MAX7219 CS / LOAD | D12 | LedControl chip select |
| MAX7219 CLK | D13 | LedControl clock |
| Buzzer | D5 | `tone()` feedback |
| Main button | D2 | Internal pull-up; to GND |
| Mode button | D3 | Internal pull-up; to GND |
| Serial TX/RX | USB | 115200 baud |

Sensor and display intervals:

| Item | Interval |
|---|---:|
| Button debounce | 45 ms |
| UNO telemetry | 500 ms |
| DHT11 read | 2000 ms |
| Ultrasonic read | During 500 ms telemetry cycle |
| Ultrasonic pulse timeout | 25,000 microseconds |
| Matrix frame update | ~20 ms |

Each ultrasonic pair has a 60 ms delay between sensor readings to reduce cross-talk. Invalid readings and values below 2 cm or above 400 cm become `null` plus `*_valid=false`.

### UNO serial protocol

Incoming animation commands:

```text
ANIM:<name>
MODE:<SELENA|MORSE|REMOTE>
STOP
NONE
```

Legacy single-character animation commands `i`, `s`, `t`, `l`, `p`, and `a` are also recognized.

Outgoing message examples:

```json
{"type":"status","status":"ready","device":"cyberdeck_uno"}
{"type":"telemetry","ultrasonic_1_cm":20.4,"ultrasonic_2_cm":null,"temperature_c":26.1,"humidity_percent":55.0,"light_level":410,"ultrasonic_1_valid":true,"ultrasonic_2_valid":false,"dht_valid":true}
{"type":"event","event":"button","button":"main","pressed":true,"animation_applied":true}
{"type":"ack","command":"ANIM","animation":"RED_LIGHT","status":"started"}
{"type":"error","command":"ANIM","message":"unknown animation"}
```

### Voltage and power warnings

- **ESP32 pins are 3.3V logic and are not 5V tolerant.** Do not place 5V signals directly on ESP32 GPIO.
- **LCD I2C pull-ups are critical.** A 5V pull-up or incompatible backpack can damage the ESP32; use 3.3V pull-ups or an I2C level shifter.
- **Use current-limiting resistors** for each RGB LED channel.
- **HC-SR04 modules may use 5V power.** Confirm the exact module’s echo-voltage specification; use appropriate level shifting if the echo signal is 5V.
- **UNO R4 and ESP32 share USB and hardware grounds where peripherals are interconnected.** Use a common ground reference.
- DHT11 should be powered according to its datasheet/module breakout; do not assume a bare sensor’s 5V and logic behavior.
- Verify a matrix module’s 5V and logic requirements before wiring D11/D12/D13. The source contains no dedicated level-shifter wiring.
- Disconnect USB and external power before wiring or changing components.

## Software Architecture

### Core modules

| Module | Responsibility |
|---|---|
| `serial_bridge.py` | Application entry point, assistant state, Ollama, Vosk, TTS, serial setup, mode arbitration, Hug Detection, console commands |
| `api_server.py` | FastAPI routes, static dashboard, WebSocket, API/WebSocket broadcast |
| `uno_controller.py` | UNO connection, reader/reconnect threads, JSON parsing, animation and mode writes |
| `esp32_protocol.py` | ESP32 text-command formatting and button-duration parsing |
| `serial_bridge.py` and `ESP32SerialWriter` | Serialized ESP32 write helper and mode/assistant commands |
| `memory_manager.py` | Local memory schema, extraction, persistence, backups, and searching |
| `mode_manager.py` | Mode menu, hidden Squid activation, ESP32 hold durations, UNO Morse/game routing |
| `morse_code.py` | Dot/dash grouping and letter/word gaps |
| `squid_game.py` | Intro, red/green rounds, elimination, survival, and cancellation state |
| `music_player.py` | Pygame MP3 playback and speech/mode audio coordination |
| `hug_detection.py` | Sensor range state, cooldown, and Hug response resolution |
| `tts_worker.py` | Serialized pyttsx3 playback in a background thread |
| `voice_capture.py` | Sounddevice capture settings and mono conversion |
| `speech_visualizer.py` | Speech level calculation sent to ESP32 |
| `button_events.py` | Event/lock helpers for UNO and ESP32 button interactions |

### Backend startup

The `serial_bridge.py` process:

1. Creates persistent memory manager and UNO controller.
2. Creates mode, Squid, Morse, Hug, TTS, music, and speech state.
3. Starts UNO connection/reconnect logic.
4. Starts mode maintenance every 100 ms.
5. Opens ESP32 serial with reconnection every 3 seconds.
6. Starts ESP32, UNO, and button worker threads.
7. Starts an interactive terminal loop or the FastAPI server when `--api` is supplied.

The terminal loop remains alive in normal execution. The API launcher starts `serial_bridge.py --api`, then `api_server.run_api_server()` serves on 127.0.0.1 port 8000.

## Operating Modes

Mode state is owned by `ModeManager`. The four modes are `SELENA`, `SQUID_GAME`, `MORSE_CODE`, and `MUSIC`.

### Normal SELENA mode — **Implemented**

- Text chat through dashboard or terminal.
- Voice activation through the ESP32 short press or dashboard microphone.
- ESP32 and UNO synchronize idle/listening/thinking/speaking/sleep/surprise states.
- Hug Detection operates while SELENA is idle and normal mode owns hardware.
- Main and mode UNO presses can trigger the matrix surprise state when idle.
- The main UNO press toggles the idle base between the SELENA face and radar scan.
- Mode/voice interactions respect `voice_session_lock`.

### ESP32 mode selection

1. Hold the ESP32 button for at least 2 seconds.
2. Backend changes the UNO input mode to `REMOTE`.
3. Short presses cycle `SELENA → SQUID_GAME → MORSE_CODE → MUSIC`.
4. Hold 2 seconds to confirm.
5. A mode change disables the previous mode where applicable.

The LCD shows `SELECT MODE`, then `MODE ACTIVE`. The RGB may show red for Squid, purple for Morse, blue for Music, and auto/idle colors for SELENA.

### Squid Game mode — **Implemented**

**Direct activation:** select `SQUID_GAME` from the ESP32 menu.

**Hidden activation:** press the UNO main button three times within 5 seconds, then press the UNO mode button within 2 seconds.

Sequence:

1. Stop current mode music.
2. Show `DOLL_STARE` for 3 seconds; ESP32 RGB is red.
3. Enter round 1.
4. Green: 5 seconds, `GREEN_LIGHT`, green RGB, MP3 plays in a loop.
5. Red: 3 seconds, `RED_LIGHT`, red RGB, MP3 pauses.
6. Repeat for five rounds.
7. If the UNO main button is pressed during red, animation becomes `ELIMINATED`, RGB stays red, and audio stops.
8. If all five rounds finish, animation becomes `SURVIVAL`, RGB becomes green, and audio stops.

Pressing the UNO mode button cancels the game and restores normal SELENA mode. Moving to another mode also cancels and stops game music.

### Morse Code mode — **Implemented**

- UNO D2 = dot.
- UNO D3 = dash.
- 1 second of inactivity commits a letter.
- 3 seconds of inactivity commits the complete word.
- Unknown Morse sequences commit `?`.
- The ESP32 LCD receives letter and word text.
- Letter events create `morse_update` WebSocket messages.
- When a word commits, SELENA speaks it and publishes a Morse assistant conversation message.
- Local UNO surprise/toggle effects are suppressed in Morse input mode.

### Music mode — **Implemented**

- Entering MUSIC starts `assets/squid game assets/Red_light green light.mp3` once.
- The track does not loop in Music mode.
- Switching to any non-MUSIC mode stops music.
- TTS pauses or resumes audio according to `AudioCoordinator`.

## Dashboard

The dashboard is `ui/code.html`, served at `/` and also mounted under `/ui`. It uses Tailwind CDN, Google Fonts, Material Symbols, JavaScript WebSockets, Canvas effects, chat controls, voice controls, telemetry cards, memory operations, and mode/state displays.

Because the HTML loads Tailwind and Google Material/Google Fonts externally, first-load styling and icons may depend on network access even though the backend and AI are local. The dashboard also references external avatar assets in the HTML; local availability must be considered a UI asset limitation.

## Technology Stack

### 1. Programming languages

- **Python 3.13:** backend, API, AI bridge, speech, memory, and serial coordination.
- **C++ / Arduino:** ESP32 and UNO R4 firmware.
- **HTML, CSS, JavaScript:** dashboard.

### 2. AI and machine learning

- **Ollama:** local model runtime and HTTP chat API.
- **Phi-3 Mini:** base language model.
- **`nova-phi3`:** local project-created Ollama model name.
- **Vosk `vosk-model-small-en-us-0.15`:** local speech recognition model.

### 3. Backend frameworks

- **FastAPI:** API and WebSocket server.
- **Uvicorn:** ASGI server used in `api_server.py`.
- **Pydantic:** request-body validation.
- **Python `threading` / `asyncio`:** serial workers, TTS, mode maintenance, reconnect loops, and WebSocket broadcasts.

### 4. Speech technologies

- **Vosk:** local speech-to-text.
- **Sounddevice:** microphone capture.
- **NumPy:** mono conversion and RMS audio levels.
- **pyttsx3:** Windows text-to-speech.
- **pywin32:** COM support for Windows TTS initialization.
- **Pygame:** MP3 playback.

### 5. Frontend technologies

- **HTML5 and CSS.**
- **Vanilla JavaScript.**
- **Fetch API.**
- **Browser WebSocket API.**
- **Tailwind CDN** and Google Fonts/Material Symbols.
- **Canvas 2D effects.**

### 6. Embedded systems

- **ESP32 Arduino framework.**
- **UNO R4 Renesas RA Arduino framework.**
- **LiquidCrystal_I2C:** ESP32 16x2 LCD.
- **DHT sensor library:** UNO DHT11.
- **Adafruit Unified Sensor:** dependency pulled by DHT stack.
- **LedControl:** UNO MAX7219 matrix.
- **PySerial:** Python serial communication.

### 7. Communication protocols

- **USB serial/UART**, 115200 baud for both boards.
- **I2C** for the LCD.
- **HTTP/JSON** for REST.
- **WebSocket** for live browser updates.
- **Local HTTP** from Python to Ollama.

### 8. Development tools

- **PlatformIO IDE/CLI** for board builds/uploads.
- **Visual Studio Code** is recommended in existing documentation.
- **Windows PowerShell** launcher.
- **Edge or Chrome** app-window launcher.

### 9. Testing tools

- **Python `unittest`** test modules.
- **Mocks and temporary files** for serial, memory, API, and controller behavior.
- No dedicated frontend test runner or browser automation suite is present in the source tree.

### 10. Operating system and runtime

- **Windows 11** is the documented target.
- **Python 3.13** is the documented interpreter.
- **Ollama for Windows** provides local model inference.

Package versions are not pinned in `requirements.txt`, so reproducibility is subject to package indexes and future dependency releases.

## Project Directory Structure

```text
cyberdeck/
├── .env.example                 # Documented default COM ports and Hug settings
├── .gitignore                   # Ignores environments, models, logs, memory, build data
├── LICENSE                      # MIT License
├── Modelfile                    # Ollama nova-phi3 definition
├── platformio.ini               # ESP32 and UNO R4 build environments
├── requirements.txt             # Python dependencies
├── launch_cyberdeck.bat         # Windows launcher entry point
├── launch_cyberdeck.ps1         # Backend launcher and browser app launcher
├── assets/
│   ├── cyberdeck animation/     # Alternate UNO animation source
│   ├── horror animation/        # Horror animation and UNO reference code
│   ├── selena_animations/       # Selena matrix source variants
│   ├── squidgame_ref/           # Squid Game reference animation source
│   ├── squid game assets/       # MP3 and image assets
│   ├── hardware_setup1.jpg      # Existing hardware image
│   └── ui.png                   # Existing UI image
├── docs/
│   ├── HARDWARE.md              # Hardware and safety summary
│   ├── INSTALLATION.md          # Existing Windows setup guide
│   └── uno_main_nova_backup.cpp # Archived UNO source
├── include/                     # PlatformIO placeholder
├── lib/                         # PlatformIO placeholder
├── logs/                        # Runtime launcher/backend logs
├── python/
│   ├── api_server.py
│   ├── serial_bridge.py
│   ├── uno_controller.py
│   ├── esp32_protocol.py
│   ├── mode_manager.py
│   ├── morse_code.py
│   ├── squid_game.py
│   ├── music_player.py
│   ├── memory_manager.py
│   ├── hug_detection.py
│   ├── tts_worker.py
│   ├── voice_capture.py
│   ├── speech_visualizer.py
│   ├── button_events.py
│   ├── test_*.py                # Automated unittest modules
│   └── vosk-model-small-en-us-0.15/
│       └── vosk-model-small-en-us-0.15/ # Downloaded Vosk model
├── src/
│   ├── main.cpp                 # Active ESP32 firmware
│   ├── uno_main.cpp             # Active UNO R4 firmware
│   ├── matrix_animations.cpp
│   └── matrix_animations.h
├── ui/
│   ├── code.html                # Active SELENA dashboard
│   └── assets/selena-avatar.png
├── updated dashoard ui/         # Alternate dashboard draft
├── stitch_interactive_3d_assistant_ui/
│   └── code.html
└── test/                         # PlatformIO placeholder
```

No `tests/` Python directory is present; the active automated tests are in `python/test_*.py`.

## Installation Prerequisites

- Fresh Windows 11 or compatible Windows computer.
- Python 3.13.
- Git.
- Ollama for Windows.
- Microsoft Edge or Chrome for app-window launch.
- Visual Studio Code with PlatformIO IDE, or PlatformIO CLI.
- A working microphone and speaker.
- Two available USB data ports/cables.
- ESP32 DOIT DevKit V1.
- Arduino UNO R4 Minima.
- Installed or assembled hardware described above.

No exact platform package versions are pinned in this repository.

## Fresh Windows Installation

### 1. Install Git

Install Git for Windows and verify:

```powershell
git --version
```

Clone the repository only if the project is not already downloaded:

```powershell
git clone <repository-url>
cd cyberdeck
```

The repository URL is not stored in the inspected project files. Verify it from the project’s source host.

### 2. Install Python 3.13

Use the official Python 3.13 installer and enable **Add python.exe to PATH**.

```powershell
py -3.13 --version
```

### 3. Create a virtual environment

From the project root:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, use Command Prompt activation:

```bat
.venv\Scripts\activate.bat
```

Do not change the execution policy for untrusted scripts; the project launcher itself uses `-ExecutionPolicy Bypass`.

### 4. Install Ollama

Install Ollama for Windows, open a new terminal, and verify:

```powershell
ollama --version
```

Download Phi-3 Mini and create the project model:

```powershell
ollama pull phi3:mini
ollama create nova-phi3 -f .\Modelfile
ollama list
```

Do not change the model name unless you also change `MODEL = "nova-phi3"` in `serial_bridge.py`.

### 5. Download Vosk

Download `vosk-model-small-en-us-0.15` and place it at:

```text
python\vosk-model-small-en-us-0.15\vosk-model-small-en-us-0.15\
```

The code does not download or extract this model. It loads `python/vosk-model-small-en-us-0.15/vosk-model-small-en-us-0.15` lazily on the first voice request.

### 6. Configure microphones and audio

- Confirm the input device name contains `Microphone Array`.
- To use another device name, update `MIC_NAME` in `serial_bridge.py`; no environment override exists.
- Confirm Windows speakers/headphones are available.
- Confirm Microsoft Zira Desktop is selected automatically or accept the Windows default fallback.
- The Pygame MP3 output uses the Windows audio mixer.

### 7. Configure COM ports

Open Windows Device Manager → **Ports (COM & LPT)** and identify the ESP32 and UNO ports.

Set them for the current PowerShell session:

```powershell
$env:NOVA_ESP32_PORT = "COM9"
$env:CYBERDECK_UNO_PORT = "COM10"
```

Replace the values. Existing `.env.example` defaults are:

```text
NOVA_ESP32_PORT=COM9
CYBERDECK_UNO_PORT=COM10
CYBERDECK_HUG_THRESHOLD_CM=20
CYBERDECK_HUG_COOLDOWN_SECONDS=3
```

`.env` files are not loaded automatically. The Hug variables are read directly from process environment variables.

### 8. Install PlatformIO

For VS Code:

1. Install the PlatformIO IDE extension.
2. Open `C:\Users\Hp\cyberdeck` as the project folder.
3. Use PlatformIO → Build / Upload for each environment.

For CLI:

```powershell
python -m pip install platformio
pio --version
```

## Firmware Upload

`platformio.ini` defines:

- `esp32doit-devkit-v1`
- `uno_r4_minima`

Build both:

```powershell
pio run -e esp32doit-devkit-v1
pio run -e uno_r4_minima
```

Upload ESP32:

```powershell
pio run -e esp32doit-devkit-v1 -t upload
```

Upload UNO R4:

```powershell
pio run -e uno_r4_minima -t upload
```

Upload one board at a time. If PlatformIO cannot identify a port, select the correct COM port with `--upload-port COMx` or the IDE upload-port selector. The project has no firmware auto-uploader.

Close Arduino/PlatformIO serial monitors before upload and while the Python backend is running.

## Launching SELENA

From the project root:

```powershell
.\launch_cyberdeck.bat
```

The PowerShell launcher:

- Creates `logs/`.
- Detects an existing dashboard on port 8000.
- Starts `python\serial_bridge.py --api` in a hidden window.
- Redirects output to `logs/cyberdeck-backend.log`.
- Redirects errors to `logs/cyberdeck-backend-error.log`.
- Opens the dashboard in Edge or Chrome app mode.

Direct backend startup:

```powershell
cd python
python serial_bridge.py --api
```

Open:

```text
http://127.0.0.1:8000/
```

Status:

```text
http://127.0.0.1:8000/api/status
```

## Using SELENA

### Dashboard

- Use chat to send a text prompt.
- Use the voice control to capture a Vosk transcription.
- Use search to filter conversation entries.
- Use memory controls to view/add/delete saved data.
- Watch ESP32, UNO, Ollama, and mode status.
- Refresh UNO sensor status manually.

### Terminal

The terminal supports:

```text
/listen
/memory
/memory CATEGORY
/memory search TEXT
/memory stats
/memory export
/remember TEXT
/forget TEXT
/forget
/clear
/uno status
/uno sensors
exit
```

### Physical controls

- Short ESP32 press: voice input in SELENA mode.
- ESP32 two-second hold: enter or confirm mode selection.
- UNO D2: main button, dot in Morse, game elimination trigger during red.
- UNO D3: mode button, dash in Morse, hidden Squid confirmation, Squid cancel.

## API and Communication Protocols

### HTTP API

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/` | Serves `ui/code.html` |
| `GET` | `/api/status` | Assistant, mode, model, ESP32, UNO, Ollama, and exchange status |
| `POST` | `/api/chat` | Send text chat |
| `POST` | `/api/voice/listen` | Capture and process one voice interaction |
| `GET` | `/api/memory` | List memories and memory statistics |
| `POST` | `/api/memory` | Add a memory |
| `DELETE` | `/api/memory` | Delete matching memories |
| `GET` | `/api/hardware/status` | ESP32 and UNO status |
| `GET` | `/api/uno/distance` | Primary ultrasonic distance |
| `GET` | `/api/uno/sensors` | Latest complete UNO telemetry/event |
| `POST` | `/api/command` | Limited command interface |

`POST /api/chat` body:

```json
{"message":"Hello SELENA"}
```

`POST /api/memory` body:

```json
{"text":"My favourite colour is purple"}
```

`DELETE /api/memory` body:

```json
{"target":"colour"}
```

`POST /api/command` body:

```json
{"command":"/clear"}
```

Supported command values are `/clear`, `/listen`, `/memory search <text>`, and `/memory stats`.

### WebSocket

Connect to:

```text
ws://127.0.0.1:8000/ws
```

Initial message:

```json
{
  "type":"state_update",
  "state":"IDLE",
  "message":"Hi, I'm SELENA. What can I help you with?",
  "timestamp":"2026-12-09T00:00:00+00:00",
  "model":"nova-phi3",
  "mode":{"mode":"SELENA","selecting":false,"selected_mode":"SELENA"}
}
```

Other implemented message types:

- `state_update`
- `mode_update`
- `hardware_update`
- `voice_update`
- `morse_update`
- `conversation_message`

Example:

```json
{"type":"voice_update","status":"interim","text":"hello","timestamp":"2026-12-09T00:00:00+00:00"}
```

The server accepts WebSocket connections and broadcasts payloads; it does not implement a text command protocol over the socket itself.

### ESP32 serial commands

```text
ANIM:IDLE
ANIM:LISTENING
ANIM:THINKING
ANIM:TRANSCRIBING
ANIM:SPEAKING
MODE:SELENA
MODE:SELECT:MORSE_CODE
MODE:ACTIVE:SQUID_GAME
MODE:TEXT:HELLO
RGB:AUTO
RGB:RED
RGB:GREEN
RGB:BLUE
RGB:PURPLE
RGB:ORANGE
DISPLAY:<text>
LEVEL:<0..255>
```

The ESP32 sends `BUTTON:<duration_ms>` after release and ack/error lines such as `ACK:MODE`, `ACK:RGB`, `ACK:DISPLAY`, `ERR:MODE`, and `ERR:RGB`.

### UNO serial commands

```text
ANIM:IDLE
ANIM:THINKING
ANIM:RED_LIGHT
MODE:SELENA
MODE:MORSE
MODE:REMOTE
```

UNO acknowledgment and telemetry formats are JSON and are newline-terminated.

## Testing

### Automated tests

Run the unit suite from the project root:

```powershell
python -m unittest discover -s python -p "test_*.py"
```

The source contains 115 automated tests covering, at least:

- API routes and payload behavior.
- ESP32 protocol parsing.
- UNO controller and reconnect behavior.
- Hug Detection.
- Memory extraction, persistence, migration, and deletion.
- Mode manager.
- Morse decoding.
- Music coordinator.
- Squid Game phases.
- Assistant state synchronization.
- Voice capture helpers.
- Speech visualization.

The suite can be run without external hardware by using mocks and temporary files. A test run in this workspace completed with **115 tests passing**.

### Firmware build

```powershell
pio run -e esp32doit-devkit-v1
pio run -e uno_r4_minima
```

PlatformIO CLI was not installed or available in the active shell used during verification. The existing `.pio/build` directories show prior builds for both environments, but a fresh build could not be rerun by the verification command until PlatformIO is installed or the VS Code extension CLI is available.

### API test

After launch:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/status
```

Send a chat request:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat `
  -ContentType "application/json" `
  -Body '{"message":"Hello SELENA"}'
```

### Serial connection checks

- Open Device Manager and confirm both ports exist.
- Close serial monitors.
- Set `NOVA_ESP32_PORT` and `CYBERDECK_UNO_PORT`.
- Start the backend.
- Check `/api/hardware/status`.
- Check UNO `/api/uno/sensors`.
- Confirm `CYBERDECK READY` appears in ESP32 reader logs.
- Confirm UNO `{"type":"status","status":"ready"...}` is received.

### AI model check

```powershell
ollama list
ollama run nova-phi3 "Hello"
```

### Microphone check

```powershell
python -c "import sounddevice as sd; print(sd.query_devices())"
```

Confirm an input device name contains `Microphone Array`.

### Sensor and matrix procedures

- Bring an object within 20 cm of the ultrasonic sensors and confirm valid readings.
- Move the object outside range and verify the sensor becomes eligible after a cooldown.
- Vary DHT temperature/humidity and LDR illumination.
- Press D2 and D3 and watch JSON events or the dashboard hardware panel.
- Confirm matrix boot, idle, listening, thinking, speaking, surprise, and mode animation.
- Verify buzzer tones: main 1500 Hz for 80 ms, mode 2000 Hz for 100 ms.

### Physical testing status

**Verified in source/test automation:** protocol helpers, memory, mode logic, Morse, game, UNO controller, API payloads, TTS worker behavior in mock tests, and 115 unit tests.

**Requires physical confirmation:** exact LCD visibility/address, RGB resistor/current values, sensor voltage compatibility, DHT accuracy, LDR range, ultrasonic cross-talk, matrix wiring, buzzer audibility, microphone matching, pyttsx3 voice availability, Ollama speed, COM port assignment, and full dashboard visuals.

## Troubleshooting

### Port is already in use

Close PlatformIO/Arduino Serial Monitor and any terminal process using either board. Restart the backend after the COM ports are released.

### Wrong COM port

Use Device Manager and set environment variables in the same PowerShell process that launches the backend.

### Backend starts but hardware is disconnected

- Check 115200 baud.
- Confirm the firmware environment was uploaded.
- Confirm USB data cables.
- Confirm board power.
- Check for duplicate COM assignments.
- The UNO reconnects every 3 seconds by default.
- The ESP32 reconnects every 3 seconds.

### No voice input

- Confirm the Vosk model exists in the nested directory.
- Confirm the microphone name contains `Microphone Array`.
- Use `sounddevice.query_devices()` to inspect input devices.
- Confirm microphone permissions and default recording state.
- Check `logs/cyberdeck-backend-error.log`.

### No AI response

- Confirm Ollama is running:

```powershell
ollama list
```

- Confirm `nova-phi3` exists.
- Confirm `localhost:11434` is reachable.
- The AI API call has a 180-second timeout.

### No TTS

- Confirm Windows audio output.
- Confirm `pyttsx3`, `pywin32`, and Sounddevice dependencies.
- The worker falls back to the Windows default voice if Zira is unavailable.

### LCD blank or incorrect text

- Verify I2C address `0x27`.
- Verify SDA GPIO 21 and SCL GPIO 22.
- Verify supply and 3.3V-compatible I2C pull-ups.
- Verify LCD/gpio common ground.

### UNO telemetry missing

- Verify sensor pins and power.
- Verify D11/D12/D13 matrix wiring.
- Confirm D4 DHT11 data.
- Confirm D2/D3 are wired to ground for presses.
- Check for malformed incoming/outgoing serial lines.

### Dashboard unavailable

- Confirm port 8000 is not occupied by another application.
- Check `logs/cyberdeck-backend.log`.
- Open `/api/status`.
- Close stale backend processes.
- The launcher refuses to open a dashboard if an unrelated server only occupies port 8000.

### Hug Detection not triggering

- Confirm mode is SELENA and hardware mode owns assistant animations.
- Confirm the corresponding ultrasonic sensor reports validity `true`.
- Confirm a stable reading is below `CYBERDECK_HUG_THRESHOLD_CM`.
- Confirm no voice/TTS interaction is active.
- Wait for `CYBERDECK_HUG_COOLDOWN_SECONDS`.
- Note that the sensor must leave the range before it can be considered entering again.

### Pygame MP3 error

- Confirm the MP3 exists at `assets\squid game assets\Red_light green light.mp3`.
- Confirm Pygame is installed.
- Confirm an audio mixer is available.

## Privacy and Security

### Local data

- Chat conversation history is kept in Python memory and is limited to 10 entries.
- Persistent memories are stored in `python/memory.json`, which is excluded by `.gitignore`.
- Backups, exports, logs, and temporary memory files are local to the project machine.
- Memory extraction rejects sensitive patterns but should not be considered a full secrets detector.

### Local network

- FastAPI binds to `127.0.0.1` by default in the launcher/API server.
- CORS allows all origins, although the server is loopback-bound.
- WebSocket updates are local unless the binding or network configuration is changed.

### External dependencies

- Ollama and Vosk models are initially downloaded.
- The dashboard loads external Tailwind and font resources.
- No direct cloud-AI chat integration is present.
- Model prompts and memory are sent to local Ollama only.

Do not expose the API or COM-port host process to an untrusted network without authentication and transport controls.

## Roadmap

### Implemented or confirmed

- Local text and voice assistant.
- Ollama Phi-3 Mini model.
- Persistent memory.
- ESP32 LCD/RGB feedback.
- UNO sensor and matrix feedback.
- Hug proximity detection.
- Morse mode.
- Squid Game mode.
- Music mode.
- FastAPI/dashboard/WebSocket integration.

### Future possibilities

- Voice reliability across arbitrary Windows devices.
- Wake-word listening and microphone selection configuration.
- Customizable assistant voice profiles.
- Avatar and memory personalization settings.
- Additional modes and reusable matrix animation definitions.
- Hardware-safe wiring boards and 5V/3.3V level shifting.
- Better reconnect/error reporting in the dashboard.
- Browser tests and API integration tests.
- Optional remote-dashboard authentication.
- Camera, touch, and environmental integrations.
- Optional cloud providers, clearly separated from local mode.

These items are ideas or reliability improvements, not completed features.

## Credits

- Project: **SELENA / CYBERDECK**
- Base repository identity: MIT license, copyright 2026 Arcos.
- Hardware platforms: Espressif ESP32 and Arduino UNO R4.
- AI runtime: Ollama and Phi-3 Mini.
- Speech recognition: Vosk.
- Speech synthesis: pyttsx3.
- Matrix and sensor libraries: LedControl, DHT sensor library, Adafruit Unified Sensor.
- Dashboard framework assets: Tailwind CDN and Google Fonts/Material Symbols.

The project contains archive and alternate assets with names derived from the original NOVA and reference implementations. SELENA is the active project identity in the current dashboard and backend.

## License

SELENA CYBERDECK is released under the MIT License. See [LICENSE](LICENSE).
