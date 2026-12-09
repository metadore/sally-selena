from collections import deque
import threading


MODES = ("SELENA", "SQUID_GAME", "MORSE_CODE", "MUSIC")
LONG_PRESS_MS = 2000
HIDDEN_SEQUENCE_WINDOW_SECONDS = 5.0
HIDDEN_CONFIRM_WINDOW_SECONDS = 2.0


class ModeManager:
    def __init__(
        self,
        on_mode_change=None,
        on_selection_change=None,
        long_press_ms=LONG_PRESS_MS,
    ):
        self._on_mode_change = on_mode_change or (lambda old, new: None)
        self._on_selection_change = (
            on_selection_change or (lambda selecting, selected: None)
        )
        self.long_press_ms = long_press_ms
        self._lock = threading.RLock()
        self._mode = "SELENA"
        self._selecting = False
        self._selected_mode = "SELENA"
        self._main_presses = deque()
        self._game_activation_expires = None

    @property
    def mode(self):
        with self._lock:
            return self._mode

    @property
    def selecting(self):
        with self._lock:
            return self._selecting

    @property
    def selected_mode(self):
        with self._lock:
            return self._selected_mode

    @property
    def assistant_hardware_active(self):
        with self._lock:
            return self._mode == "SELENA" and not self._selecting

    @property
    def allows_hug_detection(self):
        return self.assistant_hardware_active

    def snapshot(self):
        with self._lock:
            return {
                "mode": self._mode,
                "selecting": self._selecting,
                "selected_mode": self._selected_mode,
            }

    def set_mode(self, mode):
        normalized = self._normalize_mode(mode)
        with self._lock:
            old_mode = self._mode
            self._mode = normalized
            self._selecting = False
            self._selected_mode = normalized
            self._game_activation_expires = None
            self._main_presses.clear()
        if old_mode != normalized:
            self._on_mode_change(old_mode, normalized)
        self._on_selection_change(False, normalized)
        return old_mode != normalized

    def handle_esp32_button(self, duration_ms, now=None):
        if (
            isinstance(duration_ms, bool)
            or not isinstance(duration_ms, int)
            or duration_ms < 0
        ):
            return "invalid"

        long_press = duration_ms >= self.long_press_ms
        mode_change = None
        selection_update = None

        with self._lock:
            if self._selecting:
                if long_press:
                    old_mode = self._mode
                    new_mode = self._selected_mode
                    self._mode = new_mode
                    self._selecting = False
                    mode_change = (
                        (old_mode, new_mode)
                        if old_mode != new_mode
                        else None
                    )
                    selection_update = (False, new_mode)
                    result = "confirmed"
                else:
                    selected_index = MODES.index(self._selected_mode)
                    self._selected_mode = MODES[
                        (selected_index + 1) % len(MODES)
                    ]
                    selection_update = (True, self._selected_mode)
                    result = "cycled"
            elif long_press:
                old_mode = self._mode
                if old_mode != "SELENA":
                    self._mode = "SELENA"
                    mode_change = (old_mode, "SELENA")
                self._selecting = True
                self._selected_mode = "SELENA"
                selection_update = (True, "SELENA")
                result = "selection_started"
            elif self._mode == "SELENA":
                result = "voice_activation"
            else:
                result = "ignored"

        if mode_change is not None:
            self._on_mode_change(*mode_change)
        if selection_update is not None:
            self._on_selection_change(*selection_update)
        return result

    def handle_uno_button(self, button, now):
        if button not in ("main", "mode"):
            return "ignored"

        mode_change = None
        with self._lock:
            if self._selecting:
                return "ignored"

            if self._mode == "SQUID_GAME":
                if button == "mode":
                    self._mode = "SELENA"
                    self._selected_mode = "SELENA"
                    mode_change = ("SQUID_GAME", "SELENA")
                    result = "game_cancelled"
                else:
                    result = "game_main"
            elif self._mode == "MORSE_CODE":
                result = "morse_dot" if button == "main" else "morse_dash"
            elif self._mode != "SELENA":
                result = "ignored"
            else:
                if (
                    self._game_activation_expires is not None
                    and now > self._game_activation_expires
                ):
                    self._game_activation_expires = None
                    self._main_presses.clear()

                if button == "main":
                    while (
                        self._main_presses
                        and now - self._main_presses[0]
                        > HIDDEN_SEQUENCE_WINDOW_SECONDS
                    ):
                        self._main_presses.popleft()
                    self._main_presses.append(now)
                    if (
                        len(self._main_presses) >= 3
                        and self._game_activation_expires is None
                    ):
                        self._game_activation_expires = (
                            now + HIDDEN_CONFIRM_WINDOW_SECONDS
                        )
                    result = "normal"
                elif (
                    self._game_activation_expires is not None
                    and now <= self._game_activation_expires
                ):
                    self._mode = "SQUID_GAME"
                    self._selected_mode = "SQUID_GAME"
                    self._main_presses.clear()
                    self._game_activation_expires = None
                    mode_change = ("SELENA", "SQUID_GAME")
                    result = "game_started"
                else:
                    self._main_presses.clear()
                    self._game_activation_expires = None
                    result = "normal"

        if mode_change is not None:
            self._on_mode_change(*mode_change)
        return result

    @staticmethod
    def _normalize_mode(mode):
        if not isinstance(mode, str):
            raise ValueError(f"Unknown mode: {mode}")
        normalized = mode.strip().upper().replace(" ", "_")
        if normalized not in MODES:
            raise ValueError(f"Unknown mode: {mode}")
        return normalized
