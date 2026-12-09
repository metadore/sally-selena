def queue_button_event_if_idle(button_event, voice_session_lock, tts_is_active):
    if tts_is_active():
        return False
    if not voice_session_lock.acquire(blocking=False):
        return False
    try:
        if tts_is_active():
            return False
        button_event.set()
        return True
    finally:
        voice_session_lock.release()


def is_uno_surprise_event(event):
    return (
        isinstance(event, dict)
        and event.get("event") == "button"
        and event.get("pressed") is True
        and event.get("animation_applied") is True
    )


def run_uno_button_action_if_idle(
    button,
    voice_session_lock,
    tts_is_active,
    get_assistant_state,
    action,
):
    if button not in ("main", "mode"):
        return False
    if not voice_session_lock.acquire(blocking=False):
        return False
    try:
        if tts_is_active() or get_assistant_state() != "IDLE":
            return False
        action(button)
        return True
    finally:
        voice_session_lock.release()
