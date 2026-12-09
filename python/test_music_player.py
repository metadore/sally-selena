import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from music_player import (
    AudioCoordinator,
    PygameMusicPlayer,
    SQUID_GAME_MUSIC,
)
from squid_game import SquidGame


class FakeMixer:
    def __init__(self):
        self.music = Mock()
        self.music.stop.side_effect = self._stop
        self.music.play.side_effect = self._play
        self.music.pause.side_effect = self._pause
        self.music.unpause.side_effect = self._resume
        self.started = False
        self.paused = False

    def init(self):
        pass

    def quit(self):
        pass

    def _stop(self):
        self.started = False
        self.paused = False

    def _play(self, loops):
        self.started = True
        self.paused = False

    def _pause(self):
        self.paused = True

    def _resume(self):
        self.paused = False


class FakePlayer:
    def __init__(self):
        self.events = []
        self.playing = False

    def play(self, track, loop=False):
        self.events.append(("play", Path(track), loop))
        self.playing = True

    def pause(self):
        self.events.append(("pause",))
        self.playing = False

    def resume(self):
        self.events.append(("resume",))
        self.playing = True
        return True

    def stop(self):
        self.events.append(("stop",))
        self.playing = False


class TestMusicPlayer(unittest.TestCase):
    def test_configured_squid_game_asset_exists(self):
        self.assertTrue(SQUID_GAME_MUSIC.is_absolute())
        self.assertTrue(SQUID_GAME_MUSIC.is_file())

    def test_music_player_loads_looping_track_and_pause_resume_stop(self):
        mixer = FakeMixer()
        player = PygameMusicPlayer(mixer=mixer)
        with tempfile.TemporaryDirectory() as directory:
            track = Path(directory) / "track.mp3"
            track.write_bytes(b"test")
            player.play(track, loop=True)
            mixer.music.load.assert_called_once_with(str(track))
            mixer.music.play.assert_called_once_with(-1)
            self.assertTrue(player.pause())
            self.assertTrue(player.resume())
            player.stop()

        mixer.music.stop.assert_called()

    def test_music_player_reports_missing_track(self):
        player = PygameMusicPlayer(mixer=FakeMixer())
        with self.assertRaises(FileNotFoundError):
            player.play("missing-track.mp3")

    def test_speech_pauses_music_and_idle_resumes_it(self):
        player = FakePlayer()
        coordinator = AudioCoordinator(player)
        coordinator.set_mode("MUSIC")
        coordinator.start_music("track.mp3")

        coordinator.speech_started()
        self.assertFalse(player.playing)
        self.assertTrue(coordinator.snapshot()["paused_for_speech"])
        coordinator.speech_idle()
        self.assertTrue(player.playing)
        self.assertEqual(
            [event[0] for event in player.events],
            ["play", "pause", "resume"],
        )

    def test_music_does_not_resume_after_mode_exit_or_manual_pause(self):
        player = FakePlayer()
        coordinator = AudioCoordinator(player)
        coordinator.set_mode("SQUID_GAME")
        coordinator.start_music("track.mp3", loop=True)
        coordinator.speech_started()
        coordinator.set_mode("SELENA")
        coordinator.speech_idle()

        self.assertFalse(player.playing)
        self.assertEqual(player.events[-1], ("stop",))

    def test_speech_queued_before_music_starts_defers_playback(self):
        player = FakePlayer()
        coordinator = AudioCoordinator(player)
        coordinator.set_mode("MUSIC")
        coordinator.speech_started()
        coordinator.start_music("track.mp3")
        self.assertEqual(player.events, [])
        coordinator.speech_idle()
        self.assertTrue(player.playing)
        self.assertEqual(player.events[0][0], "play")

    def test_green_phase_resumes_after_speech_even_if_red_started_first(self):
        player = FakePlayer()
        coordinator = AudioCoordinator(player)
        coordinator.set_mode("SQUID_GAME")
        coordinator.start_music("track.mp3", loop=True)
        coordinator.pause_music()
        coordinator.speech_started()

        coordinator.resume_music()
        self.assertFalse(player.playing)
        coordinator.speech_idle()

        self.assertTrue(player.playing)
        self.assertEqual(
            [event[0] for event in player.events],
            ["play", "pause", "resume"],
        )

    def test_squid_game_green_phase_loads_and_plays_configured_asset(self):
        mixer = FakeMixer()
        player = PygameMusicPlayer(mixer=mixer)
        coordinator = AudioCoordinator(player)
        coordinator.set_mode("SQUID_GAME")

        def on_music(action):
            if action == "play":
                coordinator.start_music(SQUID_GAME_MUSIC, loop=True)
            elif action == "pause":
                coordinator.pause_music()
            else:
                coordinator.stop()

        game = SquidGame(
            on_animation=Mock(),
            on_light=Mock(),
            on_music=on_music,
            intro_seconds=1,
        )
        game.start(now=0)
        game.tick(now=1)

        mixer.music.load.assert_called_once_with(str(SQUID_GAME_MUSIC))
        mixer.music.play.assert_called_once_with(-1)

    def test_speech_idle_does_not_resume_a_red_light_pause(self):
        player = FakePlayer()
        coordinator = AudioCoordinator(player)
        coordinator.set_mode("SQUID_GAME")
        coordinator.start_music("track.mp3", loop=True)
        coordinator.pause_music()
        coordinator.speech_started()
        coordinator.speech_idle()

        self.assertFalse(player.playing)
        self.assertEqual(
            [event[0] for event in player.events],
            ["play", "pause"],
        )


if __name__ == "__main__":
    unittest.main()
