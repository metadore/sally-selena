import time


class SquidGame:
    def __init__(
        self,
        on_animation,
        on_light,
        on_music,
        on_update=None,
        intro_seconds=3.0,
        green_seconds=5.0,
        red_seconds=3.0,
        rounds_to_survive=5,
    ):
        durations = (intro_seconds, green_seconds, red_seconds)
        if any(value <= 0 for value in durations):
            raise ValueError("Game phase durations must be positive")
        if isinstance(rounds_to_survive, bool) or rounds_to_survive < 1:
            raise ValueError("At least one round is required")

        self._on_animation = on_animation
        self._on_light = on_light
        self._on_music = on_music
        self._on_update = on_update or (lambda state: None)
        self.intro_seconds = float(intro_seconds)
        self.green_seconds = float(green_seconds)
        self.red_seconds = float(red_seconds)
        self.rounds_to_survive = int(rounds_to_survive)
        self.active = False
        self.phase = "IDLE"
        self.round = 0
        self._deadline = None

    def start(self, now=None):
        current_time = time.monotonic() if now is None else now
        if self.active:
            return False
        self.active = True
        self.phase = "INTRO"
        self.round = 0
        self._deadline = current_time + self.intro_seconds
        self._on_music("stop")
        self._on_animation("DOLL_STARE")
        self._on_light("RED")
        self._notify()
        return True

    def tick(self, now=None):
        if not self.active or self._deadline is None:
            return False
        current_time = time.monotonic() if now is None else now
        if current_time < self._deadline:
            return False

        if self.phase == "INTRO":
            self._enter_green(current_time, round_number=1)
        elif self.phase == "GREEN":
            self._enter_red(current_time)
        elif self.phase == "RED":
            if self.round >= self.rounds_to_survive:
                self._finish("SURVIVAL", "SURVIVAL", "GREEN")
            else:
                self._enter_green(current_time, self.round + 1)
        else:
            return False
        return True

    def button_pressed(self, button):
        if self.active and self.phase == "RED" and button == "main":
            self._finish("ELIMINATED", "ELIMINATED", "RED")
            return True
        return False

    def cancel(self):
        if not self.active and self.phase == "IDLE":
            return False
        self.active = False
        self.phase = "CANCELLED"
        self._deadline = None
        self._on_music("stop")
        self._notify()
        return True

    def snapshot(self):
        return {
            "phase": self.phase,
            "round": self.round,
            "rounds_to_survive": self.rounds_to_survive,
            "active": self.active,
        }

    def _enter_green(self, now, round_number):
        self.phase = "GREEN"
        self.round = round_number
        self._deadline = now + self.green_seconds
        self._on_animation("GREEN_LIGHT")
        self._on_light("GREEN")
        self._on_music("play")
        self._notify()

    def _enter_red(self, now):
        self.phase = "RED"
        self._deadline = now + self.red_seconds
        self._on_animation("RED_LIGHT")
        self._on_light("RED")
        self._on_music("pause")
        self._notify()

    def _finish(self, phase, animation, light):
        self.active = False
        self.phase = phase
        self._deadline = None
        self._on_animation(animation)
        self._on_light(light)
        self._on_music("stop")
        self._notify()

    def _notify(self):
        self._on_update(self.snapshot())
