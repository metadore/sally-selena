
import serial
import time
import threading
import json
import re
import urllib.request
import urllib.error
import os
import pyttsx3
import sounddevice as sd
import numpy as np
import sys
import traceback
from datetime import datetime, timezone

from vosk import Model, KaldiRecognizer
from pathlib import Path
from memory_manager import MemoryManager
from uno_controller import UnoController
from voice_capture import get_capture_settings, mono_audio
from button_events import (
    is_uno_surprise_event,
    queue_button_event_if_idle,
    run_uno_button_action_if_idle,
)
from tts_worker import SerializedTTS
from esp32_protocol import (
    ESP32SerialWriter,
    animation_command_for_state,
    audio_level_command,
    parse_button_duration,
)
from speech_visualizer import SpeechProgressVisualizer
from mode_manager import ModeManager
from morse_code import MorseDecoder
from music_player import AudioCoordinator, PygameMusicPlayer, SQUID_GAME_MUSIC
from squid_game import SquidGame
from hug_detection import (
    HUG_ANIMATION_DURATION_MS,
    HugDetector,
    HUG_RESPONSES,
    queue_hug_response,
    resolve_hug_return_state,
)

# ==========================================
# CONFIGURATION
# ==========================================

PORT = os.environ.get("NOVA_ESP32_PORT", "COM9")
BAUD_RATE = 115200

MODEL = "nova-phi3"
OLLAMA_URL = "http://localhost:11434/api/chat"

MIC_NAME = "Microphone Array"

VOSK_MODEL_PATH = (
    Path(__file__).resolve().parent
    / "vosk-model-small-en-us-0.15"
    / "vosk-model-small-en-us-0.15"
)

MEMORY_FILE = Path(__file__).resolve().parent / "memory.json"

SILENCE_THRESHOLD = 350
SILENCE_DURATION = 1.5
MAX_LISTEN_TIME = 15
START_TIMEOUT = 8

MAX_HISTORY = 10
MAX_MEMORIES = 100

UNO_PORT = os.environ.get("CYBERDECK_UNO_PORT", "COM10")
UNO_BAUD_RATE = 115200
BUTTON_SURPRISE_DURATION = 1.9
HUG_DETECTION_THRESHOLD_CM = float(
    os.environ.get("CYBERDECK_HUG_THRESHOLD_CM", "20")
)
HUG_DETECTION_COOLDOWN_SECONDS = float(
    os.environ.get("CYBERDECK_HUG_COOLDOWN_SECONDS", "3")
)

NOVA_STATE = "IDLE"
NOVA_STATE_MESSAGE = "Hi, I'm SELENA. What can I help you with?"
ws_broadcast_callback = None
_assistant_state_lock = threading.RLock()
_assistant_state_revision = 0
_pending_hug_state = None
button_event = threading.Event()
voice_session_lock = threading.Lock()
shutdown_event = threading.Event()
mode_manager = None
squid_game = None
nova = None
morse_decoder = MorseDecoder()
_mode_transition_lock = threading.RLock()
_game_lock = threading.RLock()
_morse_lock = threading.RLock()
_last_esp32_animation_command = None


def report_esp32_write_error(error):
    print(f"[ESP32 ERROR] Serial write failed: {error}")


esp32_writer = ESP32SerialWriter(
    connection_provider=lambda: globals().get("nova"),
    on_error=report_esp32_write_error,
)
speech_visualizer = SpeechProgressVisualizer(
    send_level=lambda level: esp32_writer.send_line(
        audio_level_command(level),
        wait=False,
    ),
    on_error=lambda error: print(f"[AUDIO VISUALIZER] {error}"),
)
music_player = PygameMusicPlayer()
audio_coordinator = AudioCoordinator(music_player)


def _tts_playback_start(text):
    try:
        audio_coordinator.speech_started()
    except Exception as error:
        print(f"[AUDIO] Unable to pause music for speech: {error}")
    speech_visualizer.start(text)


def _tts_playback_end(text):
    speech_visualizer.stop()


def send_animation_state(state, force=False):
    global _last_esp32_animation_command
    command = animation_command_for_state(state)
    if command is None:
        return False
    if not force and command == _last_esp32_animation_command:
        return True
    if esp32_writer.send_line(command):
        _last_esp32_animation_command = command
        return True
    return False


def iso_timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def set_state(
    state,
    message,
    uno_animation_already_applied=False,
    expected_state=None,
    expected_revision=None,
):
    global NOVA_STATE, NOVA_STATE_MESSAGE, _assistant_state_revision
    with _assistant_state_lock:
        if expected_state is not None and NOVA_STATE != expected_state:
            return None
        if (
            expected_revision is not None
            and _assistant_state_revision != expected_revision
        ):
            return None
        NOVA_STATE = state
        NOVA_STATE_MESSAGE = message
        _assistant_state_revision += 1
        state_revision = _assistant_state_revision
        print(f"[STATE] {state}: {message}")

    with _mode_transition_lock:
        with _assistant_state_lock:
            if _assistant_state_revision != state_revision:
                return None
            current_state = NOVA_STATE
            current_message = NOVA_STATE_MESSAGE
            assistant_hardware_active = (
                mode_manager is None
                or mode_manager.assistant_hardware_active
            )
            if assistant_hardware_active:
                send_animation_state(current_state)
                uno_controller = globals().get("uno")
                if uno_controller is not None:
                    synchronized = uno_controller.sync_assistant_state(
                        current_state,
                        already_applied=uno_animation_already_applied,
                    )
                    if (
                        not synchronized
                        and not shutdown_event.is_set()
                        and not uno_controller.get_status()["connected"]
                    ):
                        print(
                            "[UNO] Assistant animation will sync after reconnect."
                        )

            display_payload = {
                "type": "state_update",
                "state": current_state,
                "message": current_message,
                "timestamp": iso_timestamp(),
                "model": MODEL,
            }

        if ws_broadcast_callback is not None:
            try:
                ws_broadcast_callback(display_payload)
            except Exception as error:
                print(f"[API] WebSocket broadcast failed: {error}")
    return display_payload


def set_ws_broadcast(callback):
    global ws_broadcast_callback
    ws_broadcast_callback = callback


def publish_voice_update(status, text="", message=None):
    if ws_broadcast_callback is None:
        return
    payload = {
        "type": "voice_update",
        "status": status,
        "text": text,
        "timestamp": iso_timestamp(),
    }
    if message:
        payload["message"] = message
    try:
        ws_broadcast_callback(payload)
    except Exception as error:
        print(f"[API] Voice update broadcast failed: {error}")


def publish_conversation_message(role, text, source):
    if ws_broadcast_callback is None:
        return
    try:
        ws_broadcast_callback({
            "type": "conversation_message",
            "role": role,
            "text": text,
            "source": source,
            "timestamp": iso_timestamp(),
        })
    except Exception as error:
        print(f"[API] Conversation broadcast failed: {error}")


# ==========================================
# STARTUP
# ==========================================

print("================================")
print("      CYBERDECK - SELENA")
print("================================")

# VOICE OUTPUT

def display_on_nova(message):
    if nova is None or not nova.is_open:
        return
    if (
        mode_manager is not None
        and (mode_manager.mode != "SELENA" or mode_manager.selecting)
    ):
        return

    message = message.replace("\n", " ").strip()
    command = f"DISPLAY:{message[:80]}"
    if esp32_writer.send_line(command):
        print(f"[ESP32 TX] {command}")


def _restore_hug_state(revision):
    global _pending_hug_state
    with _assistant_state_lock:
        pending = _pending_hug_state
        if pending is None or pending["revision"] != revision:
            return
        _pending_hug_state = None
        restore_state = resolve_hug_return_state(
            pending["previous_state"],
            revision,
            NOVA_STATE,
            _assistant_state_revision,
        )
        if restore_state is None:
            return
    state, message = restore_state
    payload = set_state(
        state,
        message,
        expected_state="SPEAKING",
        expected_revision=revision,
    )
    if payload is not None:
        display_on_nova(state)


def tts_idle():
    global _pending_hug_state
    try:
        audio_coordinator.speech_idle()
    except Exception as error:
        print(f"[AUDIO] Unable to resume music after speech: {error}")
    with _assistant_state_lock:
        pending = _pending_hug_state
        if pending is not None:
            if (
                NOVA_STATE != "SPEAKING"
                or _assistant_state_revision != pending["revision"]
            ):
                _pending_hug_state = None
                if NOVA_STATE != "SPEAKING":
                    return
                restore_state = ("IDLE", "Hi, I'm SELENA. What can I help you with?")
                restore_revision = _assistant_state_revision
            else:
                remaining = pending["restore_at"] - time.monotonic()
                if remaining > 0:
                    if not pending["restore_scheduled"]:
                        pending["restore_scheduled"] = True
                        timer = threading.Timer(
                            remaining,
                            _restore_hug_state,
                            args=(pending["revision"],),
                        )
                        timer.daemon = True
                        timer.start()
                    return
                restore_state = pending["previous_state"]
                restore_revision = pending["revision"]
                _pending_hug_state = None
        elif NOVA_STATE == "SPEAKING":
            restore_state = (
                "IDLE",
                "Hi, I'm SELENA. What can I help you with?",
            )
            restore_revision = _assistant_state_revision
        else:
            return

    payload = set_state(
        *restore_state,
        expected_state="SPEAKING",
        expected_revision=restore_revision,
    )
    if payload is not None:
        display_on_nova(restore_state[0])


tts_worker = SerializedTTS(
    engine_factory=pyttsx3.init,
    on_idle=tts_idle,
    on_error=lambda error: print(f"[VOICE ERROR] {error}"),
    on_playback_start=_tts_playback_start,
    on_playback_end=_tts_playback_end,
)

def speak_async(text):
    try:
        tts_worker.say(text)
        return True
    except RuntimeError as error:
        print(f"[VOICE ERROR] {error}")
        return False


def handle_hug_detection(sensor):
    global _pending_hug_state
    if mode_manager is not None and not mode_manager.allows_hug_detection:
        print("[HUG] Detection ignored outside normal SELENA mode.")
        return False

    response = HUG_RESPONSES.get(sensor)
    if response is None:
        print(f"[HUG] Ignoring unsupported sensor: {sensor}")
        return False
    if not voice_session_lock.acquire(blocking=False):
        print("[HUG] Detection ignored while a voice interaction is active.")
        return False

    try:
        if tts_worker.active:
            print("[HUG] Detection ignored while SELENA is speaking.")
            return False

        with _mode_transition_lock:
            if (
                mode_manager is not None
                and not mode_manager.allows_hug_detection
            ):
                return False
            with _assistant_state_lock:
                if NOVA_STATE != "IDLE":
                    print("[HUG] Detection ignored while SELENA is busy.")
                    return False
                previous_state = (NOVA_STATE, NOVA_STATE_MESSAGE)
                previous_revision = _assistant_state_revision

            animation, message = response
            payload = set_state(
                "SPEAKING",
                message,
                expected_state="IDLE",
                expected_revision=previous_revision,
            )
            if payload is None:
                return False

            with _assistant_state_lock:
                revision = _assistant_state_revision
                _pending_hug_state = {
                    "previous_state": previous_state,
                    "revision": revision,
                    "restore_at": (
                        time.monotonic() + HUG_ANIMATION_DURATION_MS / 1000.0
                    ),
                    "restore_scheduled": False,
                }

            uno_controller = globals().get("uno")
            if uno_controller is not None:
                try:
                    uno_controller.send_animation(animation)
                except RuntimeError as error:
                    print(f"[HUG] UNO animation unavailable: {error}")
            else:
                print(
                    "[HUG] UNO controller unavailable; "
                    "physical animation not sent."
                )

            queued, response_message, error = queue_hug_response(
                sensor,
                speak_async,
            )
        if not queued:
            print(
                f"[HUG] TTS request failed for sensor {sensor} "
                f"({response_message}): {error}"
            )
            _restore_hug_state(revision)
            return False
        print(
            f"[HUG] TTS request queued for sensor {sensor}: "
            f"{response_message}"
        )
        return True
    finally:
        voice_session_lock.release()


def get_assistant_state():
    with _assistant_state_lock:
        return NOVA_STATE


def _mode_label(mode):
    return {
        "SELENA": "SELENA",
        "SQUID_GAME": "SQUID GAME",
        "MORSE_CODE": "MORSE CODE",
        "MUSIC": "MUSIC",
    }.get(mode, mode)


def _send_esp32_command(command):
    if not esp32_writer.send_line(command):
        return False
    return True


def _set_uno_mode_animation(animation):
    controller = globals().get("uno")
    if controller is None:
        return False
    if not controller.set_mode_animation(animation):
        print(f"[UNO] {animation} animation queued for reconnect.")
        return False
    return True


def _publish_mode_update(message=None):
    if ws_broadcast_callback is None or mode_manager is None:
        return
    snapshot = mode_manager.snapshot()
    payload = {
        "type": "mode_update",
        **snapshot,
        "timestamp": iso_timestamp(),
    }
    if message:
        payload["message"] = message
    try:
        ws_broadcast_callback(payload)
    except Exception as error:
        print(f"[API] Mode update broadcast failed: {error}")


def _morse_events(events):
    for event in events:
        if event.kind == "letter":
            _send_esp32_command(f"MODE:TEXT:{event.text[:16]}")
            message = f"Morse: {event.text}"
        else:
            _send_esp32_command(f"MODE:TEXT:{event.value[:16]}")
            message = f"Morse decoded: {event.value}"

        if ws_broadcast_callback is not None:
            try:
                ws_broadcast_callback({
                    "type": "morse_update",
                    "state": NOVA_STATE,
                    "message": message,
                    "text": event.text,
                    "kind": event.kind,
                    "timestamp": iso_timestamp(),
                })
            except Exception as error:
                print(f"[API] Morse update broadcast failed: {error}")

        if event.kind == "word":
            _speak_morse_word(event.value)


def _speak_morse_word(word):
    word = word.strip()
    if not word:
        return False
    set_state("SPEAKING", f"SELENA is speaking Morse text: {word}")
    if not speak_async(word):
        set_state("IDLE", "Hi, I'm SELENA. What can I help you with?")
        return False
    publish_conversation_message("assistant", word, "morse")
    return True


def _on_game_animation(animation):
    _set_uno_mode_animation(animation)


def _on_game_light(color):
    if not _send_esp32_command(f"RGB:{color}"):
        print(f"[ESP32] {color} game light will sync after reconnect.")


def _on_game_music(action):
    try:
        if action == "play":
            audio_coordinator.start_music(SQUID_GAME_MUSIC, loop=True)
        elif action == "pause":
            audio_coordinator.pause_music()
        elif action == "stop":
            audio_coordinator.stop()
    except Exception as error:
        print(f"[SQUID GAME] Music {action} failed: {error}")
        if ws_broadcast_callback is not None:
            try:
                ws_broadcast_callback({
                    "type": "mode_update",
                    "mode": "SQUID_GAME",
                    "message": f"Squid Game audio unavailable: {error}",
                    "timestamp": iso_timestamp(),
                })
            except Exception as broadcast_error:
                print(f"[API] Game audio error broadcast failed: {broadcast_error}")


def _on_game_update(state):
    if ws_broadcast_callback is not None:
        try:
            ws_broadcast_callback({
                "type": "mode_update",
                "mode": "SQUID_GAME",
                "game": state,
                "message": (
                    f"Squid Game: {state['phase']} "
                    f"(round {state['round']}/{state['rounds_to_survive']})"
                ),
                "timestamp": iso_timestamp(),
            })
        except Exception as error:
            print(f"[API] Game state broadcast failed: {error}")


def _on_mode_change(old_mode, new_mode):
    if mode_manager is None:
        return
    with _mode_transition_lock:
        if mode_manager.mode != new_mode:
            return

        if old_mode == "MORSE_CODE":
            with _morse_lock:
                if not shutdown_event.is_set():
                    _morse_events(morse_decoder.flush())
                morse_decoder.reset()

        if old_mode == "SQUID_GAME" and squid_game is not None:
            with _game_lock:
                squid_game.cancel()

        try:
            audio_coordinator.set_mode(new_mode)
        except Exception as error:
            print(f"[AUDIO] Unable to apply {new_mode} audio policy: {error}")
        controller = globals().get("uno")

        if controller is not None:
            if mode_manager.selecting:
                input_mode = "REMOTE"
            elif new_mode == "MORSE_CODE":
                input_mode = "MORSE"
            elif new_mode == "SELENA":
                input_mode = "SELENA"
            else:
                input_mode = "REMOTE"
            if not controller.set_input_mode(input_mode):
                print(f"[UNO] {input_mode} input mode will sync after reconnect.")

        if new_mode == "SELENA":
            _send_esp32_command("MODE:SELENA")
            _send_esp32_command("RGB:AUTO")
            if controller is not None:
                controller.sync_assistant_state(NOVA_STATE)
            send_animation_state(NOVA_STATE, force=True)
        elif new_mode == "MORSE_CODE":
            with _morse_lock:
                morse_decoder.reset()
            _set_uno_mode_animation("DATA_STREAM")
            _send_esp32_command("MODE:ACTIVE:MORSE_CODE")
            _send_esp32_command("RGB:PURPLE")
        elif new_mode == "MUSIC":
            if controller is not None:
                controller.sync_assistant_state(NOVA_STATE)
            _send_esp32_command("MODE:ACTIVE:MUSIC")
            _send_esp32_command("RGB:BLUE")
            try:
                audio_coordinator.start_music(SQUID_GAME_MUSIC, loop=False)
            except Exception as error:
                print(f"[MUSIC] Playback failed: {error}")
                _publish_mode_update(f"Music playback unavailable: {error}")
        elif new_mode == "SQUID_GAME":
            _send_esp32_command("MODE:ACTIVE:SQUID_GAME")
            if squid_game is not None:
                try:
                    with _game_lock:
                        squid_game.start()
                except Exception as error:
                    print(f"[SQUID GAME] Unable to start: {error}")
                    mode_manager.set_mode("SELENA")

        _publish_mode_update(f"Mode: {_mode_label(new_mode)}")


def _on_mode_selection(selecting, selected_mode):
    if mode_manager is None:
        return
    with _mode_transition_lock:
        snapshot = mode_manager.snapshot()
        if (
            snapshot["selecting"] != selecting
            or snapshot["selected_mode"] != selected_mode
        ):
            return
        if not selecting:
            if selected_mode == "SELENA" and snapshot["mode"] == "SELENA":
                _send_esp32_command("MODE:SELENA")
                _send_esp32_command("RGB:AUTO")
                controller = globals().get("uno")
                if controller is not None:
                    if not controller.set_input_mode("SELENA"):
                        print("[UNO] SELENA button mode will sync after reconnect.")
                    controller.sync_assistant_state(NOVA_STATE)
                send_animation_state(NOVA_STATE, force=True)
                _publish_mode_update("Mode: SELENA")
            return

        controller = globals().get("uno")
        if controller is not None and not controller.set_input_mode("REMOTE"):
            print("[UNO] Remote button mode will sync after reconnect.")
        _send_esp32_command(f"MODE:SELECT:{selected_mode}")
        color = {
            "SELENA": "AUTO",
            "SQUID_GAME": "RED",
            "MORSE_CODE": "PURPLE",
            "MUSIC": "BLUE",
        }[selected_mode]
        _send_esp32_command(f"RGB:{color}")
        _publish_mode_update(f"Select mode: {_mode_label(selected_mode)}")


def _sync_mode_hardware():
    if mode_manager is None:
        return
    snapshot = mode_manager.snapshot()
    if snapshot["selecting"]:
        _on_mode_selection(True, snapshot["selected_mode"])
        return

    mode = snapshot["mode"]
    if mode == "SELENA":
        _send_esp32_command("MODE:SELENA")
        _send_esp32_command("RGB:AUTO")
        send_animation_state(NOVA_STATE, force=True)
        return

    _send_esp32_command(f"MODE:ACTIVE:{mode}")
    if mode == "SQUID_GAME" and squid_game is not None:
        with _game_lock:
            phase = squid_game.phase
        color = "GREEN" if phase == "GREEN" or phase == "SURVIVAL" else "RED"
        _send_esp32_command(f"RGB:{color}")
    else:
        color = "PURPLE" if mode == "MORSE_CODE" else "BLUE"
        _send_esp32_command(f"RGB:{color}")


def _restore_button_surprise(revision):
    set_state(
        "IDLE",
        "Hi, I'm SELENA. What can I help you with?",
        expected_state="SURPRISED",
        expected_revision=revision,
    )


def _set_button_surprise(button):
    if set_state(
        "SURPRISED",
        f"{button.title()} button pressed.",
        uno_animation_already_applied=True,
        expected_state="IDLE",
    ) is None:
        return
    with _assistant_state_lock:
        if NOVA_STATE != "SURPRISED":
            return
        revision = _assistant_state_revision

    timer = threading.Timer(
        BUTTON_SURPRISE_DURATION,
        _restore_button_surprise,
        args=(revision,),
    )
    timer.daemon = True
    timer.start()


def broadcast_uno_event(event):
    if ws_broadcast_callback is not None:
        try:
            ws_broadcast_callback({
                "type": "hardware_update",
                "controller": "uno",
                "event": event,
                "timestamp": iso_timestamp(),
            })
        except Exception as error:
            print(f"[API] UNO event broadcast failed: {error}")

    if (
        not isinstance(event, dict)
        or event.get("event") != "button"
        or event.get("pressed") is not True
        or mode_manager is None
    ):
        return

    button = event.get("button")
    action = mode_manager.handle_uno_button(button, time.monotonic())
    if action == "game_main":
        if squid_game is not None:
            with _game_lock:
                if not squid_game.button_pressed(button):
                    print("[SQUID GAME] Main button pressed during green/intro.")
        return
    if action in ("morse_dot", "morse_dash"):
        with _morse_lock:
            events = morse_decoder.press(button)
        _morse_events(events)
        return
    if action != "normal" or not is_uno_surprise_event(event):
        return

    handled = run_uno_button_action_if_idle(
        button,
        voice_session_lock,
        lambda: tts_worker.active,
        get_assistant_state,
        _set_button_surprise,
    )
    if not handled and button in ("main", "mode"):
        print("[BUTTON] UNO button ignored while SELENA is busy.")


# ==========================================
# PERSISTENT MEMORY
# ==========================================

memory_manager = MemoryManager(MEMORY_FILE, max_memories=MAX_MEMORIES)
memory = memory_manager.memories

uno = UnoController(
    port=UNO_PORT,
    baud_rate=UNO_BAUD_RATE,
)

squid_game = SquidGame(
    on_animation=_on_game_animation,
    on_light=_on_game_light,
    on_music=_on_game_music,
    on_update=_on_game_update,
)
mode_manager = ModeManager(
    on_mode_change=_on_mode_change,
    on_selection_change=_on_mode_selection,
)


def broadcast_uno_telemetry(telemetry):
    if ws_broadcast_callback is not None:
        try:
            ws_broadcast_callback({
                "type": "hardware_update",
                "controller": "uno",
                "telemetry": telemetry,
                "timestamp": iso_timestamp(),
            })
        except Exception as error:
            print(f"[API] UNO telemetry broadcast failed: {error}")
    sensor = hug_detector.update(telemetry)
    if sensor is not None and mode_manager.allows_hug_detection:
        animation, message = HUG_RESPONSES[sensor]
        print(
            f"[HUG] Sensor {sensor} entered range; "
            f"response={message!r}, animation={animation}"
        )
        handle_hug_detection(sensor)


hug_detector = HugDetector(
    threshold_cm=HUG_DETECTION_THRESHOLD_CM,
    cooldown_seconds=HUG_DETECTION_COOLDOWN_SECONDS,
)
uno.set_telemetry_callback(broadcast_uno_telemetry)
uno.set_event_callback(broadcast_uno_event)
uno.sync_assistant_state(NOVA_STATE)
uno.start()


def mode_maintenance_loop():
    while not shutdown_event.wait(0.1):
        if mode_manager.mode == "MORSE_CODE":
            try:
                with _morse_lock:
                    _morse_events(morse_decoder.poll())
            except Exception as error:
                print(f"[MORSE] Decoder update failed: {error}")
        if mode_manager.mode == "SQUID_GAME":
            try:
                with _game_lock:
                    squid_game.tick()
            except Exception as error:
                print(f"[SQUID GAME] Update failed: {error}")


mode_maintenance_worker = threading.Thread(
    target=mode_maintenance_loop,
    daemon=True,
)
mode_maintenance_worker.start()


def remember_fact(fact):
    return memory_manager.remember(fact)


def extract_memory(user_message):
    return memory_manager.extract_and_save(user_message)


# ==========================================
# CONVERSATION HISTORY
# ==========================================

conversation = []


def add_exchange(user_message, assistant_message):

    conversation.append({
        "role": "user",
        "content": user_message
    })

    conversation.append({
        "role": "assistant",
        "content": assistant_message
    })

    if len(conversation) > MAX_HISTORY:
        del conversation[:-MAX_HISTORY]


def get_system_prompt(prompt=""):

    relevant = memory_manager.relevant(prompt)
    saved_facts = "\n".join(
        f"- [{item['category']}] {item['key']} = {item['value']}"
        for item in relevant
    )

    if not saved_facts:
        saved_facts = "No saved memories yet."

    return (
        "You are SELENA, the assistant in the CYBERDECK desktop project. "
        "Be warm, friendly, natural, intelligent, and concise, with a lightly "
        "playful conversational style. Be sweet without being childish. "
        "Do not claim to have feelings or personal experiences. "
        "Understand follow-up questions using conversation history. "
        "Use saved memories when relevant. "
        "Never invent personal information. "
        "If something is unknown, say so.\n\n"
        "USER'S SAVED MEMORIES:\n"
        f"{saved_facts}"
    )


# ==========================================
# ESP32 SERIAL CONNECTION
# ==========================================

esp32_connected = False
try:
    nova = serial.Serial(PORT, BAUD_RATE, timeout=1, write_timeout=0.1)
    time.sleep(2)
    esp32_connected = True
    send_animation_state(NOVA_STATE)
    print("[SYSTEM] ESP32 connected.")
except (serial.SerialException, OSError) as error:
    nova = None
    esp32_connected = False
    print(f"[SYSTEM] ESP32 unavailable on {PORT}: {error}")
print(f"[SYSTEM] AI model: {MODEL}")
print(f"[SYSTEM] Loaded {len(memory)} saved memories.")
print("[SYSTEM] Voice output initialized.")
print(f"[SYSTEM] Conversation capacity: {MAX_HISTORY // 2} exchanges.")
print("[SYSTEM] Automatic memory enabled.")
uno_status = uno.get_status()
if uno_status["connected"]:
    print(f"[SYSTEM] UNO connected on {UNO_PORT}.")
else:
    print(f"[SYSTEM] UNO unavailable on {UNO_PORT}; reconnecting in background.")

# BUTTON EVENT AND SESSION LOCK

def receive_messages():
    global nova, esp32_connected

    print("[ESP32 RX] Reader thread started.")
    try:
        while not shutdown_event.is_set():

            connection = nova
            if connection is None or not connection.is_open:
                time.sleep(0.25)
                continue

            try:
                raw_line = connection.readline().decode(
                    "utf-8", errors="ignore"
                )
                message = raw_line.strip()
                if message:
                    print(f"[ESP32 RX RAW] {raw_line.rstrip('\r\n')}")

                duration_ms = parse_button_duration(message)
                if duration_ms is not None:
                    print(
                        "[ESP32 RX] Parsed button event: "
                        f"duration_ms={duration_ms}"
                    )
                    print(
                        "[ESP32 RX] Dispatching button event to mode manager: "
                        f"duration_ms={duration_ms}"
                    )
                    action = mode_manager.handle_esp32_button(duration_ms)
                    print(
                        f"[ESP32] Button held {duration_ms} ms; "
                        f"action={action}."
                    )
                    if action == "voice_activation":
                        if not queue_button_event_if_idle(
                            button_event,
                            voice_session_lock,
                            lambda: tts_worker.active,
                        ):
                            print("[BUTTON] SELENA is busy. Ignoring activation.")
                    if ws_broadcast_callback is not None:
                        try:
                            ws_broadcast_callback({
                                "type": "hardware_update",
                                "controller": "esp32",
                                "event": "button_released",
                                "duration_ms": duration_ms,
                                "action": action,
                                "mode": mode_manager.mode,
                                "selection": mode_manager.selected_mode
                                if mode_manager.selecting else None,
                                "timestamp": iso_timestamp(),
                            })
                        except Exception as error:
                            print(f"[API] ESP32 event broadcast failed: {error}")
                elif message in ("CYBERDECK READY", "NOVA MINI//AI READY"):
                    print("\n[ESP32] CYBERDECK - SELENA READY")
                elif message:
                    print(f"\n[ESP32] {message}")

            except (serial.SerialException, OSError, TypeError) as error:
                if isinstance(error, TypeError):
                    print(
                        "[ESP32 RX ERROR] Unexpected reader TypeError; "
                        "full traceback follows."
                    )
                    traceback.print_exc()
                esp32_connected = False
                if nova is connection:
                    nova = None
                try:
                    connection.close()
                except (serial.SerialException, OSError):
                    pass
                print(f"[ESP32] Connection lost: {error}")
    except Exception:
        print(
            "[ESP32 RX ERROR] Unexpected reader-thread failure; "
            "full traceback follows."
        )
        traceback.print_exc()
    finally:
        print("[ESP32 RX] Reader thread exited.")


receiver = threading.Thread(
    target=receive_messages,
    daemon=True
)

receiver.start()


def esp32_reconnect_loop():
    global nova, esp32_connected
    while not shutdown_event.is_set():
        time.sleep(3)
        if shutdown_event.is_set():
            break
        if nova is not None and nova.is_open:
            esp32_connected = True
            continue
        try:
            reconnect = serial.Serial(
                PORT,
                BAUD_RATE,
                timeout=1,
                write_timeout=0.1,
            )
            time.sleep(1)
            nova = reconnect
            esp32_connected = True
            _sync_mode_hardware()
            print(f"[SYSTEM] ESP32 reconnected on {PORT}.")
        except (serial.SerialException, OSError) as error:
            esp32_connected = False


esp32_reconnect_worker = threading.Thread(
    target=esp32_reconnect_loop,
    daemon=True,
)
esp32_reconnect_worker.start()


# ==========================================
# VOSK SPEECH RECOGNITION
# ==========================================

speech_model = None
mic_index = None


def initialize_microphone():

    global speech_model, mic_index

    if speech_model is None:

        print("[VOICE] Loading speech recognition model...")
        speech_model = Model(str(VOSK_MODEL_PATH))

    if mic_index is None:

        devices = sd.query_devices()

        for index, device in enumerate(devices):

            if (
                MIC_NAME.lower() in device["name"].lower()
                and device["max_input_channels"] > 0
            ):

                mic_index = index
                break

        if mic_index is None:
            raise RuntimeError(
                f"Microphone '{MIC_NAME}' not found."
            )

        print(
            f"[VOICE] Microphone: "
            f"{devices[mic_index]['name']}"
        )


def listen():

    try:
        set_state("LISTENING", "Listening... Speak now!")

        initialize_microphone()

        device_info = sd.query_devices(mic_index, "input")
        capture_rate, channels = get_capture_settings(device_info)

        recognizer = KaldiRecognizer(
            speech_model,
            capture_rate
        )

        print("\n[VOICE] Listening...")
        print("[VOICE] Speak now!")

        display_on_nova("LISTENING...")

        recognized_segments = []
        speech_detected = False
        last_partial_text = ""

        last_speech_time = None
        listen_start = time.monotonic()

        with sd.RawInputStream(
            samplerate=capture_rate,
            blocksize=4000,
            device=mic_index,
            dtype="int16",
            channels=channels
        ) as stream:

            while True:

                data, overflowed = stream.read(4000)

                audio_bytes = bytes(data)
                audio = mono_audio(audio_bytes, channels)
                audio_bytes = audio.tobytes()

                audio_level = np.sqrt(
                    np.mean(audio.astype(np.float32) ** 2)
                )

                now = time.monotonic()

                if audio_level > SILENCE_THRESHOLD:

                    speech_detected = True
                    last_speech_time = now

                if recognizer.AcceptWaveform(audio_bytes):

                    result = json.loads(
                        recognizer.Result()
                    )

                    text = result.get("text", "")

                    if text:
                        recognized_segments.append(text)

                else:

                    partial = json.loads(
                        recognizer.PartialResult()
                    )

                    partial_text = partial.get("partial", "").strip()
                    if partial_text and partial_text != last_partial_text:

                        print(
                            "\r[VOICE] " +
                            partial_text + "   ",
                            end="",
                            flush=True
                        )
                        last_partial_text = partial_text
                        publish_voice_update("interim", partial_text)

                if (
                    not speech_detected
                    and now - listen_start > START_TIMEOUT
                ):

                    print("\n[VOICE] No speech detected.")
                    break

                if (
                    speech_detected
                    and last_speech_time is not None
                    and now - last_speech_time > SILENCE_DURATION
                ):
                    break

                if now - listen_start > MAX_LISTEN_TIME:
                    break

        final_result = json.loads(
            recognizer.FinalResult()
        )

        final_text = final_result.get("text", "")

        if final_text:
            recognized_segments.append(final_text)

        recognized_text = " ".join(
            recognized_segments
        ).strip()

        if recognized_text:

            print(f"\n[YOU - VOICE] {recognized_text}")
            publish_voice_update("final", recognized_text)
            set_state("TRANSCRIBING", "Transcribing speech...")
            return recognized_text

        print("\n[VOICE] No recognizable speech.")
        publish_voice_update("empty")
        set_state("IDLE", "Hi, I'm SELENA. What can I help you with?")
        return ""

    except Exception as error:

        print(f"\n[VOICE ERROR] {error}")
        error_message = f"Microphone unavailable: {error}"
        publish_voice_update("error", message=error_message)
        set_state("ERROR", error_message)
        set_state("IDLE", error_message)
        return ""


# ==========================================
# OLLAMA AI
# ==========================================

def ask_nova(prompt):

    # Detect and save supported facts before generating
    # the response, so the new fact is available immediately.
    extract_memory(prompt)

    messages = [
        {
            "role": "system",
            "content": get_system_prompt(prompt)
        }
    ]

    messages.extend(conversation)

    messages.append({
        "role": "user",
        "content": prompt
    })

    payload = {
        "model": MODEL,
        "messages": messages,
        "stream": False
    }

    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json"
        }
    )

    try:

        with urllib.request.urlopen(
            request,
            timeout=180
        ) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        answer = result["message"]["content"]

        add_exchange(prompt, answer)

        print(
            f"[MEMORY] Conversation history: "
            f"{len(conversation) // 2} exchanges."
        )

        return answer

    except (
        urllib.error.URLError,
        KeyError,
        ValueError
    ) as error:

        return f"AI error: {error}"


# ==========================================
# PROCESS USER MESSAGE
# ==========================================

def process_message(prompt, source=None):

    display_on_nova("THINKING...")
    set_state("THINKING", "Processing your request...")

    try:
        if source == "esp32":
            publish_conversation_message("user", prompt, source)
        print("\n[SELENA] Thinking...")

        answer = ask_nova(prompt)

        print(f"\nSELENA > {answer}")
        if source == "esp32":
            publish_conversation_message("assistant", answer, source)

        display_on_nova(answer)

        print("[SELENA] Speaking...")
        set_state("SPEAKING", "Speaking...")

        if not speak_async(answer):
            set_state("IDLE", "Hi, I'm SELENA. What can I help you with?")
        return answer
    except Exception:
        set_state("IDLE", "Hi, I'm SELENA. What can I help you with?")
        raise


# ==========================================
# PHYSICAL BUTTON LISTENER
# ==========================================

def button_listener():

    while not shutdown_event.is_set():

        if not button_event.wait(timeout=0.2):
            continue

        button_event.clear()

        if not voice_session_lock.acquire(blocking=False):

            print("[BUTTON] SELENA is busy. Ignoring button press.")
            continue

        try:

            print("\n[BUTTON] Activating voice input!")

            prompt = listen()

            if prompt:
                process_message(prompt, source="esp32")
            else:
                display_on_nova("IDLE")

        finally:
            voice_session_lock.release()


button_worker = threading.Thread(
    target=button_listener,
    daemon=True
)

button_worker.start()


def shutdown_nova():
    shutdown_event.set()
    button_event.set()
    mode_maintenance_worker.join(timeout=1)
    if mode_manager is not None:
        mode_manager.set_mode("SELENA")
    try:
        audio_coordinator.stop()
    except Exception as error:
        print(f"[AUDIO] Unable to stop playback during shutdown: {error}")
    tts_worker.close()
    speech_visualizer.close()
    try:
        music_player.close()
    except Exception as error:
        print(f"[AUDIO] Unable to close music output: {error}")
    uno.disconnect()
    if nova is not None and nova.is_open:
        nova.close()
    receiver.join(timeout=2)
    set_state("DISCONNECTED", "CYBERDECK backend is shutting down.")


if "--api" in sys.argv:
    from api_server import run_api_server
    run_api_server(nova_module=sys.modules[__name__])
    shutdown_nova()
    raise SystemExit(0)


# ==========================================
# MAIN LOOP
# ==========================================

print("\n[SYSTEM] SELENA is ready!")

print("\nCOMMANDS:")
print("  /listen          Voice input")
print("  /memory          View saved memories")
print("  /memory CATEGORY View memories by category")
print("  /memory search TEXT")
print("  /memory stats")
print("  /memory export")
print("  /remember TEXT   Save a memory")
print("  /forget TEXT     Remove matching memories")
print("  /forget          Clear all memories")
print("  /clear           Clear conversation")
print("  /uno status      UNO connection status")
print("  /uno sensors     Latest UNO sensor readings")
print("  exit             Shut down CYBERDECK")


pending_forget_all = False

try:

    while True:

        prompt = input("\nYOU > ").strip()

        if not prompt:
            continue

        command = prompt.lower()

        if pending_forget_all:
            pending_forget_all = False
            if command in ["yes", "confirm", "y"]:
                memory_manager.clear()
                print("[SYSTEM] Permanent memories cleared.")
            else:
                print("[SYSTEM] Memory clear cancelled.")
            continue

        if command in ["exit", "quit"]:
            break

        if command == "/clear":

            conversation.clear()

            print("[SYSTEM] Conversation history cleared.")
            continue

        if command == "/memory":
            if memory_manager.memories:
                print("\n[SELENA MEMORY]")
                for index, item in enumerate(memory_manager.memories, 1):
                    print(
                        f"{index}. [{item['category']}] "
                        f"{item['key']} = {item['value']}"
                    )
            else:
                print("[SYSTEM] No saved memories.")
            continue

        if command.startswith("/memory "):
            argument = prompt[len("/memory "):].strip()
            argument_lower = argument.lower()

            if argument_lower == "stats":
                stats = memory_manager.stats()
                print(f"\n[SYSTEM] Total memories: {stats['total']}")
                for category in sorted(stats["categories"]):
                    count = stats["categories"][category]
                    if count:
                        print(f"{category}: {count}")
                print(f"Last updated: {stats['last_updated'] or 'Never'}")
                continue

            if argument_lower == "export":
                export_file = memory_manager.export()
                print(f"[SYSTEM] Exported: {export_file}")
                continue

            if argument_lower.startswith("search"):
                query = argument[len("search"):].strip()
                matches = memory_manager.search(query)
                if matches:
                    print("\n[SELENA MEMORY SEARCH]")
                    for index, item in enumerate(matches, 1):
                        print(
                            f"{index}. [{item['category']}] "
                            f"{item['key']} = {item['value']}"
                        )
                else:
                    print("[SYSTEM] No matching memories.")
                continue

            matches = memory_manager.list_category(argument_lower)
            if matches:
                print(f"\n[SELENA MEMORY: {argument_lower.upper()}]")
                for index, item in enumerate(matches, 1):
                    print(
                        f"{index}. {item['key']} = {item['value']}"
                    )
            else:
                print(f"[SYSTEM] No memories in category '{argument_lower}'.")
            continue

        if command.startswith("/remember "):

            fact = prompt[len("/remember "):].strip()

            if remember_fact(fact):
                print("[SYSTEM] Memory saved.")

            continue

        if command == "/forget":
            pending_forget_all = True
            print("[SYSTEM] Type 'yes' to confirm clearing all permanent memories.")
            continue

        if command.startswith("/forget "):
            target = prompt[len("/forget "):].strip()
            removed = memory_manager.forget_matches(target)
            if removed:
                print(f"[SYSTEM] Removed {removed} matching memory/memories.")
            else:
                print("[SYSTEM] No matching memory found.")

            continue

        if command == "/uno status":
            status = uno.get_status()
            print(
                f"[UNO] connected={status['connected']} "
                f"port={status['port']} "
                f"error={status['last_error'] or 'none'}"
            )
            continue

        if command == "/uno sensors":
            sensors = uno.get_sensor_data()
            if sensors is None:
                print("[UNO] No sensor telemetry available.")
                continue

            ultrasonic_1 = sensors.get("ultrasonic_1_cm")
            if not sensors.get("ultrasonic_1_valid", False) or ultrasonic_1 is None:
                ultrasonic_1 = "unavailable"

            ultrasonic_2 = sensors.get("ultrasonic_2_cm")
            if not sensors.get("ultrasonic_2_valid", False) or ultrasonic_2 is None:
                ultrasonic_2 = "unavailable"

            temperature = sensors.get("temperature_c")
            humidity = sensors.get("humidity_percent")
            if not sensors.get("dht_valid", False):
                temperature = "unavailable"
                humidity = "unavailable"

            print(
                f"[UNO] Ultrasonic 1: {ultrasonic_1} cm | "
                f"Ultrasonic 2: {ultrasonic_2} cm"
            )
            print(
                f"[UNO] Temperature: {temperature} C | "
                f"Humidity: {humidity}% | "
                f"Light level: {sensors.get('light_level', 'unavailable')}"
            )
            continue

        # MANUAL VOICE INPUT

        if command == "/listen":

            with voice_session_lock:

                prompt = listen()

                if prompt:
                    process_message(prompt)
                else:
                    display_on_nova("IDLE")

            continue

        # NORMAL TEXT INPUT

        with voice_session_lock:
            process_message(prompt)


except KeyboardInterrupt:

    print("\nShutting down...")

finally:

    shutdown_event.set()
    button_event.set()
    tts_worker.close()
    speech_visualizer.close()

    if nova is not None and nova.is_open:
        nova.close()

    uno.disconnect()
    receiver.join(timeout=2)

    print("CYBERDECK disconnected.")
