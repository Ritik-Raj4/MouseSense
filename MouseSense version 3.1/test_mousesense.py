"""Software checks only. No speaker playback or physical measurements."""
import csv
import json
import ctypes as ct
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
import wave
from array import array

from experiment import BLOCKS, CONDITIONS, DEFAULT_VOLUME, Session, Experiment, verdict, summary
from mousesense import App
from windows_io import MouseReader, Sound


class Simulated:
    time = 0
    count = 0
    playing = None
    disconnected = False
    fail_audio = False

    def clock(self):
        return self.time

    def devices(self):
        return {"simulated mouse": 1}

    def select(self, handle):
        self.disconnected = False

    def status(self):
        if self.disconnected:
            raise OSError("Mouse disconnected")

    def begin(self):
        self.count = 0

    def end(self):
        return self.count

    def prepare(self, volume):
        self.volume = volume

    def play(self, label):
        if self.fail_audio:
            raise OSError("Audio failed")
        self.playing = label

    def stop(self):
        self.playing = None


def advance(e, sim, count=0):
    stage = e.stage
    sim.count = count
    for _ in range(60):
        sim.time += .125
        e.tick()
        if e.stage != stage:
            return
    raise AssertionError("Stage did not finish")


class Trials(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "simulated"
        self.sim = Simulated()
        self.attach(Session("simulated mouse", source="simulated"))

    def attach(self, session):
        self.s = session
        self.e = Experiment(session, self.sim, self.sim,
                            lambda: session.save(self.folder), self.sim.clock)

    def step(self, count=0):
        advance(self.e, self.sim, count)

    def verified(self):
        self.e.check()
        self.step(200)
        self.step()
        self.step(5)
        self.assertTrue(self.e.checked)
        self.e.run()

    def test_gate_and_jitter(self):
        self.e.run()
        self.assertIsNone(self.e.stage)
        for move, idle in [(0, 0), (10, 0), (100, 95)]:
            self.e.check()
            self.step(move)
            self.step()
            self.step(idle)
            self.assertFalse(self.e.checked)
        self.assertEqual(self.s.trials, [])

    def test_full_randomized_session(self):
        self.assertNotEqual(self.s.id, Session("other").id)
        self.verified()
        for i in range(0, len(self.s.plan), 3):
            self.assertCountEqual(self.s.plan[i:i+3], CONDITIONS)
        for condition in self.s.plan:
            self.assertEqual(self.e.stage, "Countdown")
            self.step()
            self.step(8)
            self.assertEqual(self.sim.playing, condition)
            self.step(12 if condition == "220 Hz" else 6)
            self.assertIsNone(self.sim.playing)
        self.assertTrue(self.s.complete)
        self.assertIsNone(self.e.stage)
        self.assertEqual(summary(self.s)["220 Hz"], (BLOCKS, 4, BLOCKS, BLOCKS))
        self.assertEqual(summary(self.s)["440 Hz"], (BLOCKS, -2, 0, BLOCKS))
        self.assertIn("220 Hz", verdict(self.s))
        for r in self.s.trials:
            r["change"] = 0
        self.assertIn("Inconclusive", verdict(self.s))

    def test_pause_retry_and_csv_separation(self):
        self.s.tone_volume_pct = 17.5
        self.verified()
        first = self.s.plan[0]
        self.step()
        self.step(30)
        self.sim.count = 7
        self.e.pause("Keyboard pause")
        self.assertIsNone(self.sim.playing)
        self.assertEqual(self.s.partial[0]["partial_count"], 7)
        self.assertFalse(self.s.trials)
        self.attach(Session.load(next(self.folder.glob("*.json"))))
        self.assertFalse(self.e.checked)
        self.verified()
        self.step()
        self.step(20)
        self.step(29)
        self.assertEqual(self.s.trials[0]["condition"], first)
        self.assertEqual(self.s.trials[0]["change"], 9)
        self.e.pause("Window closed")
        dest = self.s.export(self.folder)
        for file, n in [("trials", 1), ("partial", 2), ("checks", 2)]:
            with (dest / (file + ".csv")).open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), n)
            if file != "checks":
                self.assertTrue(all(r["tone_volume_pct"] == "17.5" for r in rows))
            self.assertTrue(all(r["source"] == "simulated" and r["session_id"] == self.s.id for r in rows))

    def test_volume_preview_lock_and_restore(self):
        root = tk.Tk()
        root.withdraw()
        app = App(root, self.sim, self.sim, self.folder, self.sim.clock)
        self.addCleanup(app.close)
        self.assertEqual(app.slider.get(), DEFAULT_VOLUME)
        app.slider.set(0)
        self.assertEqual(app.buttons["v"]["state"], "disabled")
        app.slider.set(22.5)
        app.buttons["v"].invoke()
        self.assertEqual(self.sim.playing, "Preview")
        self.assertEqual(self.sim.volume, 22.5)
        app.buttons["c"].invoke()
        for count in (180, 0, 0):
            advance(app.exp, self.sim, count)
        app.render()
        app.buttons["space"].invoke()
        self.assertEqual(self.sim.volume, 22.5)
        self.assertEqual(app.slider["state"], "disabled")
        app.buttons["escape"].invoke()
        app.buttons["r"].invoke()
        self.assertEqual(app.slider.get(), 22.5)
        self.assertEqual(app.slider["state"], "disabled")

    def test_volume_survives_new_refresh_and_restart_before_trials(self):
        root = tk.Tk()
        root.withdraw()
        app = App(root, self.sim, self.sim, self.folder, self.sim.clock)
        app.slider.set(42.5)
        app.buttons["n"].invoke()
        self.assertEqual(app.slider.get(), 42.5)
        app.slider.set(34)
        app.buttons["r"].invoke()
        self.assertEqual(app.slider.get(), 34)
        app.slider.set(0)
        app.close()

        root = tk.Tk()
        root.withdraw()
        app = App(root, self.sim, self.sim, self.folder, self.sim.clock)
        self.addCleanup(app.close)
        self.assertEqual(app.slider.get(), 0)
        app.buttons["n"].invoke()
        self.assertEqual(app.exp.s.tone_volume_pct, 0)

    def test_saved_preference_does_not_change_recorded_session(self):
        self.s.tone_volume_pct = 12
        self.verified()
        self.e.pause("Paused")
        (self.folder / "tone-volume.txt").write_text("37.5")
        root = tk.Tk()
        root.withdraw()
        app = App(root, self.sim, self.sim, self.folder, self.sim.clock)
        self.addCleanup(app.close)
        self.assertEqual(app.slider.get(), 12)
        self.assertEqual(app.slider["state"], "disabled")
        app.select(fresh=True)
        self.assertEqual(app.slider.get(), 37.5)
        self.assertEqual(Session.load(self.folder / (self.s.id + ".json")).tone_volume_pct, 12)

    def test_old_fixed_volume_session(self):
        self.s.save(self.folder)
        path = next(self.folder.glob("*.json"))
        old = json.loads(path.read_text())
        del old["tone_volume_pct"]
        path.write_text(json.dumps(old))
        self.assertEqual(Session.load(path).tone_volume_pct, 5.5)

    def test_stall_and_crash(self):
        self.verified()
        self.sim.time += 1
        self.e.tick()
        self.assertIn("Timer", self.s.partial[0]["reason"])
        self.e.run()
        self.step()
        path = next(self.folder.glob("*.json"))
        recovered = Session.load(path)
        self.assertIn("Unexpected exit", recovered.partial[-1]["reason"])
        self.assertEqual(len(Session.load(path).partial), 2)
        self.assertFalse(recovered.trials)
        self.assertEqual(recovered.plan, self.s.plan)

    def test_focus_pause_resume_and_new_session(self):
        root = tk.Tk()
        root.withdraw()
        app = App(root, self.sim, self.sim, self.folder, self.sim.clock)
        self.addCleanup(app.close)
        app.slider.set(25.5)
        app.buttons["c"].invoke()
        for count in (100, 0, 2):
            advance(app.exp, self.sim, count)
        app.render()
        app.buttons["space"].invoke()
        before = app.exp.s
        app.lost_focus(None)
        self.assertIn("focus", before.partial[0]["reason"])
        self.assertIsNone(app.exp.stage)
        app.buttons["space"].invoke()
        self.assertEqual(app.exp.stage, "Countdown")
        for _ in before.plan:
            for count in (0, 3, 3):
                advance(app.exp, self.sim, count)
        app.render()
        self.assertIn("Inconclusive", app.result["text"])
        app.buttons["e"].invoke()
        self.assertTrue((self.folder / before.id / "trials.csv").exists())
        app.buttons["n"].invoke()
        self.assertNotEqual(before.id, app.exp.s.id)
        self.assertFalse(app.exp.s.trials)
        self.assertEqual(app.exp.s.source, "simulated")
        self.assertEqual(app.slider["state"], "normal")
        self.assertEqual(app.slider.get(), 25.5)

    def test_hidden_ui_audio_failure_and_unplug(self):
        root = tk.Tk()
        root.withdraw()
        self.s.save(self.folder)
        app = App(root, self.sim, self.sim, self.folder, self.sim.clock)
        self.addCleanup(app.close)
        # Load simulated state from the isolated test folder.
        for fault in ["fail_audio", "disconnected"]:
            app.buttons["r"].invoke()
            app.buttons["c"].invoke()
            advance(app.exp, self.sim, 180)
            advance(app.exp, self.sim)
            advance(app.exp, self.sim)
            app.render()
            app.buttons["space"].invoke()
            advance(app.exp, self.sim)
            setattr(self.sim, fault, True)
            app.safe(lambda: advance(app.exp, self.sim, 42))
            self.assertFalse(app.connected)
            self.assertFalse(app.exp.s.trials)
            self.assertIsNone(app.exp.stage)
            setattr(self.sim, fault, False)
        self.assertIn("Audio", app.exp.s.partial[0]["reason"])
        self.assertIn("disconnected", app.exp.s.partial[1]["reason"])


class WindowsSmoke(unittest.TestCase):
    def test_audio_files_without_playback(self):
        sound = Sound()
        self.addCleanup(sound.close)
        for level, peak in [(5.5, 1800), (10, 3277), (45, 14745), (100, 32767), (0, 0)]:
            sound.prepare(level)
            self.check_waves(sound, peak)
        for value in (-1, 101):
            with self.assertRaises(ValueError):
                sound.prepare(value)

    def check_waves(self, sound, peak):
        for name, path in sound.paths.items():
            with wave.open(path, "rb") as f:
                self.assertEqual(f.getnframes(), f.getframerate() * (1 if name == "Preview" else 5))
                data = array("h", f.readframes(f.getnframes()))
            self.assertEqual(data[0], 0)
            self.assertEqual(data[-1], 0)
            expected = 0 if name == "Silence" else peak
            self.assertAlmostEqual(max(data), expected, delta=1 if expected else 0)
            self.assertAlmostEqual(min(data), -expected, delta=1 if expected else 0)

    def test_native_registration_and_tk_dispatch(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        reader = MouseReader()
        self.addCleanup(reader.close)
        devices = reader.devices()
        if not devices:
            self.skipTest("No mouse available")
        reader.select(next(iter(devices.values())))
        reader.status()
        # Simulate a removal notification to this process's own message window.
        user = ct.WinDLL("user32")
        user.FindWindowExW.restype = ct.c_void_p
        hwnd = user.FindWindowExW(ct.c_void_p(-3), None, "MouseSenseV3RawInput", None)
        self.assertTrue(hwnd)
        user.GetWindowThreadProcessId.restype = ct.c_ulong
        self.assertEqual(user.GetWindowThreadProcessId(ct.c_void_p(hwnd), None),
                         ct.windll.kernel32.GetCurrentThreadId())
        handle = next(iter(devices.values()))
        self.assertTrue(user.PostMessageW(ct.c_void_p(hwnd), 0xFE, 2, ct.c_void_p(handle)))
        root.update()
        with self.assertRaisesRegex(OSError, "disconnected"):
            reader.status()


if __name__ == "__main__":
    unittest.main(verbosity=2)
