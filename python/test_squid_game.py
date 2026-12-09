import unittest

from squid_game import SquidGame


class TestSquidGame(unittest.TestCase):
    def setUp(self):
        self.animations = []
        self.lights = []
        self.music = []
        self.updates = []
        self.game = SquidGame(
            on_animation=self.animations.append,
            on_light=self.lights.append,
            on_music=self.music.append,
            on_update=self.updates.append,
            intro_seconds=2,
            green_seconds=4,
            red_seconds=2,
        )

    def test_game_runs_five_rounds_then_survives(self):
        self.assertTrue(self.game.start(now=0))
        self.assertEqual(self.game.phase, "INTRO")
        self.assertEqual(self.animations, ["DOLL_STARE"])

        self.assertTrue(self.game.tick(now=2))
        now = 2
        for _ in range(5):
            self.assertEqual(self.game.phase, "GREEN")
            now += 4
            self.game.tick(now)
            self.assertEqual(self.game.phase, "RED")
            now += 2
            self.game.tick(now)

        self.assertEqual(self.game.phase, "SURVIVAL")
        self.assertFalse(self.game.active)
        self.assertEqual(self.animations[-1], "SURVIVAL")
        self.assertEqual(self.music[-1], "stop")
        self.assertEqual(self.game.snapshot()["round"], 5)

    def test_main_button_only_eliminates_during_red(self):
        self.game.start(now=0)
        self.assertFalse(self.game.button_pressed("main"))
        self.game.tick(now=2)
        self.game.tick(now=6)
        self.assertEqual(self.game.phase, "RED")
        self.assertTrue(self.game.button_pressed("main"))
        self.assertEqual(self.game.phase, "ELIMINATED")
        self.assertEqual(self.animations[-1], "ELIMINATED")
        self.assertEqual(self.music[-1], "stop")

    def test_cancel_stops_music_and_prevents_future_phase_changes(self):
        self.game.start(now=0)
        self.assertTrue(self.game.cancel())
        self.assertEqual(self.game.phase, "CANCELLED")
        self.assertEqual(self.music[-1], "stop")
        self.assertFalse(self.game.tick(now=100))

    def test_green_and_red_phase_effects_are_coordinated(self):
        self.game.start(now=0)
        self.game.tick(now=2)
        self.assertEqual(self.animations[-1], "GREEN_LIGHT")
        self.assertEqual(self.lights[-1], "GREEN")
        self.assertEqual(self.music[-1], "play")

        self.game.tick(now=6)
        self.assertEqual(self.animations[-1], "RED_LIGHT")
        self.assertEqual(self.lights[-1], "RED")
        self.assertEqual(self.music[-1], "pause")


if __name__ == "__main__":
    unittest.main()
