import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import api_server
from fastapi.testclient import TestClient


class FakeUno:
    def __init__(self, status, distance=None):
        self.status = status
        self.distance = distance

    def get_status(self):
        return self.status

    def get_distance(self):
        return self.distance


class TestUnoApi(unittest.TestCase):
    def setUp(self):
        self.original_nova = api_server.nova

    def tearDown(self):
        api_server.nova = self.original_nova

    def set_uno(self, uno):
        api_server.nova = SimpleNamespace(uno=uno)

    def test_status_reports_selena_identity_and_ready_message(self):
        api_server.nova = SimpleNamespace(
            nova=None,
            NOVA_STATE="IDLE",
            NOVA_STATE_MESSAGE="Hi, I'm SELENA. What can I help you with?",
            MODEL="nova-phi3",
            PORT="COM9",
            uno=FakeUno({"connected": False}),
            OLLAMA_URL="http://localhost:11434",
            conversation=[],
        )

        result = api_server.status()

        self.assertEqual(result["name"], "SELENA")
        self.assertEqual(
            result["message"],
            "Hi, I'm SELENA. What can I help you with?",
        )
        self.assertEqual(result["model"], "nova-phi3")
        self.assertIsNone(result["mode"])

    def test_status_includes_central_mode_state_when_available(self):
        class FakeModeManager:
            def snapshot(self):
                return {
                    "mode": "MORSE_CODE",
                    "selecting": False,
                    "selected_mode": "MORSE_CODE",
                }

        api_server.nova = SimpleNamespace(
            nova=None,
            NOVA_STATE="IDLE",
            NOVA_STATE_MESSAGE="Hi, I'm SELENA. What can I help you with?",
            MODEL="nova-phi3",
            PORT="COM9",
            uno=FakeUno({"connected": False}),
            OLLAMA_URL="http://localhost:11434",
            conversation=[],
            mode_manager=FakeModeManager(),
        )

        self.assertEqual(api_server.status()["mode"]["mode"], "MORSE_CODE")

    def test_sensors_returns_complete_telemetry_and_button_event(self):
        telemetry = {
            "ultrasonic_1_cm": 25.4,
            "ultrasonic_2_cm": 31.2,
            "temperature_c": 22.5,
            "humidity_percent": 48.0,
            "light_level": 512,
            "ultrasonic_1_valid": True,
            "ultrasonic_2_valid": True,
            "dht_valid": True,
        }
        last_event = {
            "type": "event",
            "event": "button",
            "button": "main",
            "pressed": True,
        }
        self.set_uno(FakeUno({
            "connected": True,
            "telemetry": telemetry,
            "last_event": last_event,
        }))

        self.assertEqual(
            api_server.uno_sensors(),
            {
                "connected": True,
                "telemetry": telemetry,
                "last_event": last_event,
            },
        )

    def test_sensors_handles_missing_telemetry_and_event(self):
        self.set_uno(FakeUno({"connected": False}))
        self.assertEqual(
            api_server.uno_sensors(),
            {
                "connected": False,
                "telemetry": None,
                "last_event": None,
            },
        )

    def test_distance_keeps_legacy_response_shape(self):
        self.set_uno(FakeUno({"connected": True}, distance=25.4))
        self.assertEqual(
            api_server.uno_distance(),
            {
                "connected": True,
                "distance_cm": 25.4,
                "sensor_valid": True,
            },
        )

    def test_sensor_routes_are_get_and_servo_route_is_removed(self):
        routes = {
            route.path: getattr(route, "methods", set())
            for route in api_server.app.routes
        }
        self.assertIn("GET", routes["/api/uno/distance"])
        self.assertIn("GET", routes["/api/uno/sensors"])
        self.assertNotIn("/api/uno/servo", routes)

    def test_root_serves_the_cyberdeck_dashboard(self):
        response = TestClient(api_server.app).get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("SELENA | Cyberdeck", response.text)
        self.assertIn('data-cyberdeck-ui="selena-dashboard"', response.text)
        self.assertIn('id="conversation"', response.text)

    def test_ui_static_mount_serves_the_dashboard_file(self):
        response = TestClient(api_server.app).get("/ui/code.html")

        self.assertEqual(response.status_code, 200)
        self.assertIn("MAX7219", response.text)
        self.assertIn("MORSE CODE", response.text)

    def test_ui_static_mount_serves_the_local_selena_avatar(self):
        response = TestClient(api_server.app).get("/ui/assets/selena-avatar.png")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/png")
        self.assertTrue(response.content.startswith(b"\x89PNG\r\n\x1a\n"))

class TestChatApi(unittest.TestCase):
    def setUp(self):
        self.original_nova = api_server.nova
        self.process_message = Mock(return_value="Hello from SELENA.")
        api_server.nova = SimpleNamespace(
            voice_session_lock=threading.Lock(),
            process_message=self.process_message,
        )

    def tearDown(self):
        api_server.nova = self.original_nova

    def test_chat_accepts_message_and_returns_selena_answer(self):
        response = TestClient(api_server.app).post(
            "/api/chat",
            json={"message": "Hello"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "ok": True,
            "message": "Hello",
            "answer": "Hello from SELENA.",
        })
        self.process_message.assert_called_once_with("Hello")


if __name__ == "__main__":
    unittest.main()
