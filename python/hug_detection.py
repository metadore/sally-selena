import math
import time


HUG_ANIMATION_DURATION_MS = 2000
HUG_RESPONSES = {
    1: ("NO_HUG", "No hug!"),
    2: ("LOVE_HUG", "I love hugs!"),
}


def queue_hug_response(sensor, say):
    response = HUG_RESPONSES.get(sensor)
    if response is None:
        return False, None, f"Unsupported sensor: {sensor}"

    message = response[1]
    try:
        accepted = say(message)
    except RuntimeError as error:
        return False, message, str(error)

    if accepted is not True:
        return False, message, "TTS worker did not accept the request"
    return True, message, None


def resolve_hug_return_state(
    previous_state,
    interaction_revision,
    current_state,
    current_revision,
):
    if current_state != "SPEAKING" or current_revision != interaction_revision:
        return None
    return previous_state


class HugDetector:
    def __init__(self, threshold_cm=20.0, cooldown_seconds=3.0):
        if (
            isinstance(threshold_cm, bool)
            or not isinstance(threshold_cm, (int, float))
            or not math.isfinite(threshold_cm)
            or not 2.0 <= threshold_cm <= 400.0
        ):
            raise ValueError("Hug detection threshold must be between 2 and 400 cm")
        if (
            isinstance(cooldown_seconds, bool)
            or not isinstance(cooldown_seconds, (int, float))
            or not math.isfinite(cooldown_seconds)
            or cooldown_seconds < 0
        ):
            raise ValueError("Hug detection cooldown must be a nonnegative number")

        self.threshold_cm = float(threshold_cm)
        self.cooldown_seconds = float(cooldown_seconds)
        self._inside_range = {1: False, 2: False}
        self._last_trigger_at = None

    def update(self, telemetry, now=None):
        if not isinstance(telemetry, dict):
            return None

        current_time = time.monotonic() if now is None else now
        if (
            isinstance(current_time, bool)
            or not isinstance(current_time, (int, float))
            or not math.isfinite(current_time)
        ):
            return None

        entering = []
        for sensor in (1, 2):
            valid = telemetry.get(f"ultrasonic_{sensor}_valid") is True
            distance = telemetry.get(f"ultrasonic_{sensor}_cm")
            if (
                not valid
                or isinstance(distance, bool)
                or not isinstance(distance, (int, float))
                or not math.isfinite(distance)
                or not 2.0 <= distance <= 400.0
            ):
                continue

            inside = distance <= self.threshold_cm
            if inside and not self._inside_range[sensor]:
                entering.append(sensor)
            self._inside_range[sensor] = inside

        if not entering:
            return None
        if (
            self._last_trigger_at is not None
            and current_time - self._last_trigger_at < self.cooldown_seconds
        ):
            return None

        self._last_trigger_at = current_time
        return entering[0]
