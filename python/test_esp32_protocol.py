import unittest

from esp32_protocol import parse_button_duration


class TestEsp32ButtonProtocol(unittest.TestCase):
    def test_parses_duration_reported_on_release(self):
        self.assertEqual(parse_button_duration("BUTTON:1999"), 1999)
        self.assertEqual(parse_button_duration("BUTTON:2000"), 2000)

    def test_legacy_press_line_is_a_short_press(self):
        self.assertEqual(parse_button_duration("NOVA STATE CHANGED"), 0)

    def test_ignores_malformed_or_unbounded_durations(self):
        for line in (
            "BUTTON:",
            "BUTTON:-1",
            "BUTTON:two",
            "BUTTON:60001",
            "OTHER:100",
            None,
        ):
            with self.subTest(line=line):
                self.assertIsNone(parse_button_duration(line))


if __name__ == "__main__":
    unittest.main()
