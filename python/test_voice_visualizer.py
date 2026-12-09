import threading
import time
import unittest

from esp32_protocol import (
    ESP32SerialWriter,
    animation_command_for_state,
    audio_level_command,
)
from speech_visualizer import SpeechProgressVisualizer


class TestESP32Protocol(unittest.TestCase):
    def test_animation_state_transitions(self):
        states = ["IDLE", "LISTENING", "THINKING", "SPEAKING", "IDLE"]
        class FakeConnection:
            is_open = True

            def __init__(self):
                self.lines = []

            def write(self, data):
                self.lines.append(data)

            def flush(self):
                pass

        connection = FakeConnection()
        writer = ESP32SerialWriter(lambda: connection, lambda error: None)
        commands = [animation_command_for_state(state) for state in states]
        for command in commands:
            self.assertTrue(writer.send_line(command))
        self.assertTrue(writer.send_line(audio_level_command(128)))
        self.assertEqual(
            connection.lines,
            [
                b"ANIM:IDLE\n",
                b"ANIM:LISTENING\n",
                b"ANIM:THINKING\n",
                b"ANIM:SPEAKING\n",
                b"ANIM:IDLE\n",
                b"LEVEL:128\n",
            ],
        )
        self.assertEqual(animation_command_for_state("TRANSCRIBING"), "ANIM:THINKING")
        self.assertEqual(animation_command_for_state("SLEEPING"), "ANIM:IDLE")
        self.assertEqual(animation_command_for_state("SURPRISED"), "ANIM:IDLE")

    def test_audio_level_is_compact_and_clamped(self):
        self.assertEqual(audio_level_command(-10), "LEVEL:0")
        self.assertEqual(audio_level_command(128), "LEVEL:128")
        self.assertEqual(audio_level_command(300), "LEVEL:255")

    def test_writer_handles_disconnect_and_recovers(self):
        class FakeConnection:
            is_open = True

            def __init__(self):
                self.fail = True
                self.lines = []

            def write(self, data):
                if self.fail:
                    raise OSError("serial disconnected")
                self.lines.append(data)

            def flush(self):
                pass

        connection = FakeConnection()
        errors = []
        writer = ESP32SerialWriter(lambda: connection, errors.append)
        self.assertFalse(writer.send_line("LEVEL:80", wait=False))
        self.assertFalse(writer.send_line("LEVEL:90", wait=False))
        self.assertEqual(len(errors), 1)

        connection.fail = False
        self.assertTrue(writer.send_line("ANIM:SPEAKING"))
        self.assertEqual(connection.lines, [b"ANIM:SPEAKING\n"])

    def test_writer_rejects_multiline_commands(self):
        writer = ESP32SerialWriter(lambda: None, lambda error: None)
        with self.assertRaises(ValueError):
            writer.send_line("ANIM:SPEAKING\nDISPLAY:unexpected")


class TestSpeechProgressVisualizer(unittest.TestCase):
    def test_emits_progress_levels_and_resets_to_zero(self):
        levels = []
        levels_lock = threading.Lock()

        def send_level(level):
            with levels_lock:
                levels.append(level)

        visualizer = SpeechProgressVisualizer(
            send_level=send_level,
            on_error=self.fail,
            interval=0.01,
        )
        try:
            visualizer.start("This is an approximate speech progress test.")
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline:
                with levels_lock:
                    if len(levels) >= 3:
                        break
                time.sleep(0.005)

            visualizer.stop()
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline:
                with levels_lock:
                    if levels and levels[-1] == 0:
                        break
                time.sleep(0.005)

            with levels_lock:
                self.assertGreaterEqual(len(levels), 4)
                self.assertTrue(all(0 <= level <= 255 for level in levels))
                self.assertEqual(levels[-1], 0)
                self.assertGreater(len(set(levels[:-1])), 1)
        finally:
            visualizer.close()
