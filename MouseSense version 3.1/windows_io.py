"""Foreground mouse totals and local playback. No microphone or network access."""
import ctypes as ct
import hashlib
import math
import re
import tempfile
import wave
import winsound
from array import array
from pathlib import Path

from experiment import CONDITIONS, SECONDS, LEGACY_VOLUME


class MouseReader:
    def __init__(self):
        dll = self.dll = ct.WinDLL(str(Path(__file__).with_name("mouse_reader.dll").resolve()))
        dll.list_mice.argtypes = [ct.POINTER(ct.c_void_p), ct.c_uint]
        dll.device_name.argtypes = [ct.c_void_p, ct.c_wchar_p, ct.c_uint]
        dll.select_mouse.argtypes = [ct.c_void_p]
        dll.end_count.restype = ct.c_uint64
        dll.begin_count.restype = dll.close_reader.restype = None
        if not dll.open_reader():
            raise OSError("Windows could not start the mouse reader.")

    def devices(self):
        handles = (ct.c_void_p * 64)()
        n = self.dll.list_mice(handles, len(handles))
        if n < 0:
            raise OSError("Mouse list changed. Refresh the device list.")
        result = {}
        for handle in handles[:n]:
            name = ct.create_unicode_buffer(2048)
            if not self.dll.device_name(handle, name, len(name)):
                continue
            path = name.value.upper()
            match = re.search(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", path)
            model = "USB ID " + "-".join(match.groups()) if match else "Windows mouse"
            tag = hashlib.sha256(path.encode()).hexdigest()[:8]
            result[f"{model}  /  {tag}"] = handle
        return result

    def select(self, handle):
        if not self.dll.select_mouse(handle):
            raise OSError("Mouse unavailable. Reconnect it and refresh.")

    def status(self):
        code = self.dll.reader_status()
        if code:
            raise OSError("Mouse disconnected. Reconnect and refresh." if code == 1
                          else "Windows input failed. Refresh and check the mouse again.")

    def begin(self):
        self.dll.begin_count()

    def end(self):
        return self.dll.end_count()

    def close(self):
        self.dll.close_reader()


def make_wave(path, hz, seconds, peak):
    rate = 22050
    size = rate * seconds
    # Soft 30 ms edges avoid a sudden click. Same WAV format for the silent control.
    fade = rate * .03
    cycle = [math.sin(math.tau * hz * i / rate) for i in range(rate)]
    samples = array("h", (int(peak * cycle[i % rate] * min(1, i / fade, (size-1-i) / fade))
                          for i in range(size)))
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", "PCM"))
        f.writeframes(samples.tobytes())


class Sound:
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory(prefix="MouseSense-")
        self.paths = {}
        self.volume = None

    def prepare(self, volume):
        # Generate once before preview or countdown, outside timed measurements.
        if not 0 <= volume <= 100:
            raise ValueError("Choose a tone volume between 0 and 100%.")
        if volume == self.volume:
            return
        self.stop()
        self.volume = None
        peak = 1800 if volume == LEGACY_VOLUME else round(32767 * volume / 100)
        for label, hz in zip((*CONDITIONS, "Preview"), (0, 220, 440, 440)):
            path = Path(self.temp.name) / (label + ".wav")
            make_wave(path, hz, 1 if label == "Preview" else SECONDS, peak)
            self.paths[label] = str(path)
        self.volume = volume

    def play(self, label):
        try:
            winsound.PlaySound(self.paths[label], winsound.SND_FILENAME |
                               winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except RuntimeError as exc:
            raise OSError("Audio failed to start. Check the Windows output device.") from exc

    def stop(self):
        winsound.PlaySound(None, 0)

    def close(self):
        self.stop()
        self.temp.cleanup()
