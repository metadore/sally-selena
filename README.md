<div align="center">

<img src="assets/svg/banner.svg" alt="SELENA Cyberdeck banner" width="100%">

<br>

**SELENA is a laptop-hosted, local-AI cyberdeck with conversation, voice, persistent memory, a web dashboard, two USB microcontrollers, sensors, an LCD, an RGB light, an animated LED-matrix face, and several playful physical modes.**

<br>

![Python](https://img.shields.io/badge/Python-3.13-7C3AED?style=for-the-badge&logo=python&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-nova--phi3-A78BFA?style=for-the-badge)
![ESP32](https://img.shields.io/badge/ESP32-DOIT_V1-3B82F6?style=for-the-badge)
![UNO R4](https://img.shields.io/badge/Arduino-UNO_R4_Minima-60A5FA?style=for-the-badge)
![Windows](https://img.shields.io/badge/Windows-11-C4B5FD?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-F0ABFC?style=for-the-badge)

<br>

[About](#about) · [Story](#story) · [Features](#features) · [Architecture](#architecture) · [Hardware](#hardware) · [Modes](#modes) · [Gallery](#gallery) · [Demo](#demo) · [Install](#install) · [API](#api) · [Testing](#testing) · [Help](#trouble) · [Roadmap](#roadmap)

<br>

<img src="assets/svg/plushies.svg" alt="Cute plushie bunny, moon and star" width="640">

</div>

> **Documentation status:** this README describes the SELENA implementation as of December 2026. Features are labelled by status. Hardware-dependent behaviour is not claimed as physically tested unless the source code or an existing test suite establishes it.

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="about"></a>
<img src="assets/svg/h-about.svg" alt="About SELENA" height="48">

SELENA is not a browser-only chatbot and not a single-board gadget. She is a **two-controller, laptop-coordinated personal assistant**.

| Part | What it does |
|---|---|
| 🐍 **Python** | Runs the assistant, Ollama client, Vosk voice recognizer, text-to-speech, memory, HTTP API, WebSocket server, mode logic and serial coordination |
| 💜 **ESP32 DOIT DevKit V1** | Drives the I2C LCD, status colours, display text and boot sequence. Also the physical mode-selector and voice button |
| 💙 **Arduino UNO R4 Minima** | Reads ultrasonic sensors, DHT11 and light level. Debounces two buttons, drives the MAX7219 8x8 matrix and sounds a buzzer |
| 🌙 **FastAPI** | Hosts the dashboard plus the JSON and WebSocket interface at `127.0.0.1:8000` |
| 🧠 **Ollama** | Local inference with `nova-phi3`, built from Phi-3 Mini through the project Modelfile |

The ESP32 and UNO do **not** talk to each other. Each is attached to the laptop through its own USB serial port, and the Python backend is the central arbiter for mode changes, assistant state, telemetry and animation commands.

<details>
<summary><b>Status legend</b></summary>

- **Implemented**: present and exercised by source code or automated tests.
- **Hardware-dependent**: implemented in source, but final behaviour depends on wiring and physical hardware.
- **Partial**: implementation exists with environment or integration limits.
- **Experimental**: a working concept whose reliability is not established across hardware combinations.
- **Planned**: proposed only; no implementation claim.

</details>

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="story"></a>
<img src="assets/svg/h-story.svg" alt="Her story" height="48">

Imagine a desk where a voice assistant is more than a rectangular chat window. SELENA began with one question: **what if the assistant had a room presence?**

She looks idle, listens, thinks and speaks, and the desk reacts with her.

| Light | Meaning |
|:---:|---|
| 💙 Blue | Idle, waiting |
| 💚 Green | Listening |
| 🧡 Orange | Thinking or transcribing |
| 💜 Purple | Speaking |

An 8x8 face on the UNO matrix can blink, glance, think, smile or look surprised. Sensors and buttons turn the conversation into a small physical relationship.

1. The chatbot becomes a persistent desktop identity.
2. The desktop becomes a cyberdeck with an LCD and a status light.
3. Physical input matters as much as keyboard input.
4. Local AI becomes private infrastructure controlled by the user.
5. The same assistant can switch from conversation to games, Morse input or music.

<details>
<summary><b>How the implementation evolved</b></summary>

The repository shows a software-to-hardware integration project, but it does not record a dated timeline, so none is invented here.

- The core assistant is a Python process using the Ollama chat API, conversation state and memory.
- Voice input was added with Vosk and a local Windows sound device.
- Speech output was added with `pyttsx3` and Windows voices.
- ESP32 firmware was added for LCD, RGB feedback and mode/voice buttons.
- UNO R4 firmware was added for sensors and the MAX7219 matrix.
- Mode arbitration, Morse decoding, music playback and the Squid Game controller moved into Python so both boards stay independent.
- A FastAPI dashboard and WebSocket layer connected the browser to the same backend.

Legacy names such as `NovaState` and "NOVA" remain in some ESP32-era code and protocol text. The public assistant identity and API name are **SELENA**.

</details>

<details>
<summary><b>Why local AI?</b></summary>

- No chat request is sent to an external inference API by the source code.
- The model is `nova-phi3`, based on `phi3:mini`.
- Voice recognition uses a local Vosk model.
- Memory is stored locally in JSON.
- The HTTP and WebSocket UI is hosted locally.

This makes the core assistant substantially local, but **not fully offline**. Ollama and Vosk models must be downloaded first, and the dashboard loads Tailwind CSS and Google fonts from CDNs.

</details>

<details>
<summary><b>Why two microcontrollers?</b></summary>

- The ESP32 handles the LCD, RGB and mode-selector button.
- The UNO R4 uses Arduino libraries for DHT and matrix control and reads the ultrasonic sensors and buttons.
- Each board can be reset or reconnected independently.
- Python avoids one monolithic firmware protocol for unrelated peripherals.
- The laptop remains the reliable coordination point for AI, Ollama, audio, browser and stateful modes.

</details>

### 💜 Who is SELENA?

Her system prompt makes her warm and natural, friendly and lightly playful, sweet without being childish, intelligent and concise. She understands follow-ups from in-memory history (10 entries, five exchanges), uses saved memories when relevant, does not claim feelings or personal experiences, and does not invent personal information.

She remembers preferences, goals, education, projects, interests, routines, tools and general facts in `python/memory.json`. The memory manager:

- keeps up to 100 memories by default, as categorized records with UUIDs and timestamps
- rejects password, PIN, API-key, secret, token, card, account and login patterns
- supports add, search, category, export, update and delete
- backs up corrupt or structurally invalid memory files

> Personality is represented by behaviour, not sentience. SELENA does not have emotions, consciousness or self-awareness.

**Planned, not implemented:** persistent emotional profiles, autonomous daily behaviour, wake-word training, camera or face recognition, custom voice profiles. Hug Detection uses ultrasonic range and is not a touch or embrace sensor.

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="features"></a>
<img src="assets/svg/h-features.svg" alt="Features" height="48">

| | Feature | Status |
|:---:|---|---|
| 💬 | **Local AI conversation** through the dashboard or terminal, via Ollama and `nova-phi3` (non-streaming) | Implemented |
| 🧠 | **Persistent memory** in `python/memory.json` with backups | Implemented |
| 🎙️ | **Voice recognition** with Vosk. Stops after 1.5 s of silence, 8 s timeout if no speech, 15 s maximum | Implemented, hardware-dependent |
| 🔊 | **Text-to-speech** with `pyttsx3`. Prefers Microsoft Zira Desktop, rate 175. Pauses Squid and Music audio while speaking | Implemented, hardware-dependent |
| 🪟 | **SELENA dashboard**: chat, voice, memory, telemetry, mode and state | Implemented |
| 📡 | **Real-time telemetry**: UNO sends JSON every 500 ms | Implemented |
| 📟 | **ESP32 LCD**: 16x2 I2C at `0x27`, custom characters, boot progress, scrolling text, animated states | Hardware-dependent |
| 🌈 | **RGB status light** with smooth colour transitions | Hardware-dependent |
| 🔘 | **Buttons**: ESP32 D18 (short or long press), UNO D2 and D3 | Hardware-dependent |
| 🌡️ | **Sensors**: two ultrasonic, DHT11 (about every 2 s) and LDR | Hardware-dependent |
| 🫂 | **Hug Detection**: proximity below 20 cm by default, 3 s cooldown | Experimental |
| 🙂 | **LED matrix faces and animations**, non-blocking at about 20 ms | Implemented, hardware-dependent |
| 🦑 | **Squid Game mode** | Implemented, partly hardware-dependent |
| ⚡ | **Morse Code mode** | Implemented, hardware-dependent |
| 🎵 | **Music mode** | Implemented |
| 🔌 | **USB serial** at 115200 baud for both boards, newline-delimited | Implemented |
| 🛰️ | **WebSocket updates** at `/ws` | Implemented |

<details>
<summary><b>Model and technical details</b></summary>

Ollama requests go to `http://localhost:11434/api/chat` and contain the system prompt, recent conversation and the current message. The Modelfile is:

```text
FROM phi3:mini
PARAMETER num_ctx 2048
PARAMETER num_batch 128
```

**Button details**

- **ESP32 D18:** debounced, hold duration sent after release. Under 2 s is short, 2 s or more is long.
- **UNO D2:** main button. Dot in Morse, elimination trigger during red, hidden sequence input.
- **UNO D3:** mode button. Dash in Morse, hidden sequence confirmation, Squid cancel.

**Hug Detection:** sensor 1 produces `NO_HUG`, sensor 2 produces `LOVE_HUG`. It only runs in normal SELENA hardware mode while SELENA is idle.

**Microphone:** the code looks for an input device whose name contains `Microphone Array`, so a headset or renamed device may not work.

</details>

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="architecture"></a>
<img src="assets/svg/h-architecture.svg" alt="Architecture" height="48">

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#EDE4FF','primaryBorderColor':'#7C3AED','primaryTextColor':'#2E1065','lineColor':'#6366F1','secondaryColor':'#DBEAFE','tertiaryColor':'#FDF4FF'}}}%%
flowchart LR
    User["Keyboard / Browser / Mic"] --> Dashboard["FastAPI Dashboard"]
    Dashboard <-->|"HTTP + WebSocket"| API["Python API server"]
    API --> Serial["Serial bridge"]
    Serial --> Ollama["Ollama localhost:11434"]
    Serial --> TTS["pyttsx3"]
    Serial --> Memory["memory.json"]
    Serial -->|"115200 baud"| ESP32["ESP32 DOIT"]
    Serial -->|"115200 baud"| UNO["UNO R4 Minima"]
    ESP32 --> LCD["16x2 I2C LCD"]
    ESP32 --> RGB["RGB LED"]
    UNO --> Sensors["Ultrasonic / DHT11 / LDR"]
    UNO --> Matrix["MAX7219 8x8"]
    UNO --> Buzzer["Buzzer"]
```

<details>
<summary><b>Conversation flow</b></summary>

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#EDE4FF','primaryBorderColor':'#7C3AED','primaryTextColor':'#2E1065','lineColor':'#6366F1'}}}%%
sequenceDiagram
    participant U as User
    participant D as Dashboard
    participant B as Backend
    participant M as Memory
    participant O as Ollama
    participant T as pyttsx3
    U->>D: Enter message
    D->>B: POST /api/chat
    B->>M: Extract and find memories
    B->>O: Prompt + history + memory
    O-->>B: Answer
    B->>T: Speak answer
    T-->>U: Audio
```

</details>

<details>
<summary><b>Software modules</b></summary>

| Module | Responsibility |
|---|---|
| `serial_bridge.py` | Entry point, assistant state, Ollama, Vosk, TTS, serial setup, mode arbitration, Hug Detection, console |
| `api_server.py` | FastAPI routes, static dashboard, WebSocket |
| `uno_controller.py` | UNO connection, reconnect, JSON parsing, animation and mode writes |
| `esp32_protocol.py` | ESP32 text commands and button-duration parsing |
| `memory_manager.py` | Memory schema, extraction, persistence, backups, search |
| `mode_manager.py` | Mode menu, hidden Squid activation, hold durations, routing |
| `morse_code.py` | Dot/dash grouping and letter/word gaps |
| `squid_game.py` | Intro, red/green rounds, elimination, survival, cancel |
| `music_player.py` | Pygame MP3 playback and speech coordination |
| `hug_detection.py` | Range state, cooldown, response resolution |
| `tts_worker.py` | Serialized pyttsx3 worker thread |
| `voice_capture.py` | Sounddevice capture and mono conversion |
| `speech_visualizer.py` | Speech level sent to ESP32 |
| `button_events.py` | Event and lock helpers |

</details>

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="hardware"></a>
<img src="assets/svg/h-hardware.svg" alt="Hardware" height="48">

**ESP32 DOIT DevKit V1** (`espressif32`, Arduino framework). GPIO logic is **3.3 V** and not 5 V tolerant. GPIO 18 uses `INPUT_PULLUP`, so the button connects GPIO 18 to ground. RGB pins use `analogWrite` and are active-high.

**Arduino UNO R4 Minima** (`renesas-ra`, Arduino framework). Uses the DHT sensor library, LedControl, internal pull-ups on D2 and D3, `tone()` for the buzzer, a 45 ms button debounce, 500 ms telemetry, 2 s DHT polling and a 25 ms ultrasonic timeout.

<a name="wiring"></a>
<img src="assets/svg/h-wiring.svg" alt="Wiring" height="48">

<table>
<tr>
<td valign="top">

**💜 ESP32**

| Signal | Pin |
|---|---:|
| LCD SDA | GPIO 21 |
| LCD SCL | GPIO 22 |
| LCD address | `0x27` |
| Button | GPIO 18 |
| RGB red | GPIO 25 |
| RGB green | GPIO 26 |
| RGB blue | GPIO 27 |
| Serial | USB, 115200 |

</td>
<td valign="top">

**💙 UNO R4**

| Component | Pin |
|---|---:|
| Ultrasonic 1 TRIG / ECHO | D9 / D10 |
| Ultrasonic 2 TRIG / ECHO | D7 / D8 |
| DHT11 data | D4 |
| LDR | A0 |
| MAX7219 DIN / CS / CLK | D11 / D12 / D13 |
| Buzzer | D5 |
| Main button | D2 |
| Mode button | D3 |
| Serial | USB, 115200 |

</td>
</tr>
</table>

> ⚠️ **Voltage and power warnings**
> - ESP32 pins are 3.3 V logic and **not** 5 V tolerant. Never put 5 V signals on them.
> - LCD I2C pull-ups are critical. A 5 V pull-up or incompatible backpack can damage the ESP32. Use 3.3 V pull-ups or a level shifter.
> - Use a current-limiting resistor on each RGB channel.
> - HC-SR04 modules may use 5 V. Check the echo voltage and level-shift if needed.
> - Use a common ground reference where peripherals are interconnected.
> - Check your DHT11 and matrix module voltage and logic requirements. The source has no level-shifter wiring.
> - Disconnect USB and external power before changing wiring.

<details>
<summary><b>Serial protocols</b></summary>

**ESP32 commands:** `ANIM:<IDLE|LISTENING|THINKING|TRANSCRIBING|SPEAKING>`, `MODE:SELENA`, `MODE:SELECT:<mode>`, `MODE:ACTIVE:<mode>`, `MODE:TEXT:<text>`, `RGB:<AUTO|RED|GREEN|BLUE|PURPLE|ORANGE>`, `DISPLAY:<text>` (up to 80 characters), `LEVEL:<0..255>`. It replies with `BUTTON:<duration_ms>` after release plus `ACK:` and `ERR:` lines.

**UNO commands:** `ANIM:<name>`, `MODE:<SELENA|MORSE|REMOTE>`, `STOP`, `NONE`. Legacy single-character commands `i`, `s`, `t`, `l`, `p`, `a` are also recognised.

**UNO messages (JSON):**

```json
{"type":"status","status":"ready","device":"cyberdeck_uno"}
{"type":"telemetry","ultrasonic_1_cm":20.4,"ultrasonic_2_cm":null,"temperature_c":26.1,"humidity_percent":55.0,"light_level":410,"ultrasonic_1_valid":true,"ultrasonic_2_valid":false,"dht_valid":true}
{"type":"event","event":"button","button":"main","pressed":true,"animation_applied":true}
{"type":"ack","command":"ANIM","animation":"RED_LIGHT","status":"started"}
{"type":"error","command":"ANIM","message":"unknown animation"}
```

Ultrasonic readings below 2 cm or above 400 cm become `null` with `*_valid=false`. The two sensors are read 60 ms apart to reduce cross-talk.

</details>

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="modes"></a>
<img src="assets/svg/h-modes.svg" alt="Modes" height="48">

The four modes are `SELENA`, `SQUID_GAME`, `MORSE_CODE` and `MUSIC`, owned by `ModeManager`.

**Switching modes from the ESP32**

1. Hold the ESP32 button for 2 seconds or more.
2. Short presses cycle `SELENA → SQUID_GAME → MORSE_CODE → MUSIC`.
3. Hold 2 seconds again to confirm.

The LCD shows `SELECT MODE`, then `MODE ACTIVE`. The RGB may show red for Squid, purple for Morse and blue for Music.

### 💜 Normal SELENA mode

Text chat from the dashboard or terminal, voice through a short ESP32 press or the dashboard mic. Both boards sync idle, listening, thinking, speaking, sleep and surprise. UNO D2 toggles the idle base between her face and a radar scan.

<a name="morse"></a>
### ⚡ Morse Code mode

<div align="center"><img src="assets/svg/morse.svg" alt="SELENA in Morse code" width="720"></div>

- UNO D2 is a dot and D3 is a dash.
- 1 second of inactivity commits a letter. 3 seconds commits the whole word.
- Unknown sequences commit `?`.
- Letters appear on the ESP32 LCD and as `morse_update` WebSocket messages.
- When a word commits, SELENA speaks it.

<div align="center"><img src="assets/svg/squid-symbols.svg" alt="Circle, triangle, square" width="480"></div>

<a name="squid"></a>
### 🦑 Squid Game mode

<table>
<tr>
<td width="300" align="center"><img src="assets/svg/squid-doll.svg" alt="The Squid Game doll, drawn as a cute purple-aura plush-style character" width="270"></td>
<td valign="middle">

**Activation**

- Pick `SQUID_GAME` in the ESP32 menu, **or**
- Press UNO D2 three times within 5 seconds, then D3 within 2 seconds (hidden sequence).

**How a game runs**

1. Intro: `DOLL_STARE` for 3 s, RGB red.
2. Five rounds by default.
3. **Green:** 5 s, `GREEN_LIGHT`, green RGB, MP3 plays.
4. **Red:** 3 s, `RED_LIGHT`, red RGB, MP3 pauses.
5. Press D2 during red and you get `ELIMINATED`.
6. Survive all five and you get `SURVIVAL`.

Press D3 to cancel and return to normal SELENA mode.

</td>
</tr>
</table>

<div align="center"><img src="assets/svg/redlight-greenlight.svg" alt="Red light, green light" width="720"></div>

<a name="music"></a>
### 🎵 Music mode

Entering MUSIC plays `assets/squid game assets/Red_light green light.mp3` once, without looping. Switching to any other mode stops it, and TTS pauses or resumes audio automatically. UNO D2 and D3 do not control play/pause in this mode.

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="gallery"></a>
<img src="assets/svg/h-gallery.svg" alt="Gallery" height="48">

### 📷 Hardware

<table>
<tr>
<td width="50%"><img src="selena-readme/assets/images/20261209_123204.jpg" alt="SELENA hardware setup 1" width="100%"></td>
<td width="50%"><img src="selena-readme/assets/images/20261209_123207.jpg" alt="SELENA hardware setup 2" width="100%"></td>
</tr>
<tr>
<td width="50%"><img src="selena-readme/assets/images/20261209_123216.jpg" alt="SELENA hardware setup 3" width="100%"></td>
<td width="50%"><img src="selena-readme/assets/images/20261209_123233.jpg" alt="SELENA hardware setup 4" width="100%"></td>
</tr>
<tr>
<td colspan="2" align="center"><img src="selena-readme/assets/images/20261209_123238.jpg" alt="SELENA hardware setup 5" width="80%"></td>
</tr>
</table>

<a name="software"></a>
### ??? Software

<table>
<tr>
<td width="50%"><img src="selena-readme/assets/images/sally2.png" alt="SELENA software interface" width="100%"></td>
<td width="50%"><img src="selena-readme/assets/images/selena.png" alt="SELENA assistant interface" width="100%"></td>
</tr>
</table>

<a name="demo"></a>
<img src="assets/svg/h-demo.svg" alt="Demo" height="48">

<div align="center">

<!-- Replace https://www.instagram.com/reel/Dgugsm3OEUT/ with your demo URL (YouTube, Drive, etc.). -->
<a href="https://www.instagram.com/reel/Dgugsm3OEUT/">
  <img src="assets/svg/video-thumb.svg" alt="Watch the SELENA demo" width="720">
</a>

**[▶ Watch the SELENA demo](https://www.instagram.com/reel/Dgugsm3OEUT/)**

</div>

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

## Dashboard

The dashboard is `ui/code.html`, served at `/` and mounted under `/ui`. It has chat controls, voice controls, telemetry cards, memory operations and mode and state displays, using Tailwind CDN, Google Fonts, Material Symbols, vanilla JavaScript, WebSockets and Canvas effects. First-load styling and icons need network access even though the backend and AI are local.

## Tech stack

| Area | Tools |
|---|---|
| Languages | Python 3.13, C++ / Arduino, HTML, CSS, JavaScript |
| AI | Ollama, Phi-3 Mini, `nova-phi3`, Vosk `vosk-model-small-en-us-0.15` |
| Backend | FastAPI, Uvicorn, Pydantic, threading, asyncio |
| Speech | Vosk, Sounddevice, NumPy, pyttsx3, pywin32, Pygame |
| Embedded | ESP32 and UNO R4 Arduino frameworks, LiquidCrystal_I2C, DHT sensor library, Adafruit Unified Sensor, LedControl, PySerial |
| Protocols | USB serial at 115200 baud, I2C, HTTP/JSON, WebSocket, local HTTP to Ollama |
| Tooling | PlatformIO, VS Code, PowerShell launcher, Edge or Chrome app window |
| Testing | Python `unittest` with mocks and temp files |

Package versions are not pinned in `requirements.txt`, so reproducibility depends on package indexes.

<details>
<summary><b>Project directory structure</b></summary>

```text
cyberdeck/
├── .env.example                 # Default COM ports and Hug settings
├── Modelfile                    # Ollama nova-phi3 definition
├── platformio.ini               # ESP32 and UNO R4 build environments
├── requirements.txt
├── launch_cyberdeck.bat / .ps1  # Windows launcher
├── assets/                      # Animations, Squid Game MP3 and images
├── docs/                        # HARDWARE.md, INSTALLATION.md
├── python/                      # Backend, tests and the Vosk model folder
├── src/                         # main.cpp (ESP32), uno_main.cpp (UNO), matrix_animations.*
├── ui/                          # code.html dashboard, selena-avatar.png
└── logs/                        # Runtime logs
```

</details>

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="install"></a>
<img src="assets/svg/h-install.svg" alt="Installation" height="48">

**You need:** Windows 11, Python 3.13, Git, Ollama for Windows, Edge or Chrome, VS Code with PlatformIO (or the PlatformIO CLI), a microphone and speaker, two USB data cables, an ESP32 DOIT DevKit V1, an Arduino UNO R4 Minima and the wired hardware above.

**1. Git** (skip cloning if you already have the project)

```powershell
git --version
git clone <repository-url>
cd cyberdeck
```

The repository URL is not stored in the project files. Check it on your source host.

**2. Python environment**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, use `.venv\Scripts\activate.bat`.

**3. Ollama model**

```powershell
ollama --version
ollama pull phi3:mini
ollama create nova-phi3 -f .\Modelfile
ollama list
```

Do not rename the model unless you also change `MODEL = "nova-phi3"` in `serial_bridge.py`.

**4. Vosk model**

Download `vosk-model-small-en-us-0.15` and place it at:

```text
python\vosk-model-small-en-us-0.15\vosk-model-small-en-us-0.15\
```

It loads lazily on the first voice request and is not downloaded automatically.

**5. Microphone and audio**

The input device name must contain `Microphone Array`. To use another, change `MIC_NAME` in `serial_bridge.py`. Zira Desktop is used when available, otherwise the Windows default voice.

**6. COM ports**

Find them in Device Manager under **Ports (COM & LPT)**, then set them in the PowerShell session that launches the backend:

```powershell
$env:NOVA_ESP32_PORT = "COM9"
$env:CYBERDECK_UNO_PORT = "COM10"
```

`.env` files are not loaded automatically. Optional Hug settings, read from environment variables: `CYBERDECK_HUG_THRESHOLD_CM=20` and `CYBERDECK_HUG_COOLDOWN_SECONDS=3`.

**7. Upload firmware** (one board at a time, with serial monitors closed)

```powershell
python -m pip install platformio
pio run -e esp32doit-devkit-v1 -t upload
pio run -e uno_r4_minima -t upload
```

Use `--upload-port COMx` if PlatformIO cannot identify a port.

<a name="launch"></a>
<img src="assets/svg/h-launch.svg" alt="Launch" height="48">

```powershell
.\launch_cyberdeck.bat
```

The launcher creates `logs/`, starts `python\serial_bridge.py --api` hidden, writes logs to `logs/cyberdeck-backend.log` and `logs/cyberdeck-backend-error.log`, and opens the dashboard in an Edge or Chrome app window. To start the backend directly:

```powershell
cd python
python serial_bridge.py --api
```

Then open <http://127.0.0.1:8000/>. Status lives at `/api/status`.

**Using her**

- **Dashboard:** chat, voice, search, memory controls, device status, manual UNO sensor refresh.
- **Terminal:** `/listen`, `/memory`, `/memory CATEGORY`, `/memory search TEXT`, `/memory stats`, `/memory export`, `/remember TEXT`, `/forget TEXT`, `/forget`, `/clear`, `/uno status`, `/uno sensors`, `exit`.
- **Physical:** short ESP32 press for voice, 2-second hold for mode selection, UNO D2 and D3 as described in [Modes](#modes).

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="api"></a>
<img src="assets/svg/h-api.svg" alt="API" height="48">

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/` | Serves `ui/code.html` |
| `GET` | `/api/status` | Assistant, mode, model, ESP32, UNO, Ollama and exchange status |
| `POST` | `/api/chat` | Send text chat |
| `POST` | `/api/voice/listen` | Capture and process one voice interaction |
| `GET` / `POST` / `DELETE` | `/api/memory` | List, add and delete memories |
| `GET` | `/api/hardware/status` | ESP32 and UNO status |
| `GET` | `/api/uno/distance` | Primary ultrasonic distance |
| `GET` | `/api/uno/sensors` | Latest complete UNO telemetry |
| `POST` | `/api/command` | Limited commands: `/clear`, `/listen`, `/memory search <text>`, `/memory stats` |

```json
POST /api/chat       {"message":"Hello SELENA"}
POST /api/memory     {"text":"My favourite colour is purple"}
DELETE /api/memory   {"target":"colour"}
POST /api/command    {"command":"/clear"}
```

**WebSocket:** `ws://127.0.0.1:8000/ws`. Message types: `state_update`, `mode_update`, `hardware_update`, `voice_update`, `morse_update` and `conversation_message`. The server only broadcasts; it has no text command protocol over the socket.

```json
{"type":"voice_update","status":"interim","text":"hello","timestamp":"2026-12-09T00:00:00+00:00"}
```

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="testing"></a>
<img src="assets/svg/h-testing.svg" alt="Testing" height="48">

```powershell
python -m unittest discover -s python -p "test_*.py"
```

The suite has **115 automated tests**, all passing in the verification workspace, and runs without hardware using mocks. They cover API routes, ESP32 protocol parsing, UNO controller and reconnects, Hug Detection, memory, mode manager, Morse, music coordination, Squid Game phases, state sync, voice capture and speech visualization.

**Firmware build:** `pio run -e esp32doit-devkit-v1` and `pio run -e uno_r4_minima`. PlatformIO was not available in the verification shell, so a fresh build was not rerun. Earlier builds exist in `.pio/build`.

**Quick checks**

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/status
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat -ContentType "application/json" -Body '{"message":"Hello SELENA"}'
ollama run nova-phi3 "Hello"
python -c "import sounddevice as sd; print(sd.query_devices())"
```

**Still needs physical confirmation:** LCD visibility and address, RGB resistor values, sensor voltage compatibility, DHT accuracy, LDR range, ultrasonic cross-talk, matrix wiring, buzzer audibility (main 1500 Hz for 80 ms, mode 2000 Hz for 100 ms), microphone matching, TTS voice availability, Ollama speed, COM assignment and dashboard visuals.

<a name="trouble"></a>
<img src="assets/svg/h-trouble.svg" alt="Troubleshooting" height="48">

<details>
<summary><b>Port already in use / wrong COM port</b></summary>

Close PlatformIO or Arduino serial monitors and anything else using the boards. Confirm ports in Device Manager and set the environment variables in the same PowerShell process that launches the backend.

</details>

<details>
<summary><b>Backend starts but hardware is disconnected</b></summary>

Check 115200 baud, that firmware is uploaded, USB data cables, board power and duplicate COM assignments. Both boards retry every 3 seconds.

</details>

<details>
<summary><b>No voice input</b></summary>

Confirm the nested Vosk model folder exists, the microphone name contains `Microphone Array`, microphone permissions are on, and check `logs/cyberdeck-backend-error.log`.

</details>

<details>
<summary><b>No AI response or no TTS</b></summary>

Run `ollama list`, confirm `nova-phi3` exists and `localhost:11434` is reachable (the AI call times out at 180 s). For TTS, check Windows audio output and the `pyttsx3`, `pywin32` and Sounddevice packages. It falls back to the default voice if Zira is missing.

</details>

<details>
<summary><b>LCD blank or wrong text</b></summary>

Verify address `0x27`, SDA on GPIO 21, SCL on GPIO 22, supply, 3.3 V-compatible pull-ups and common ground.

</details>

<details>
<summary><b>UNO telemetry missing</b></summary>

Check sensor pins and power, matrix wiring on D11 to D13, DHT11 on D4, buttons on D2 and D3 wired to ground, and look for malformed serial lines.

</details>

<details>
<summary><b>Dashboard unavailable</b></summary>

Make sure port 8000 is free, check `logs/cyberdeck-backend.log`, open `/api/status` and close stale backend processes. The launcher will not open a dashboard if an unrelated server holds port 8000.

</details>

<details>
<summary><b>Hug Detection not triggering</b></summary>

Confirm SELENA mode, a valid sensor reading below the threshold, no active voice or TTS, and that the cooldown has passed. The sensor must leave range before it can trigger again.

</details>

<details>
<summary><b>Pygame MP3 error</b></summary>

Confirm the MP3 exists at `assets\squid game assets\Red_light green light.mp3`, Pygame is installed and an audio mixer is available.

</details>

<div align="center"><img src="assets/svg/divider.svg" width="640" alt=""></div>

<a name="privacy"></a>
<img src="assets/svg/h-privacy.svg" alt="Privacy" height="48">

- Conversation history lives in Python memory only, limited to 10 entries.
- Persistent memories are stored in `python/memory.json`, excluded by `.gitignore`. Backups, exports and logs stay on the machine. Sensitive-pattern rejection is not a full secrets detector.
- FastAPI binds to `127.0.0.1`. CORS allows all origins, but the server is loopback-bound.
- Prompts and memory go only to local Ollama. No cloud-AI chat integration exists.
- The dashboard loads Tailwind and fonts from external CDNs.

Do not expose the API or the COM-port host process to an untrusted network without authentication and transport controls.

<a name="roadmap"></a>
<img src="assets/svg/h-roadmap.svg" alt="Roadmap" height="48">

**Done:** local text and voice assistant, Phi-3 Mini via Ollama, persistent memory, ESP32 LCD and RGB, UNO sensors and matrix, Hug proximity, Morse, Squid Game, Music, FastAPI dashboard and WebSockets.

**Ideas, not completed features:**

- Voice reliability across Windows devices, wake-word listening, configurable microphone
- Custom voice profiles, avatar and memory personalization
- More modes and reusable matrix animation definitions
- Hardware-safe wiring boards with 5 V / 3.3 V level shifting
- Better reconnect and error reporting in the dashboard
- Browser tests and API integration tests
- Optional remote-dashboard authentication
- Camera, touch and environmental integrations
- Optional cloud providers, clearly separated from local mode

<a name="credits"></a>
<img src="assets/svg/h-credits.svg" alt="Credits" height="48">

- **SELENA / CYBERDECK**, MIT licensed, copyright 2026 Arcos
- Hardware: Espressif ESP32 and Arduino UNO R4
- AI runtime: Ollama and Phi-3 Mini
- Speech: Vosk and pyttsx3
- Libraries: LedControl, DHT sensor library, Adafruit Unified Sensor
- Dashboard assets: Tailwind CDN, Google Fonts and Material Symbols

Some archive and alternate assets keep names from the original NOVA and reference implementations. SELENA is the active identity in the dashboard and backend.

**License:** MIT. See [LICENSE](LICENSE).

<div align="center">

<img src="assets/svg/divider.svg" width="640" alt="">

<sub>made with 💜 and 💙 · stay curious, stay cozy</sub>

</div>
