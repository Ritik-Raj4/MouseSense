"""Dashboard integration with synthetic counts only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from unittest import TestCase
from unittest.mock import patch

from experiment import Session, report
from mousesense import App
from test_mousesense import Simulated, advance


class Dashboard(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "simulated"
        self.sim = Simulated()
        self.root = tk.Tk()
        self.root.withdraw()

    def open(self):
        self.app = App(self.root, self.sim, self.sim, self.folder, self.sim.clock)
        self.addCleanup(self.app.close)
        return self.app

    def test_phone_cues_history_and_plain_text(self):
        app = self.open()
        app.slider.set(0)
        app.buttons["p"].invoke()
        app.entry.insert(0, "Clip A 25%")
        app.buttons["c"].invoke()
        for count in (400, 0, 1):
            advance(app.exp, self.sim, count)
        app.render()
        app.buttons["space"].invoke()
        session = app.exp.s
        self.assertEqual(session.phone_label, "Clip A 25%")
        self.assertEqual(app.buttons["t"]["state"], "disabled")
        self.assertEqual(app.buttons["w"]["state"], "disabled")
        for condition in session.plan:
            play = condition == "Phone audio"
            for count, cue in ((0, "Quiet baseline"), (0, "Play phone" if play else "Keep the phone"),
                               (0, "Hands off"), (0, "Measuring"), (3 if play else 0, "Pause phone" if play else "Keep the phone"),
                               (0, "Session complete" if len(session.trials) == 11 else "Hands off")):
                advance(app.exp, self.sim, count)
                app.render()
                self.assertIn(cue, app.cue["text"])
        self.assertIsNone(self.sim.playing)
        self.assertEqual(len(app.chart._rows), 12)
        app.buttons["e"].invoke()
        result = (self.folder / session.id / "results.txt").read_text(encoding="utf-8")
        self.assertIn("Clip A 25%", result)
        self.assertIn("6 of 6 test periods had movement", result)
        app.buttons["h"].invoke()
        window = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        window.destroy()
        app.buttons["w"].invoke()
        self.assertEqual(app.slider.get(), 0)
        app.buttons["p"].invoke()
        self.assertEqual(app.exp.s.id, session.id)
        with patch("speech_demo.open_demo") as dialog:
            app.buttons["t"].invoke()
            dialog.assert_called_once_with(self.root)

    def test_legacy_source_is_never_treated_as_controlled(self):
        s = Session("simulated mouse", source="simulated")
        s.trials.append(dict(trial=1, block=1, still=0, test=10, condition="220 Hz", change=10))
        s.save(self.folder)
        path = next(self.folder.glob("*.json"))
        old = json.loads(path.read_text(encoding="utf-8"))
        del old["mode"]
        path.write_text(json.dumps(old), encoding="utf-8")
        original = path.read_bytes()
        app = self.open()
        self.assertEqual(app.mode, "phone")
        self.assertFalse(app.exp.s.trials)
        self.assertNotIn("220 Hz", report(Session.load(path)))
        app.buttons["w"].invoke()
        self.assertNotEqual(app.exp.s.id, s.id)
        self.assertEqual(path.read_bytes(), original)
