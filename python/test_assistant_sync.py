import ast
import threading
import time
import unittest
from pathlib import Path
from time import sleep as real_sleep
from unittest.mock import Mock, patch

import serial

from button_events import is_uno_surprise_event, run_uno_button_action_if_idle
from uno_controller import UnoController


class FakeSerialConnection:
    def __init__(self):
        self.is_open = True
        self.lines = []
        self._closed = threading.Event()
        self._failed = threading.Event()

    def write(self, data):
        if not self.is_open:
            raise serial.SerialException("serial connection is closed")
        self.lines.append(data)
        return len(data)

    def flush(self):
        pass

    def readline(self):
        if self._failed.wait(0.01):
            raise OSError("serial connection lost")
        return b""

    def fail_read(self):
        self._failed.set()

    def close(self):
        self.is_open = False
        self._closed.set()


class TestUnoAssistantStateSync(unittest.TestCase):
    def setUp(self):
        self.controller = UnoController()
        self.connection = Mock()
        self.connection.is_open = True
        self.connection.lines = []
        self.connection.write.side_effect = (
            lambda data: self.connection.lines.append(data) or len(data)
        )
        self.controller._serial = self.connection
        self.controller.connected = True

    def test_voice_state_sequence_sends_expected_animation_commands(self):
        states = ("IDLE", "LISTENING", "THINKING", "SPEAKING", "IDLE")

        for state in states:
            self.assertTrue(self.controller.sync_assistant_state(state))

        self.assertEqual(
            self.connection.lines,
            [f"ANIM:{state}\n".encode("ascii") for state in states],
        )

    def test_sleeping_and_surprised_states_are_supported(self):
        self.controller.sync_assistant_state("SLEEPING")
        self.controller.sync_assistant_state("SURPRISED")

        self.assertEqual(
            self.connection.lines,
            [b"ANIM:SLEEPING\n", b"ANIM:SURPRISED\n"],
        )

    def test_repeated_states_do_not_duplicate_serial_commands(self):
        for state in ("IDLE", "IDLE", "LISTENING", "LISTENING", "IDLE"):
            self.controller.sync_assistant_state(state)

        self.assertEqual(
            self.connection.lines,
            [b"ANIM:IDLE\n", b"ANIM:LISTENING\n", b"ANIM:IDLE\n"],
        )

    def test_locally_applied_button_animation_is_not_resent(self):
        self.controller.sync_assistant_state("IDLE")
        self.controller.sync_assistant_state(
            "SURPRISED",
            already_applied=True,
        )
        self.controller.sync_assistant_state("IDLE")

        self.assertEqual(
            self.connection.lines,
            [b"ANIM:IDLE\n", b"ANIM:IDLE\n"],
        )

    def test_latest_state_is_replayed_after_serial_reconnect(self):
        first_connection = FakeSerialConnection()
        second_connection = FakeSerialConnection()
        controller = UnoController(reconnect_interval=0.02)
        connections = [first_connection, second_connection]

        def sleep_without_startup_wait(duration):
            if duration != 1.5:
                real_sleep(duration)

        with (
            patch("uno_controller.serial.Serial", side_effect=connections),
            patch(
                "uno_controller.time.sleep",
                side_effect=sleep_without_startup_wait,
            ),
        ):
            try:
                self.assertFalse(controller.sync_assistant_state("IDLE"))
                self.assertTrue(controller.start())
                controller.sync_assistant_state("LISTENING")
                controller.sync_assistant_state("THINKING")
                controller.sync_assistant_state("SPEAKING")

                first_connection.fail_read()
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline:
                    if second_connection.lines:
                        break
                    real_sleep(0.01)

                self.assertEqual(
                    second_connection.lines,
                    [b"ANIM:SPEAKING\n", b"MODE:SELENA\n"],
                )
            finally:
                controller.disconnect()

    def test_selected_mode_animation_and_input_mode_replay_after_reconnect(self):
        first_connection = FakeSerialConnection()
        second_connection = FakeSerialConnection()
        controller = UnoController(reconnect_interval=0.02)
        connections = [first_connection, second_connection]

        def sleep_without_startup_wait(duration):
            if duration != 1.5:
                real_sleep(duration)

        with (
            patch("uno_controller.serial.Serial", side_effect=connections),
            patch(
                "uno_controller.time.sleep",
                side_effect=sleep_without_startup_wait,
            ),
        ):
            try:
                self.assertFalse(controller.set_mode_animation("RED_LIGHT"))
                self.assertFalse(controller.set_input_mode("MORSE"))
                self.assertTrue(controller.start())
                self.assertEqual(first_connection.lines, [
                    b"ANIM:RED_LIGHT\n",
                    b"MODE:MORSE\n",
                ])

                first_connection.fail_read()
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline:
                    if second_connection.lines:
                        break
                    real_sleep(0.01)

                self.assertEqual(second_connection.lines, [
                    b"ANIM:RED_LIGHT\n",
                    b"MODE:MORSE\n",
                ])
            finally:
                controller.disconnect()


class TestHugRestorationStartupOrder(unittest.TestCase):
    def test_hug_restore_display_callback_exists_before_uno_startup(self):
        source_path = Path(__file__).with_name("serial_bridge.py")
        module = ast.parse(source_path.read_text(encoding="utf-8"))
        statements = module.body

        def statement_index(predicate):
            return next(
                index
                for index, statement in enumerate(statements)
                if predicate(statement)
            )

        display_index = statement_index(
            lambda statement: isinstance(statement, ast.FunctionDef)
            and statement.name == "display_on_nova"
        )
        restore_index = statement_index(
            lambda statement: isinstance(statement, ast.FunctionDef)
            and statement.name == "_restore_hug_state"
        )
        uno_start_index = statement_index(
            lambda statement: isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Call)
            and isinstance(statement.value.func, ast.Attribute)
            and isinstance(statement.value.func.value, ast.Name)
            and statement.value.func.value.id == "uno"
            and statement.value.func.attr == "start"
        )

        self.assertLess(display_index, restore_index)
        self.assertLess(restore_index, uno_start_index)


class TestUnoButtonStateGuard(unittest.TestCase):
    def setUp(self):
        self.voice_session_lock = threading.Lock()
        self.state = "IDLE"
        self.actions = []

    def run_button(self, button, tts_active=False):
        def action(name):
            self.actions.append(name)
            self.state = "SURPRISED"

        return run_uno_button_action_if_idle(
            button,
            self.voice_session_lock,
            lambda: tts_active,
            lambda: self.state,
            action,
        )

    def test_idle_button_enters_surprised_and_rejects_repeated_press(self):
        self.assertTrue(self.run_button("main"))
        self.assertFalse(self.run_button("mode"))
        self.assertEqual(self.actions, ["main"])

    def test_mode_button_is_handled_when_assistant_returns_to_idle(self):
        self.state = "IDLE"
        self.assertTrue(self.run_button("mode"))
        self.assertEqual(self.actions, ["mode"])

    def test_buttons_do_not_start_surprise_during_assistant_interaction(self):
        self.state = "LISTENING"
        for button in ("main", "mode"):
            self.assertFalse(self.run_button(button))
        self.assertEqual(self.actions, [])

    def test_buttons_are_ignored_while_voice_session_or_tts_is_active(self):
        self.voice_session_lock.acquire()
        try:
            self.assertFalse(self.run_button("main"))
        finally:
            self.voice_session_lock.release()

        self.assertFalse(self.run_button("mode", tts_active=True))
        self.assertEqual(self.actions, [])

    def test_only_buttons_that_started_a_matrix_surprise_sync_state(self):
        self.assertTrue(is_uno_surprise_event({
            "event": "button",
            "button": "main",
            "pressed": True,
            "animation_applied": True,
        }))
        self.assertFalse(is_uno_surprise_event({
            "event": "button",
            "button": "mode",
            "pressed": True,
            "animation_applied": False,
        }))


if __name__ == "__main__":
    unittest.main()
