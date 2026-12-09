from pathlib import Path
import threading


SQUID_GAME_MUSIC = (
    Path(__file__).resolve().parent.parent
    / "assets"
    / "squid game assets"
    / "Red_light green light.mp3"
)


class PygameMusicPlayer:
    def __init__(self, mixer=None):
        if mixer is None:
            import pygame

            mixer = pygame.mixer
        self._mixer = mixer
        self._lock = threading.RLock()
        self._initialized = False
        self._loaded_track = None
        self._playing = False

    @property
    def loaded_track(self):
        with self._lock:
            return self._loaded_track

    @property
    def playing(self):
        with self._lock:
            return self._playing

    def play(self, track, loop=False):
        path = Path(track)
        if not path.is_file():
            raise FileNotFoundError(f"Music track not found: {path}")

        with self._lock:
            self._ensure_initialized()
            self._mixer.music.stop()
            self._loaded_track = None
            self._playing = False
            self._mixer.music.load(str(path))
            self._mixer.music.play(-1 if loop else 0)
            self._loaded_track = path
            self._playing = True

    def pause(self):
        with self._lock:
            if self._loaded_track is None or not self._playing:
                return False
            self._mixer.music.pause()
            self._playing = False
            return True

    def resume(self):
        with self._lock:
            if self._loaded_track is None or self._playing:
                return False
            self._ensure_initialized()
            self._mixer.music.unpause()
            self._playing = True
            return True

    def stop(self):
        with self._lock:
            if self._initialized:
                self._mixer.music.stop()
            self._playing = False
            self._loaded_track = None

    def close(self):
        with self._lock:
            try:
                self.stop()
            finally:
                if self._initialized:
                    self._mixer.quit()
                    self._initialized = False

    def _ensure_initialized(self):
        if not self._initialized:
            self._mixer.init()
            self._initialized = True


class AudioCoordinator:
    MUSIC_MODES = frozenset({"MUSIC", "SQUID_GAME"})

    def __init__(self, player):
        self._player = player
        self._lock = threading.RLock()
        self._mode = "SELENA"
        self._track = None
        self._loop = False
        self._wants_music = False
        self._should_play = False
        self._music_started = False
        self._manual_pause = False
        self._speech_active = False
        self._paused_for_speech = False

    def set_mode(self, mode):
        with self._lock:
            self._mode = mode
            if mode not in self.MUSIC_MODES:
                self._stop_locked()

    def start_music(self, track, loop=False):
        with self._lock:
            if self._mode not in self.MUSIC_MODES:
                return False
            path = Path(track)
            if self._music_started and self._track == path:
                self._should_play = True
                self._manual_pause = False
                if self._speech_active:
                    return True
                if not self._player.playing:
                    self._player.resume()
                return True
            self._track = path
            self._loop = bool(loop)
            self._wants_music = True
            self._should_play = True
            self._manual_pause = False
            if self._speech_active:
                return True
            self._start_locked()
            return True

    def pause_music(self):
        with self._lock:
            self._manual_pause = True
            self._should_play = False
            if self._player.playing:
                self._player.pause()
                return True
            return False

    def resume_music(self):
        with self._lock:
            self._manual_pause = False
            self._should_play = True
            if self._speech_active or not self._wants_music:
                return False
            if self._music_started:
                return self._player.resume()
            self._start_locked()
            return True

    def speech_started(self):
        with self._lock:
            self._speech_active = True
            if self._player.playing:
                self._paused_for_speech = True
                try:
                    self._player.pause()
                except Exception:
                    self._music_started = False
                    self._player.stop()
                    raise

    def speech_idle(self):
        with self._lock:
            self._speech_active = False
            if (
                self._should_play
                and self._wants_music
                and not self._manual_pause
                and self._mode in self.MUSIC_MODES
            ):
                if self._music_started:
                    self._player.resume()
                else:
                    self._start_locked()
                self._paused_for_speech = False

    def stop(self):
        with self._lock:
            self._stop_locked()

    def snapshot(self):
        with self._lock:
            return {
                "mode": self._mode,
                "playing": self._player.playing,
                "paused_for_speech": self._paused_for_speech,
                "speech_active": self._speech_active,
            }

    def _start_locked(self):
        if self._track is None:
            return
        self._player.play(self._track, loop=self._loop)
        self._music_started = True

    def _stop_locked(self):
        try:
            self._player.stop()
        finally:
            self._track = None
            self._wants_music = False
            self._should_play = False
            self._music_started = False
            self._manual_pause = False
            self._paused_for_speech = False
