import numpy as np


def get_capture_settings(device_info):
    sample_rate = int(round(device_info["default_samplerate"]))
    channels = min(2, int(device_info["max_input_channels"]))
    if sample_rate <= 0 or channels <= 0:
        raise ValueError("Selected audio device has no usable input format.")
    return sample_rate, channels


def mono_audio(audio_bytes, channels):
    audio = np.frombuffer(audio_bytes, dtype=np.int16)
    if channels == 1:
        return audio
    frames = audio.reshape(-1, channels).astype(np.int32)
    return (frames.sum(axis=1) // channels).astype(np.int16)
