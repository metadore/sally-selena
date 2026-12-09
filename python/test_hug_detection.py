import unittest
from unittest.mock import Mock

from hug_detection import (
    HUG_ANIMATION_DURATION_MS,
    HUG_RESPONSES,
    HugDetector,
    queue_hug_response,
    resolve_hug_return_state,
)


def telemetry(sensor_1=100.0, sensor_2=100.0, valid_1=True, valid_2=True):
    return {
        "ultrasonic_1_cm": sensor_1,
        "ultrasonic_1_valid": valid_1,
        "ultrasonic_2_cm": sensor_2,
        "ultrasonic_2_valid": valid_2,
    }


class TestHugDetector(unittest.TestCase):
    def test_sensor_one_triggers_rejection_response(self):
        detector = HugDetector()
        self.assertEqual(detector.update(telemetry(sensor_1=19), now=1), 1)
        self.assertEqual(HUG_RESPONSES[1], ("NO_HUG", "No hug!"))
        self.assertEqual(HUG_ANIMATION_DURATION_MS, 2000)

    def test_sensor_two_triggers_affection_response(self):
        detector = HugDetector()
        self.assertEqual(detector.update(telemetry(sensor_2=20), now=1), 2)
        self.assertEqual(HUG_RESPONSES[2], ("LOVE_HUG", "I love hugs!"))
        self.assertEqual(HUG_ANIMATION_DURATION_MS, 2000)

    def test_sensor_one_dispatches_response_to_tts(self):
        requests = []

        accepted, message, error = queue_hug_response(
            1,
            lambda text: requests.append(text) or True,
        )

        self.assertTrue(accepted)
        self.assertEqual(message, "No hug!")
        self.assertIsNone(error)
        self.assertEqual(requests, ["No hug!"])

    def test_sensor_two_dispatches_response_to_tts(self):
        requests = []

        accepted, message, error = queue_hug_response(
            2,
            lambda text: requests.append(text) or True,
        )

        self.assertTrue(accepted)
        self.assertEqual(message, "I love hugs!")
        self.assertIsNone(error)
        self.assertEqual(requests, ["I love hugs!"])

    def test_tts_rejection_and_shutdown_errors_are_reported(self):
        rejected = queue_hug_response(1, lambda text: False)
        self.assertEqual(
            rejected,
            (False, "No hug!", "TTS worker did not accept the request"),
        )

        def closed_worker(text):
            raise RuntimeError("TTS worker is shutting down.")

        failed = queue_hug_response(2, closed_worker)
        self.assertEqual(
            failed,
            (False, "I love hugs!", "TTS worker is shutting down."),
        )

    def test_unsupported_sensor_does_not_dispatch_speech(self):
        say = Mock(return_value=True)
        result = queue_hug_response(3, say)
        self.assertFalse(result[0])
        self.assertIsNone(result[1])
        self.assertIn("Unsupported sensor", result[2])
        say.assert_not_called()

    def test_staying_in_range_does_not_repeat(self):
        detector = HugDetector(cooldown_seconds=0)
        self.assertEqual(detector.update(telemetry(sensor_1=10), now=1), 1)
        self.assertIsNone(detector.update(telemetry(sensor_1=8), now=5))

    def test_cooldown_requires_a_new_entry_after_expiry(self):
        detector = HugDetector(cooldown_seconds=3)
        self.assertEqual(detector.update(telemetry(sensor_1=10), now=1), 1)
        self.assertIsNone(detector.update(telemetry(sensor_1=100), now=2))
        self.assertIsNone(detector.update(telemetry(sensor_1=10), now=3))
        self.assertIsNone(detector.update(telemetry(sensor_1=10), now=5))
        self.assertIsNone(detector.update(telemetry(sensor_1=100), now=5.1))
        self.assertEqual(detector.update(telemetry(sensor_1=10), now=5.2), 1)

    def test_invalid_readings_do_not_trigger_or_rearm(self):
        detector = HugDetector(cooldown_seconds=0)
        self.assertIsNone(
            detector.update(telemetry(sensor_1=10, valid_1=False), now=1)
        )
        self.assertEqual(detector.update(telemetry(sensor_1=10), now=2), 1)
        self.assertIsNone(
            detector.update(telemetry(sensor_1=None, valid_1=False), now=3)
        )
        self.assertIsNone(detector.update(telemetry(sensor_1=10), now=4))
        self.assertIsNone(detector.update(telemetry(sensor_1=500), now=5))
        self.assertIsNone(detector.update(telemetry(sensor_1=10), now=6))
        self.assertIsNone(detector.update(telemetry(sensor_1=100), now=7))
        self.assertEqual(detector.update(telemetry(sensor_1=10), now=8), 1)

    def test_simultaneous_entries_choose_sensor_one_once(self):
        detector = HugDetector(cooldown_seconds=0)
        self.assertEqual(
            detector.update(telemetry(sensor_1=15, sensor_2=15), now=1),
            1,
        )
        self.assertIsNone(
            detector.update(telemetry(sensor_1=15, sensor_2=15), now=5)
        )
        self.assertIsNone(
            detector.update(telemetry(sensor_1=15, sensor_2=100), now=6)
        )
        self.assertEqual(
            detector.update(telemetry(sensor_1=15, sensor_2=15), now=7),
            2,
        )

    def test_threshold_and_cooldown_are_validated(self):
        with self.assertRaises(ValueError):
            HugDetector(threshold_cm=1)
        with self.assertRaises(ValueError):
            HugDetector(threshold_cm=float("nan"))
        with self.assertRaises(ValueError):
            HugDetector(cooldown_seconds=-1)

    def test_return_state_restores_only_if_hug_interaction_is_still_current(self):
        previous = ("IDLE", "Previously selected base state")
        self.assertEqual(
            resolve_hug_return_state(previous, 12, "SPEAKING", 12),
            previous,
        )
        self.assertIsNone(
            resolve_hug_return_state(previous, 12, "LISTENING", 13)
        )
        self.assertIsNone(
            resolve_hug_return_state(previous, 12, "SPEAKING", 14)
        )


if __name__ == "__main__":
    unittest.main()
