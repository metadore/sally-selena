"""Progress-based speech animation; it is not measured system audio.

The installed sounddevice 0.5.6 WASAPI settings expose no loopback option, so
this worker estimates speech progress instead of opening another audio stream.
"""

import math
import threading
import time


class SpeechProgressVisualizer:
    def __init__(self, send_level, on_error, interval=0.08):
        self._send_level = send_level
        self._on_error = on_error
        self._interval = interval
        self._condition = threading.Condition()
        self._active = False
        self._closed = False
        self._was_active = False
        self._started_at = 0.0
        self._estimated_duration = 1.0
        self._word_count = 1
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def start(self, text):
        word_count = max(1, len(text.split()))
        with self._condition:
            if self._closed:
                return
            self._word_count = word_count
            self._estimated_duration = max(0.65, word_count * 60.0 / 175.0)
            self._started_at = time.monotonic()
            self._active = True
            self._condition.notify()

    def stop(self):
        with self._condition:
            self._active = False
            self._condition.notify()

    def close(self):
        with self._condition:
            self._closed = True
            self._active = False
            self._condition.notify()
        if threading.current_thread() is not self._thread:
            self._thread.join()

    def _level_at(self, elapsed):
        progress = min(1.0, elapsed / self._estimated_duration)
        phase = elapsed * 2.0 * math.pi * 3.1 + self._word_count * 0.37
        pulse = (math.sin(phase) + 1.0) / 2.0
        return round(24 + 210 * pulse * (0.55 + 0.45 * progress))

    def _run(self):
        while True:
            level = None
            with self._condition:
                while (
                    not self._active
                    and not self._closed
                    and not self._was_active
                ):
                    self._condition.wait()
                if self._closed:
                    return

                if self._active:
                    elapsed = time.monotonic() - self._started_at
                    level = self._level_at(elapsed)
                    self._was_active = True
                    self._condition.wait(timeout=self._interval)
                else:
                    self._was_active = False
                    level = 0

            try:
                self._send_level(level)
            except Exception as error:
                self._on_error(error)
