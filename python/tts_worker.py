import gc
import queue
import threading
import traceback


ZIRA_VOICE_NAME = "Microsoft Zira Desktop - English (United States)"


class SerializedTTS:
    def __init__(
        self,
        engine_factory,
        on_idle,
        on_error,
        com_initializer=None,
        on_playback_start=None,
        on_playback_end=None,
    ):
        self._engine_factory = engine_factory
        self._on_idle = on_idle
        self._on_error = on_error
        self._com_initializer = com_initializer or self._initialize_com
        self._on_playback_start = on_playback_start or (lambda text: None)
        self._on_playback_end = on_playback_end or (lambda text: None)
        self._queue = queue.Queue()
        self._state_lock = threading.Lock()
        self._idle = threading.Event()
        self._idle.set()
        self._closed = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    @property
    def active(self):
        return not self._idle.is_set()

    def say(self, text):
        with self._state_lock:
            if self._closed:
                raise RuntimeError("TTS worker is shutting down.")
            self._queue.put(text)
            self._idle.clear()
        print("[TTS] Speech queued.")

    def wait_until_idle(self, timeout=None):
        return self._idle.wait(timeout)

    def close(self):
        with self._state_lock:
            if not self._closed:
                self._closed = True
                self._queue.put(None)
        if threading.current_thread() is not self._thread:
            self._thread.join()

    @staticmethod
    def _initialize_com():
        import pythoncom

        pythoncom.CoInitialize()
        return pythoncom.CoUninitialize

    def _report_error(self, error):
        details = "".join(traceback.format_exception(
            type(error),
            error,
            error.__traceback__,
        ))
        self._on_error(f"{error!r}\n{details}")

    def _select_voice(self, engine):
        try:
            voices = engine.getProperty("voices") or []
        except Exception as error:
            self._report_error(error)
            voices = []

        zira = next(
            (
                voice
                for voice in voices
                if str(getattr(voice, "name", "")).casefold()
                == ZIRA_VOICE_NAME.casefold()
            ),
            None,
        )
        if zira is not None:
            engine.setProperty("voice", zira.id)
            selected_name = zira.name
        else:
            try:
                voice_id = engine.getProperty("voice")
                selected_name = next(
                    (
                        voice.name
                        for voice in voices
                        if getattr(voice, "id", None) == voice_id
                    ),
                    "Windows default voice",
                )
            except Exception as error:
                self._report_error(error)
                selected_name = "Windows default voice"

        print(f"[TTS] Selected voice: {selected_name}")

    def _run(self):
        engine = None
        engine_error = None
        com_uninitialize = None
        try:
            try:
                com_uninitialize = self._com_initializer()
                engine = self._engine_factory()
                self._select_voice(engine)
                engine.setProperty("rate", 175)
                engine.setProperty("volume", 1.0)
                print("[TTS] Engine initialized.")
            except Exception as error:
                engine_error = error
                self._report_error(error)

            while True:
                text = self._queue.get()
                if text is None:
                    with self._state_lock:
                        self._queue.task_done()
                        self._idle.set()
                    break

                try:
                    if engine_error is not None:
                        self._report_error(engine_error)
                    else:
                        try:
                            self._on_playback_start(text)
                        except Exception as error:
                            self._report_error(error)
                        print("[TTS] Playback started.")
                        engine.say(text)
                        engine.runAndWait()
                        print("[TTS] Playback completed.")
                except Exception as error:
                    self._report_error(error)
                    try:
                        if getattr(engine, "_inLoop", False):
                            engine.endLoop()
                        else:
                            engine.stop()
                    except Exception as stop_error:
                        self._report_error(stop_error)
                finally:
                    if engine_error is None:
                        try:
                            self._on_playback_end(text)
                        except Exception as error:
                            self._report_error(error)
                    with self._state_lock:
                        self._queue.task_done()
                        if self._queue.empty():
                            self._idle.set()
                            try:
                                self._on_idle()
                            except Exception as error:
                                self._report_error(error)
        finally:
            if engine is not None:
                try:
                    engine.stop()
                except Exception as error:
                    self._report_error(error)
                engine = None
                gc.collect()
            if com_uninitialize is not None:
                try:
                    com_uninitialize()
                except Exception as error:
                    self._report_error(error)
