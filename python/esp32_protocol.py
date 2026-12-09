import threading


_ANIMATION_MODES = {
    "IDLE": "IDLE",
    "LISTENING": "LISTENING",
    "THINKING": "THINKING",
    "TRANSCRIBING": "THINKING",
    "SPEAKING": "SPEAKING",
    "SLEEPING": "IDLE",
    "SURPRISED": "IDLE",
    "ERROR": "IDLE",
    "DISCONNECTED": "IDLE",
}


def animation_command_for_state(state):
    mode = _ANIMATION_MODES.get(state)
    if mode is None:
        return None
    return f"ANIM:{mode}"


def audio_level_command(level):
    return f"LEVEL:{max(0, min(255, int(level)))}"


def parse_button_duration(line):
    if line == "NOVA STATE CHANGED":
        return 0
    if not isinstance(line, str) or not line.startswith("BUTTON:"):
        return None
    value = line[len("BUTTON:"):]
    if not value.isascii() or not value.isdecimal():
        return None
    duration = int(value)
    if duration > 60000:
        return None
    return duration


class ESP32SerialWriter:
    def __init__(self, connection_provider, on_error):
        self._connection_provider = connection_provider
        self._on_error = on_error
        self._lock = threading.Lock()
        self._error_reported = False

    def send_line(self, command, wait=True):
        if "\n" in command or "\r" in command:
            raise ValueError("ESP32 serial commands must be single-line.")

        if not self._lock.acquire(blocking=wait):
            return False
        try:
            connection = self._connection_provider()
            if connection is None or not connection.is_open:
                return False
            connection.write((command + "\n").encode("utf-8"))
            connection.flush()
            self._error_reported = False
            return True
        except OSError as error:
            if not self._error_reported:
                self._on_error(error)
                self._error_reported = True
            return False
        finally:
            self._lock.release()
