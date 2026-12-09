import unittest

from mode_manager import ModeManager


class TestModeManager(unittest.TestCase):
    def setUp(self):
        self.changes = []
        self.selections = []
        self.manager = ModeManager(
            on_mode_change=lambda old, new: self.changes.append((old, new)),
            on_selection_change=lambda selecting, selected: (
                self.selections.append((selecting, selected))
            ),
        )

    def test_long_press_enters_selector_and_short_press_cycles(self):
        self.assertEqual(self.manager.handle_esp32_button(2000), "selection_started")
        self.assertEqual(self.manager.handle_esp32_button(100), "cycled")
        self.assertEqual(self.manager.selected_mode, "SQUID_GAME")
        self.assertEqual(
            self.selections,
            [(True, "SELENA"), (True, "SQUID_GAME")],
        )

    def test_long_press_confirms_selected_mode(self):
        self.manager.handle_esp32_button(2000)
        self.manager.handle_esp32_button(100)
        self.assertEqual(self.manager.handle_esp32_button(2000), "confirmed")
        self.assertEqual(self.manager.mode, "SQUID_GAME")
        self.assertEqual(self.changes, [("SELENA", "SQUID_GAME")])

    def test_short_press_in_selena_activates_voice_only(self):
        self.assertEqual(self.manager.handle_esp32_button(300), "voice_activation")
        self.assertEqual(self.manager.mode, "SELENA")

    def test_switching_from_game_opens_selena_selector_and_cleans_up(self):
        self.manager.set_mode("SQUID GAME")
        self.assertEqual(self.manager.handle_esp32_button(2100), "selection_started")
        self.assertEqual(self.manager.mode, "SELENA")
        self.assertEqual(
            self.changes,
            [("SELENA", "SQUID_GAME"), ("SQUID_GAME", "SELENA")],
        )

    def test_hidden_activation_requires_three_main_presses_then_mode(self):
        for timestamp in (1.0, 2.0, 5.9):
            self.assertEqual(
                self.manager.handle_uno_button("main", timestamp),
                "normal",
            )
        self.assertEqual(
            self.manager.handle_uno_button("mode", 7.8),
            "game_started",
        )
        self.assertEqual(self.manager.mode, "SQUID_GAME")

    def test_hidden_activation_expires_outside_sequence_windows(self):
        for timestamp in (0.0, 1.0, 2.0):
            self.manager.handle_uno_button("main", timestamp)
        self.assertEqual(
            self.manager.handle_uno_button("mode", 4.1),
            "normal",
        )
        self.assertEqual(self.manager.mode, "SELENA")

    def test_fresh_hidden_activation_works_after_expiry_without_mode_press(self):
        for timestamp in (0.0, 0.5, 1.0):
            self.manager.handle_uno_button("main", timestamp)

        for timestamp in (5.1, 5.6, 6.1):
            self.manager.handle_uno_button("main", timestamp)

        self.assertEqual(
            self.manager.handle_uno_button("mode", 7.9),
            "game_started",
        )
        self.assertEqual(self.manager.mode, "SQUID_GAME")

    def test_mode_button_after_confirmation_window_does_not_start_game(self):
        for timestamp in (0.0, 0.5, 1.0):
            self.manager.handle_uno_button("main", timestamp)

        self.assertEqual(
            self.manager.handle_uno_button("mode", 3.1),
            "normal",
        )
        self.assertEqual(self.manager.mode, "SELENA")

    def test_mode_button_cancels_game_and_morse_receives_both_buttons(self):
        self.manager.set_mode("SQUID_GAME")
        self.assertEqual(
            self.manager.handle_uno_button("mode", 0),
            "game_cancelled",
        )
        self.manager.set_mode("MORSE_CODE")
        self.assertEqual(
            self.manager.handle_uno_button("main", 1),
            "morse_dot",
        )
        self.assertEqual(
            self.manager.handle_uno_button("mode", 2),
            "morse_dash",
        )

    def test_unknown_modes_are_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.set_mode("UNKNOWN")

    def test_hug_detection_is_only_allowed_in_unselected_selena_mode(self):
        self.assertTrue(self.manager.allows_hug_detection)
        self.assertTrue(self.manager.assistant_hardware_active)
        self.manager.handle_esp32_button(2000)
        self.assertFalse(self.manager.allows_hug_detection)
        self.assertFalse(self.manager.assistant_hardware_active)
        self.manager.handle_esp32_button(2000)
        self.assertTrue(self.manager.allows_hug_detection)
        self.manager.set_mode("MORSE_CODE")
        self.assertFalse(self.manager.allows_hug_detection)
        self.assertFalse(self.manager.assistant_hardware_active)


if __name__ == "__main__":
    unittest.main()
