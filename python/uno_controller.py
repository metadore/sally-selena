import json
import os
import threading
import time

import serial


_SUPPORTED_ANIMATIONS = frozenset({
    "IDLE",
    "LISTENING",
    "THINKING",
    "SPEAKING",
    "SLEEPING",
    "SURPRISED",
    "CREEPY_EYES",
    "SKULL_REVEAL",
    "SKELETON_DANCE",
    "EVIL_SMILE",
    "GLITCH_FACE",
    "HEARTBEAT",
    "RADAR_SCAN",
    "LOADING",
    "VOICE_WAVES",
    "DATA_STREAM",
    "SIGNAL_LOST",
    "SYSTEM_BOOT",
    "WARNING",
    "ULTRASONIC_SCAN",
    "RED_LIGHT",
    "GREEN_LIGHT",
    "DOLL_STARE",
    "DOLL_TURN",
    "CIRCLE_SYMBOL",
    "TRIANGLE_SYMBOL",
    "SQUARE_SYMBOL",
    "COUNTDOWN",
    "ELIMINATED",
    "SURVIVAL",
    "NO_HUG",
    "LOVE_HUG",
})

_ASSISTANT_STATE_ANIMATIONS = {
    "IDLE": "IDLE",
    "LISTENING": "LISTENING",
    "THINKING": "THINKING",
    "TRANSCRIBING": "THINKING",
    "SPEAKING": "SPEAKING",
    "SLEEPING": "SLEEPING",
    "SURPRISED": "SURPRISED",
    "ERROR": "IDLE",
    "DISCONNECTED": "IDLE",
}


class UnoController:
    def __init__(self, port=None, baud_rate=115200, reconnect_interval=3.0):
        self.port = (
            os.environ.get("CYBERDECK_UNO_PORT", "COM10")
            if port is None else port
        )
        self.baud_rate = baud_rate
        self.reconnect_interval = reconnect_interval

        self._serial = None
        self._reader_thread = None
        self._reconnect_thread = None
        self._stop_event = threading.Event()
        self._state_lock = threading.Lock()
        self._write_lock = threading.Lock()

        self.connected = False
        self.last_error = None
        self.last_message = None
        self.last_telemetry = None
        self.last_event = None
        self.last_ack = None
        self.last_error_message = None
        self._last_update = None
        self._desired_animation = None
        self._last_state_animation = None
        self._desired_input_mode = "SELENA"
        self._last_input_mode = None

        self._telemetry_callback = None
        self._event_callback = None

    def set_telemetry_callback(self, callback):
        self._telemetry_callback = callback

    def set_event_callback(self, callback):
        self._event_callback = callback

    def send_animation(self, animation_name):
        normalized = self._normalize_animation(animation_name)
        command = f"ANIM:{normalized}\n".encode("ascii")

        with self._write_lock:
            with self._state_lock:
                connection = self._serial
                if (
                    not self.connected
                    or connection is None
                    or not connection.is_open
                ):
                    raise RuntimeError("UNO is not connected")

            try:
                written = connection.write(command)
                if written != len(command):
                    raise serial.SerialTimeoutException(
                        "Incomplete animation command write"
                    )
                connection.flush()
                with self._state_lock:
                    if normalized != self._desired_animation:
                        self._last_state_animation = None
            except (serial.SerialException, OSError) as error:
                with self._state_lock:
                    self.last_error = str(error)
                raise RuntimeError("Failed to send animation command") from error

        return True

    @staticmethod
    def _normalize_animation(animation_name):
        if not isinstance(animation_name, str):
            raise ValueError("Animation name must be a string")

        normalized = animation_name.strip().upper()
        if normalized in ("STOP", "NONE"):
            normalized = "STOP"
        else:
            for prefix in ("SELENA_", "HORROR_", "SYS_", "SQUID_"):
                if normalized.startswith(prefix):
                    normalized = normalized[len(prefix):]
                    break

            if normalized == "BOOT":
                normalized = "SYSTEM_BOOT"

            if normalized not in _SUPPORTED_ANIMATIONS:
                raise ValueError(f"Unknown animation: {animation_name}")

        return normalized

    def set_mode_animation(self, animation_name):
        normalized = self._normalize_animation(animation_name)
        with self._state_lock:
            self._desired_animation = normalized
            self._last_state_animation = None
        return self._send_desired_animation()

    def set_input_mode(self, mode):
        if not isinstance(mode, str):
            raise ValueError("UNO input mode must be a string")
        normalized = mode.strip().upper()
        if normalized not in ("SELENA", "MORSE", "REMOTE"):
            raise ValueError(f"Unknown UNO input mode: {mode}")

        with self._state_lock:
            self._desired_input_mode = normalized
        return self._send_desired_input_mode()

    def _send_desired_input_mode(self):
        with self._write_lock:
            with self._state_lock:
                connection = self._serial
                mode = self._desired_input_mode
                if (
                    not self.connected
                    or connection is None
                    or not connection.is_open
                ):
                    return False
                if self._last_input_mode == mode:
                    return True

            try:
                command = f"MODE:{mode}\n".encode("ascii")
                written = connection.write(command)
                if written != len(command):
                    raise serial.SerialTimeoutException(
                        "Incomplete UNO mode command write"
                    )
                connection.flush()
                with self._state_lock:
                    if (
                        self._serial is connection
                        and self._desired_input_mode == mode
                    ):
                        self._last_input_mode = mode
            except (serial.SerialException, OSError) as error:
                with self._state_lock:
                    if self._serial is connection:
                        self._serial = None
                        self.connected = False
                        self._last_state_animation = None
                        self._last_input_mode = None
                        self.last_error = str(error)
                try:
                    connection.close()
                except (serial.SerialException, OSError):
                    pass
                print(f"[UNO] Input mode write failed: {error}")
                self._start_reconnect_loop()
                return False

        return True

    def sync_assistant_state(self, state, already_applied=False):
        animation = _ASSISTANT_STATE_ANIMATIONS.get(state)
        if animation is None:
            raise ValueError(f"Unknown assistant state: {state}")

        with self._state_lock:
            self._desired_animation = animation
            if already_applied:
                self._last_state_animation = animation
                return True

        return self._send_desired_animation()

    def _send_desired_animation(self):
        with self._write_lock:
            while True:
                with self._state_lock:
                    connection = self._serial
                    animation = self._desired_animation
                    if animation is None:
                        return True
                    if (
                        not self.connected
                        or connection is None
                        or not connection.is_open
                    ):
                        return False
                    if animation == self._last_state_animation:
                        return True

                command = f"ANIM:{animation}\n".encode("ascii")
                try:
                    written = connection.write(command)
                    if written != len(command):
                        raise serial.SerialTimeoutException(
                            "Incomplete animation state write"
                        )
                    connection.flush()
                except (serial.SerialException, OSError) as error:
                    with self._state_lock:
                        if self._serial is connection:
                            self._serial = None
                            self.connected = False
                            self._last_state_animation = None
                            self.last_error = str(error)

                    try:
                        connection.close()
                    except (serial.SerialException, OSError):
                        pass

                    print(f"[UNO] Animation state write failed: {error}")
                    self._start_reconnect_loop()
                    return False

                with self._state_lock:
                    if self._serial is not connection:
                        return False
                    if self._desired_animation == animation:
                        self._last_state_animation = animation
                        return True
                    if self._desired_animation != self._last_state_animation:
                        self._last_state_animation = animation

    # --------------------------------------
    # CONNECTION
    # --------------------------------------

    def connect(self):
        with self._state_lock:
            if self._serial is not None and self._serial.is_open:
                return True

        try:
            connection = serial.Serial(
                self.port,
                self.baud_rate,
                timeout=0.5,
                write_timeout=1.0,
            )
            time.sleep(1.5)

        except (serial.SerialException, OSError) as error:
            with self._state_lock:
                self.connected = False
                self.last_error = str(error)
                self._last_input_mode = None

            print(f"[UNO] {self.port} unavailable: {error}")
            return False

        with self._state_lock:
            self._serial = connection
            self.connected = True
            self.last_error = None
            self._last_state_animation = None
            self._last_input_mode = None

        print(f"[UNO] Connected to {self.port} at {self.baud_rate} baud.")

        if self._reader_thread is None or not self._reader_thread.is_alive():
            self._reader_thread = threading.Thread(
                target=self._read_loop,
                daemon=True,
            )
            self._reader_thread.start()

        self._send_desired_animation()
        self._send_desired_input_mode()
        return True

    def disconnect(self):
        self._stop_event.set()

        with self._write_lock:
            with self._state_lock:
                connection = self._serial
                self._serial = None
                self.connected = False
                self._last_state_animation = None
                self._last_input_mode = None

            if connection is not None:
                try:
                    if connection.is_open:
                        connection.close()
                except (serial.SerialException, OSError):
                    pass

        if (
            self._reconnect_thread is not None
            and self._reconnect_thread.is_alive()
        ):
            self._reconnect_thread.join(timeout=1.0)

        print("[UNO] Disconnected.")

    def start(self):
        self._stop_event.clear()

        if not self.connect():
            self._start_reconnect_loop()

        return self.connected

    def _start_reconnect_loop(self):
        if (
            self._reconnect_thread is not None
            and self._reconnect_thread.is_alive()
        ):
            return

        self._reconnect_thread = threading.Thread(
            target=self._reconnect_loop,
            daemon=True,
        )
        self._reconnect_thread.start()

    def _reconnect_loop(self):
        while not self._stop_event.is_set():
            time.sleep(self.reconnect_interval)

            if self._stop_event.is_set():
                break

            with self._state_lock:
                already_connected = self.connected

            if not already_connected:
                self.connect()

    # --------------------------------------
    # SERIAL READER
    # --------------------------------------

    def _read_loop(self):
        while not self._stop_event.is_set():
            with self._state_lock:
                connection = self._serial

            if connection is None:
                break

            try:
                raw = connection.readline()

                if not raw:
                    continue

                line = raw.decode(
                    "utf-8",
                    errors="replace",
                ).strip()

                if line:
                    self._process_line(line)

            except (serial.SerialException, OSError) as error:
                with self._state_lock:
                    self.connected = False
                    self._serial = None
                    self._last_state_animation = None
                    self._last_input_mode = None
                    self.last_error = str(error)

                print(f"[UNO] Connection lost: {error}")

                try:
                    connection.close()
                except (serial.SerialException, OSError):
                    pass

                self._start_reconnect_loop()
                break

    # --------------------------------------
    # MESSAGE PROCESSING
    # --------------------------------------

    def _process_line(self, line):
        try:
            message = json.loads(line)

        except json.JSONDecodeError:
            with self._state_lock:
                self.last_error = "Malformed JSON from UNO"
                self.last_message = line

            print(f"[UNO] Malformed JSON: {line}")
            return

        if not isinstance(message, dict) or "type" not in message:
            with self._state_lock:
                self.last_error = "Invalid UNO message"

            return

        message_type = message["type"]

        telemetry_callback = None
        event_callback = None
        telemetry_copy = None
        event_copy = None

        with self._state_lock:
            self.last_message = message
            self._last_update = time.time()
            self.last_error = None

            if message_type == "telemetry":

                self.last_telemetry = {
                    "ultrasonic_1_cm": message.get("ultrasonic_1_cm"),
                    "ultrasonic_2_cm": message.get("ultrasonic_2_cm"),
                    "temperature_c": message.get("temperature_c"),
                    "humidity_percent": message.get("humidity_percent"),
                    "light_level": message.get("light_level"),

                    "ultrasonic_1_valid": bool(
                        message.get("ultrasonic_1_valid", False)
                    ),

                    "ultrasonic_2_valid": bool(
                        message.get("ultrasonic_2_valid", False)
                    ),

                    "dht_valid": bool(
                        message.get("dht_valid", False)
                    ),
                }

                telemetry_copy = dict(self.last_telemetry)
                telemetry_callback = self._telemetry_callback

            elif message_type == "event":

                self.last_event = message
                event_copy = dict(message)
                event_callback = self._event_callback

            elif message_type == "ack":
                self.last_ack = message

            elif message_type == "error":
                self.last_error_message = message

            elif message_type == "status":
                pass

        # Run callbacks outside the lock.
        if telemetry_callback is not None:
            try:
                telemetry_callback(telemetry_copy)
            except Exception as error:
                print(f"[UNO] Telemetry callback error: {error}")

        if event_callback is not None:
            try:
                event_callback(event_copy)
            except Exception as error:
                print(f"[UNO] Event callback error: {error}")

    # --------------------------------------
    # STATUS
    # --------------------------------------

    def get_status(self):
        with self._state_lock:
            return {
                "port": self.port,
                "baud_rate": self.baud_rate,
                "connected": self.connected,
                "last_error": self.last_error,

                "last_message": (
                    dict(self.last_message)
                    if isinstance(self.last_message, dict)
                    else self.last_message
                ),

                "telemetry": (
                    dict(self.last_telemetry)
                    if self.last_telemetry
                    else None
                ),

                "last_event": (
                    dict(self.last_event)
                    if self.last_event
                    else None
                ),

                "last_ack": (
                    dict(self.last_ack)
                    if self.last_ack
                    else None
                ),

                "last_error_message": (
                    dict(self.last_error_message)
                    if self.last_error_message
                    else None
                ),
            }

    # --------------------------------------
    # SENSOR ACCESS
    # --------------------------------------

    def get_distance(self):
        with self._state_lock:
            if not self.last_telemetry:
                return None

            if not self.last_telemetry["ultrasonic_1_valid"]:
                return None

            return self.last_telemetry["ultrasonic_1_cm"]

    def get_sensor_data(self):
        with self._state_lock:
            if not self.last_telemetry:
                return None

            return dict(self.last_telemetry)


# ==========================================
# GLOBAL UNO CONTROLLER
# ==========================================

UNO_INSTANCE = UnoController()


def connect_uno(port=None, baud_rate=115200):
    if port is None:
        port = os.environ.get("CYBERDECK_UNO_PORT", "COM10")

    if (
        UNO_INSTANCE.port != port
        or UNO_INSTANCE.baud_rate != baud_rate
    ):
        UNO_INSTANCE.port = port
        UNO_INSTANCE.baud_rate = baud_rate

    return UNO_INSTANCE.start()


def disconnect_uno():
    return UNO_INSTANCE.disconnect()


def get_uno_status():
    return UNO_INSTANCE.get_status()


def get_distance():
    return UNO_INSTANCE.get_distance()


def get_sensor_data():
    return UNO_INSTANCE.get_sensor_data()