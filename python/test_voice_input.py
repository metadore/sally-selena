import asyncio
import contextlib
import io
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

import api_server
from button_events import queue_button_event_if_idle
from tts_worker import SerializedTTS, ZIRA_VOICE_NAME
from voice_capture import get_capture_settings, mono_audio


class TestVoiceCapture(unittest.TestCase):
    def test_uses_microphone_native_rate_and_supported_channels(self):
        settings = get_capture_settings({
            "default_samplerate": 44100.0,
            "max_input_channels": 2,
        })
        self.assertEqual(settings, (44100, 2))

    def test_stereo_capture_is_downmixed_to_mono(self):
        stereo = np.array([[1000, 3000], [-1000, -3000]], dtype=np.int16)
        mono = mono_audio(stereo.tobytes(), channels=2)
        np.testing.assert_array_equal(
            mono,
            np.array([2000, -2000], dtype=np.int16),
        )

    def test_mono_capture_is_preserved(self):
        source = np.array([1000, -1000], dtype=np.int16)
        np.testing.assert_array_equal(
            mono_audio(source.tobytes(), channels=1),
            source,
        )


class TestVoiceListenEndpoint(unittest.TestCase):
    def setUp(self):
        self.original_nova = api_server.nova
        self.nova = Mock()
        self.nova.voice_session_lock = threading.Lock()
        self.nova.listen.return_value = "hello nova"
        self.nova.process_message.return_value = "Hello!"
        api_server.nova = self.nova

    def tearDown(self):
        api_server.nova = self.original_nova

    def test_ui_endpoint_captures_and_processes_one_voice_prompt(self):
        result = asyncio.run(api_server.voice_listen())
        self.assertEqual(
            result,
            {"ok": True, "prompt": "hello nova", "answer": "Hello!"},
        )
        self.nova.listen.assert_called_once_with()
        self.nova.process_message.assert_called_once_with("hello nova")
        self.assertFalse(self.nova.voice_session_lock.locked())

    def test_ui_endpoint_does_not_open_a_second_session_during_button_capture(self):
        self.nova.voice_session_lock.acquire()
        try:
            result = asyncio.run(api_server.voice_listen())
        finally:
            self.nova.voice_session_lock.release()

        self.assertEqual(result, {
            "ok": False,
            "error": "A voice session is already active",
        })
        self.nova.listen.assert_not_called()
        self.nova.process_message.assert_not_called()


class TestVoiceSessionEvents(unittest.TestCase):
    def test_button_press_is_ignored_while_busy_and_resumes_afterward(self):
        button_event = threading.Event()
        voice_session_lock = threading.Lock()
        tts_active = threading.Event()

        voice_session_lock.acquire()
        try:
            for _ in range(3):
                self.assertFalse(queue_button_event_if_idle(
                    button_event,
                    voice_session_lock,
                    tts_active.is_set,
                ))
            self.assertFalse(button_event.is_set())
        finally:
            voice_session_lock.release()

        tts_active.set()
        for _ in range(3):
            self.assertFalse(queue_button_event_if_idle(
                button_event,
                voice_session_lock,
                tts_active.is_set,
            ))
        self.assertFalse(button_event.is_set())

        tts_active.clear()
        self.assertTrue(queue_button_event_if_idle(
            button_event,
            voice_session_lock,
            tts_active.is_set,
        ))
        self.assertTrue(button_event.is_set())

    def test_tts_requests_run_sequentially_with_existing_voice_settings(self):
        class FakeEngine:
            def __init__(self):
                self.properties = {}
                self.voice_id = "windows-default-id"
                self.voices = [
                    SimpleNamespace(
                        name=ZIRA_VOICE_NAME,
                        id="zira-id",
                    ),
                    SimpleNamespace(
                        name="Windows default voice",
                        id=self.voice_id,
                    ),
                ]
                self.messages = []
                self.current_message = None
                self.active_calls = 0
                self.max_active_calls = 0
                self.thread_ids = []

            def setProperty(self, name, value):
                self.thread_ids.append(threading.get_ident())
                self.properties[name] = value
                if name == "voice":
                    self.voice_id = value

            def getProperty(self, name):
                self.thread_ids.append(threading.get_ident())
                if name == "voices":
                    return self.voices
                if name == "voice":
                    return self.voice_id
                raise KeyError(name)

            def say(self, text):
                self.thread_ids.append(threading.get_ident())
                self.current_message = text

            def runAndWait(self):
                self.thread_ids.append(threading.get_ident())
                self.active_calls += 1
                self.max_active_calls = max(
                    self.max_active_calls,
                    self.active_calls,
                )
                time.sleep(0.01)
                self.messages.append(self.current_message)
                self.active_calls -= 1

            def stop(self):
                self.thread_ids.append(threading.get_ident())

        engine = FakeEngine()
        errors = []
        idle_notifications = []
        playback_events = []
        com_thread_ids = []

        def initialize_com():
            com_thread_ids.append(threading.get_ident())
            return lambda: com_thread_ids.append(threading.get_ident())

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            worker = SerializedTTS(
                engine_factory=lambda: engine,
                on_idle=lambda: idle_notifications.append(True),
                on_error=errors.append,
                com_initializer=initialize_com,
                on_playback_start=lambda text: playback_events.append(("start", text)),
                on_playback_end=lambda text: playback_events.append(("end", text)),
            )
            worker.say("physical button response")
            worker.say("UI response")
            worker.say("repeated response")

            self.assertTrue(worker.wait_until_idle(timeout=2))
            worker.close()

        self.assertEqual(engine.messages, [
            "physical button response",
            "UI response",
            "repeated response",
        ])
        self.assertEqual(engine.max_active_calls, 1)
        self.assertEqual(engine.properties, {
            "voice": "zira-id",
            "rate": 175,
            "volume": 1.0,
        })
        self.assertEqual(errors, [])
        self.assertEqual(len(idle_notifications), 1)
        self.assertEqual(playback_events, [
            ("start", "physical button response"),
            ("end", "physical button response"),
            ("start", "UI response"),
            ("end", "UI response"),
            ("start", "repeated response"),
            ("end", "repeated response"),
        ])
        self.assertEqual(len(set(engine.thread_ids + com_thread_ids)), 1)
        self.assertIn("[TTS] Engine initialized.", output.getvalue())
        self.assertIn(f"[TTS] Selected voice: {ZIRA_VOICE_NAME}", output.getvalue())
        self.assertIn("[TTS] Speech queued.", output.getvalue())
        self.assertIn("[TTS] Playback started.", output.getvalue())
        self.assertIn("[TTS] Playback completed.", output.getvalue())

    def test_tts_falls_back_to_the_default_voice_when_zira_is_unavailable(self):
        class FakeEngine:
            def __init__(self):
                self.voice_id = "default-id"
                self.voices = [
                    SimpleNamespace(name="Installed default voice", id=self.voice_id),
                ]
                self.voice_changes = []

            def getProperty(self, name):
                if name == "voices":
                    return self.voices
                if name == "voice":
                    return self.voice_id
                raise KeyError(name)

            def setProperty(self, name, value):
                if name == "voice":
                    self.voice_changes.append(value)
                    self.voice_id = value

            def say(self, text):
                pass

            def runAndWait(self):
                pass

            def stop(self):
                pass

        engine = FakeEngine()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            worker = SerializedTTS(
                engine_factory=lambda: engine,
                on_idle=lambda: None,
                on_error=lambda error: self.fail(error),
                com_initializer=lambda: lambda: None,
            )
            worker.say("fallback voice")
            self.assertTrue(worker.wait_until_idle(timeout=2))
            worker.close()

        self.assertEqual(engine.voice_id, "default-id")
        self.assertEqual(engine.voice_changes, [])
        self.assertIn("[TTS] Selected voice: Installed default voice", output.getvalue())

    def test_tts_continues_after_a_playback_error(self):
        class FakeEngine:
            def __init__(self):
                self.calls = 0
                self.messages = []
                self._inLoop = False

            def getProperty(self, name):
                if name == "voices":
                    return []
                if name == "voice":
                    return "default-id"
                raise KeyError(name)

            def setProperty(self, name, value):
                pass

            def say(self, text):
                self.current_message = text

            def runAndWait(self):
                if self._inLoop:
                    raise RuntimeError("run loop already started")
                self._inLoop = True
                self.calls += 1
                if self.calls == 1:
                    raise RuntimeError("simulated playback error")
                self.messages.append(self.current_message)
                self._inLoop = False

            def stop(self):
                self._inLoop = False

            def endLoop(self):
                self._inLoop = False

        engine = FakeEngine()
        errors = []
        output = io.StringIO()
        worker = SerializedTTS(
            engine_factory=lambda: engine,
            on_idle=lambda: None,
            on_error=errors.append,
            com_initializer=lambda: lambda: None,
        )
        try:
            with contextlib.redirect_stdout(output):
                worker.say("failed response")
                worker.say("next response")
                self.assertTrue(worker.wait_until_idle(timeout=2))
            self.assertEqual(engine.messages, ["next response"])
            self.assertEqual(len(errors), 1)
            self.assertIn("simulated playback error", str(errors[0]))
            self.assertIn("Traceback", str(errors[0]))
        finally:
            worker.close()

    def test_idle_waits_until_speech_playback_completes(self):
        playback_started = threading.Event()
        release_playback = threading.Event()
        idle_notifications = []

        class FakeEngine:
            def getProperty(self, name):
                if name == "voices":
                    return []
                if name == "voice":
                    return "default-id"
                raise KeyError(name)

            def setProperty(self, name, value):
                pass

            def say(self, text):
                pass

            def runAndWait(self):
                playback_started.set()
                release_playback.wait(timeout=2)

            def stop(self):
                release_playback.set()

        worker = SerializedTTS(
            engine_factory=FakeEngine,
            on_idle=lambda: idle_notifications.append(True),
            on_error=self.fail,
            com_initializer=lambda: lambda: None,
        )
        try:
            worker.say("speech still playing")
            self.assertTrue(playback_started.wait(timeout=2))
            self.assertTrue(worker.active)
            self.assertEqual(idle_notifications, [])

            release_playback.set()
            self.assertTrue(worker.wait_until_idle(timeout=2))
            self.assertEqual(idle_notifications, [True])
        finally:
            release_playback.set()
            worker.close()

    def test_com_initialization_and_cleanup_run_on_the_worker_thread(self):
        thread_ids = []

        def initialize_and_uninitialize():
            thread_ids.append(threading.get_ident())
            uninitialize = SerializedTTS._initialize_com()
            try:
                thread_ids.append(threading.get_ident())
            finally:
                uninitialize()
                thread_ids.append(threading.get_ident())

        thread = threading.Thread(target=initialize_and_uninitialize)
        thread.start()
        thread.join(timeout=5)

        self.assertFalse(thread.is_alive())
        self.assertEqual(len(set(thread_ids)), 1)


if __name__ == "__main__":
    unittest.main()
