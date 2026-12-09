from dataclasses import dataclass
import math
import time


MORSE_TO_CHARACTER = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E",
    "..-.": "F", "--.": "G", "....": "H", "..": "I", ".---": "J",
    "-.-": "K", ".-..": "L", "--": "M", "-.": "N", "---": "O",
    ".--.": "P", "--.-": "Q", ".-.": "R", "...": "S", "-": "T",
    "..-": "U", "...-": "V", ".--": "W", "-..-": "X", "-.--": "Y",
    "--..": "Z", ".----": "1", "..---": "2", "...--": "3",
    "....-": "4", ".....": "5", "-....": "6", "--...": "7",
    "---..": "8", "----.": "9", "-----": "0",
}


@dataclass(frozen=True)
class MorseEvent:
    kind: str
    value: str
    text: str


class MorseDecoder:
    def __init__(self, letter_gap_seconds=1.0, word_gap_seconds=3.0):
        if (
            isinstance(letter_gap_seconds, bool)
            or not isinstance(letter_gap_seconds, (int, float))
            or not math.isfinite(letter_gap_seconds)
            or letter_gap_seconds <= 0
        ):
            raise ValueError("Letter gap must be a positive number")
        if (
            isinstance(word_gap_seconds, bool)
            or not isinstance(word_gap_seconds, (int, float))
            or not math.isfinite(word_gap_seconds)
            or word_gap_seconds <= letter_gap_seconds
        ):
            raise ValueError("Word gap must be greater than the letter gap")

        self.letter_gap_seconds = float(letter_gap_seconds)
        self.word_gap_seconds = float(word_gap_seconds)
        self._symbols = []
        self._word = ""
        self._last_input_at = None

    @property
    def current_word(self):
        return self._word

    def press(self, button, now=None):
        symbol = {"main": ".", "mode": "-"}.get(button)
        if symbol is None:
            return []

        current_time = self._time(now)
        events = self.poll(current_time)
        self._symbols.append(symbol)
        self._last_input_at = current_time
        return events

    def poll(self, now=None):
        if self._last_input_at is None:
            return []
        current_time = self._time(now)
        elapsed = current_time - self._last_input_at
        if elapsed < 0:
            return []

        events = []
        if self._symbols and elapsed >= self.letter_gap_seconds:
            events.append(self._commit_letter())
        if self._word and elapsed >= self.word_gap_seconds:
            events.append(self._commit_word())
        return events

    def flush(self):
        events = []
        if self._symbols:
            events.append(self._commit_letter())
        if self._word:
            events.append(self._commit_word())
        self._last_input_at = None
        return events

    def reset(self):
        self._symbols.clear()
        self._word = ""
        self._last_input_at = None

    def _commit_letter(self):
        code = "".join(self._symbols)
        character = MORSE_TO_CHARACTER.get(code, "?")
        self._symbols.clear()
        self._word += character
        return MorseEvent("letter", character, self._word)

    def _commit_word(self):
        word = self._word
        self._word = ""
        self._last_input_at = None
        return MorseEvent("word", word, word)

    @staticmethod
    def _time(now):
        current_time = time.monotonic() if now is None else now
        if (
            isinstance(current_time, bool)
            or not isinstance(current_time, (int, float))
            or not math.isfinite(current_time)
        ):
            raise ValueError("Timestamp must be a finite number")
        return float(current_time)
