import contextlib
import io
import os
import unittest
from unittest.mock import Mock, patch

from uno_controller import UnoController


class TestUnoController(unittest.TestCase):
    def setUp(self):
        self.controller = UnoController(port="COM10")

    def tearDown(self):
        self.controller.disconnect()

    def test_parse_valid_telemetry(self):
        self.controller._process_line(
            '{"type":"telemetry","ultrasonic_1_cm":25.4,'
            '"ultrasonic_2_cm":31.2,"temperature_c":22.5,'
            '"humidity_percent":48.0,"light_level":512,'
            '"ultrasonic_1_valid":true,"ultrasonic_2_valid":true,'
            '"dht_valid":true}'
        )
        status = self.controller.get_status()
        self.assertEqual(status["telemetry"], {
            "ultrasonic_1_cm": 25.4,
            "ultrasonic_2_cm": 31.2,
            "temperature_c": 22.5,
            "humidity_percent": 48.0,
            "light_level": 512,
            "ultrasonic_1_valid": True,
            "ultrasonic_2_valid": True,
            "dht_valid": True,
        })
        self.assertEqual(self.controller.get_distance(), 25.4)

    def test_parse_invalid_distance(self):
        self.controller._process_line(
            '{"type":"telemetry","ultrasonic_1_cm":null,'
            '"ultrasonic_2_cm":null,"temperature_c":null,'
            '"humidity_percent":null,"light_level":0,'
            '"ultrasonic_1_valid":false,"ultrasonic_2_valid":false,'
            '"dht_valid":false}'
        )
        self.assertIsNone(self.controller.get_distance())

    def test_parse_button_event(self):
        self.controller._process_line(
            '{"type":"event","event":"button","button":"main","pressed":true}'
        )
        self.assertEqual(
            self.controller.get_status()["last_event"],
            {
                "type": "event",
                "event": "button",
                "button": "main",
                "pressed": True,
            },
        )

    def test_malformed_json_handling(self):
        self.controller._process_line("{broken")
        status = self.controller.get_status()
        self.assertEqual(status["last_error"], "Malformed JSON from UNO")

    def test_invalid_message_structure(self):
        self.controller._process_line("[]")
        status = self.controller.get_status()
        self.assertEqual(status["last_error"], "Invalid UNO message")

    def test_connection_failure_handling(self):
        controller = UnoController(
            port="COM_UNAVAILABLE_TEST",
            reconnect_interval=60,
        )
        self.assertFalse(controller.connect())
        status = controller.get_status()
        self.assertFalse(status["connected"])
        self.assertTrue(status["last_error"])

    def test_default_port_uses_environment(self):
        with patch.dict(os.environ, {"CYBERDECK_UNO_PORT": "COM_CONFIGURED_TEST"}):
            controller = UnoController()
        self.assertEqual(controller.port, "COM_CONFIGURED_TEST")

        with patch.dict(os.environ, {}, clear=True):
            controller = UnoController()
        self.assertEqual(controller.port, "COM10")

    def test_connection_error_reports_configured_port(self):
        controller = UnoController(port="COM_CUSTOM_TEST")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertFalse(controller.connect())
        self.assertIn("[UNO] COM_CUSTOM_TEST unavailable:", output.getvalue())

    def test_send_animation_uses_connected_serial_port(self):
        connection = Mock()
        connection.is_open = True
        connection.write.side_effect = lambda payload: len(payload)
        self.controller._serial = connection
        self.controller.connected = True

        self.assertTrue(self.controller.send_animation("selena_idle"))

        connection.write.assert_called_once_with(b"ANIM:IDLE\n")
        connection.flush.assert_called_once_with()

    def test_send_animation_normalizes_squid_prefix(self):
        connection = Mock()
        connection.is_open = True
        connection.write.side_effect = lambda payload: len(payload)
        self.controller._serial = connection
        self.controller.connected = True

        self.assertTrue(self.controller.send_animation("SQUID_RED_LIGHT"))

        connection.write.assert_called_once_with(b"ANIM:RED_LIGHT\n")

    def test_hug_animation_commands_restore_the_selected_base_animation(self):
        connection = Mock()
        connection.is_open = True
        connection.write.side_effect = lambda payload: len(payload)
        self.controller._serial = connection
        self.controller.connected = True

        self.controller.sync_assistant_state("IDLE")
        self.controller.send_animation("NO_HUG")
        self.controller.sync_assistant_state("IDLE")
        self.controller.send_animation("LOVE_HUG")
        self.controller.sync_assistant_state("IDLE")

        self.assertEqual(
            [call.args[0] for call in connection.write.call_args_list],
            [
                b"ANIM:IDLE\n",
                b"ANIM:NO_HUG\n",
                b"ANIM:IDLE\n",
                b"ANIM:LOVE_HUG\n",
                b"ANIM:IDLE\n",
            ],
        )

    def test_send_animation_emits_required_commands_as_newline_terminated_lines(self):
        connection = Mock()
        connection.is_open = True
        connection.write.side_effect = lambda payload: len(payload)
        self.controller._serial = connection
        self.controller.connected = True

        names = (
            "RED_LIGHT",
            "GREEN_LIGHT",
            "DOLL_STARE",
            "CIRCLE_SYMBOL",
            "ELIMINATED",
            "SURVIVAL",
        )

        for name in names:
            with self.subTest(name=name):
                self.assertTrue(self.controller.send_animation(name))

        self.assertEqual(
            [call.args[0] for call in connection.write.call_args_list],
            [f"ANIM:{name}\n".encode("ascii") for name in names],
        )

    def test_send_animation_rejects_unknown_names(self):
        with self.assertRaises(ValueError):
            self.controller.send_animation("not_an_animation")

    def test_send_animation_requires_connection(self):
        with self.assertRaises(RuntimeError):
            self.controller.send_animation("RED_LIGHT")

    def test_send_animation_reports_serial_write_errors(self):
        connection = Mock()
        connection.is_open = True
        connection.write.side_effect = OSError("serial write failed")
        self.controller._serial = connection
        self.controller.connected = True

        with self.assertRaises(RuntimeError):
            self.controller.send_animation("RED_LIGHT")

        self.assertEqual(
            self.controller.get_status()["last_error"],
            "serial write failed",
        )

    def test_mode_animation_is_replayed_after_reconnection(self):
        connection = Mock()
        connection.is_open = True
        connection.write.side_effect = lambda payload: len(payload)
        self.controller._serial = connection
        self.controller.connected = True

        self.assertTrue(self.controller.set_mode_animation("RED_LIGHT"))
        self.assertTrue(self.controller.set_input_mode("MORSE"))

        self.assertEqual(
            connection.write.call_args_list[-2].args[0],
            b"ANIM:RED_LIGHT\n",
        )
        self.assertEqual(
            connection.write.call_args_list[-1].args[0],
            b"MODE:MORSE\n",
        )

    def test_input_mode_is_validated_and_retained_when_disconnected(self):
        self.assertFalse(self.controller.set_input_mode("MORSE"))
        self.assertEqual(self.controller._desired_input_mode, "MORSE")
        with self.assertRaises(ValueError):
            self.controller.set_input_mode("SQUID_GAME")

    def test_remote_input_mode_suppresses_duplicate_protocol_writes(self):
        connection = Mock()
        connection.is_open = True
        connection.write.side_effect = lambda payload: len(payload)
        self.controller._serial = connection
        self.controller.connected = True

        self.assertTrue(self.controller.set_input_mode("REMOTE"))
        self.assertTrue(self.controller.set_input_mode("REMOTE"))
        connection.write.assert_called_once_with(b"MODE:REMOTE\n")

    def test_status_exposes_animation_acknowledgements_and_errors(self):
        self.controller._process_line(
            '{"type":"ack","command":"ANIM","animation":"RED_LIGHT",'
            '"status":"started"}'
        )
        self.controller._process_line(
            '{"type":"error","command":"ANIM","message":"unknown animation"}'
        )

        status = self.controller.get_status()
        self.assertEqual(status["last_ack"]["animation"], "RED_LIGHT")
        self.assertEqual(
            status["last_error_message"]["message"],
            "unknown animation",
        )

if __name__ == "__main__":
    unittest.main()
