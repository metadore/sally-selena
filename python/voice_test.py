import sounddevice as sd
from vosk import Model, KaldiRecognizer
from pathlib import Path
import json

SAMPLE_RATE = 16000
MIC_NAME = "Dubstep Buzz X8"

MODEL_PATH = (
    Path(__file__).resolve().parent
    / "vosk-model-small-en-us-0.15"
    / "vosk-model-small-en-us-0.15"
)

print("Loading SELENA speech recognition...")
model = Model(str(MODEL_PATH))
recognizer = KaldiRecognizer(model, SAMPLE_RATE)

devices = sd.query_devices()
mic_index = next(
    (i for i, d in enumerate(devices)
     if MIC_NAME.lower() in d["name"].lower()
     and d["max_input_channels"] > 0),
    None
)

if mic_index is None:
    raise RuntimeError("Dubstep Buzz X8 microphone not found.")

print(f"Microphone: {devices[mic_index]['name']}")
print("\nSELENA IS LISTENING. Speak continuously!")
print("Say: Hello SELENA, how are you?")
print("Press Ctrl+C to stop.\n")

try:
    with sd.RawInputStream(
        samplerate=SAMPLE_RATE,
        blocksize=4000,
        device=mic_index,
        dtype="int16",
        channels=1
    ) as stream:

        while True:
            data, overflowed = stream.read(4000)

            if recognizer.AcceptWaveform(bytes(data)):
                result = json.loads(recognizer.Result())
                if result.get("text"):
                    print("\nYOU:", result["text"])
            else:
                partial = json.loads(recognizer.PartialResult())
                if partial.get("partial"):
                    print("Recognizing:", partial["partial"])

except KeyboardInterrupt:
    print("\nSELENA microphone test stopped.")