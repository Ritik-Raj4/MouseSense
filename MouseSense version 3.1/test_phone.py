"""Simulated phone playback cues. No mouse or sound hardware is used."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiment import BLOCKS, CONDITIONS, DURATIONS, PHONE_CONDITIONS, Experiment, Session, summary, verdict


class Counter:
    def __init__(self):
        self.active = False
        self.count = 0

    def begin(self):
        self.active = True

    def end(self):
        self.active = False
        return self.count

    def status(self):
        pass


class PhoneTrials(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "simulated"
        self.t = 0
        self.reader = Counter()
        self.attach(Session("simulated mouse", source="simulated", mode="phone",
                            phone_label="Song A, 20%"))

    def attach(self, session):
        self.session = session
        # A None playback adapter fails if phone mode ever calls the PC sound API.
        self.exp = Experiment(session, self.reader, None, lambda: session.save(self.folder),
                              lambda: self.t)
        self.exp.checked = True

    def advance(self, stage, count=None):
        self.assertEqual(self.exp.stage, stage)
        self.assertEqual(self.reader.active, count is not None)
        self.reader.count = count
        for _ in range(8 * DURATIONS[stage]):
            self.t += .125
            self.exp.tick()

    def test_balanced_controls_and_unmeasured_phone_actions(self):
        self.assertEqual(len(self.session.plan), BLOCKS * 2)
        for i in range(0, len(self.session.plan), 2):
            self.assertCountEqual(self.session.plan[i:i+2], PHONE_CONDITIONS)
        self.exp.run()
        for i, condition in enumerate(self.session.plan):
            self.advance("Countdown")
            self.advance("Still", 2)
            self.assertEqual(self.session.pending["condition"], condition)
            self.advance("PhoneAction")
            self.advance("PhoneSettle")
            self.advance("Test", 5 if condition == "Phone audio" else 2)
            self.assertIsNone(self.session.pending)
            self.assertEqual(self.session.trials[-1]["block"], 1 + i // 2)
            self.advance("PhoneStop")
        self.assertEqual(self.t, 312)
        self.assertIsNone(self.exp.stage)
        self.assertTrue(self.session.complete)
        self.assertEqual(summary(self.session)["Phone audio"], (BLOCKS, 3, BLOCKS, BLOCKS))
        self.assertIn("Repeat", verdict(self.session))
        self.session.trials[0]["change"] = 3 if self.session.trials[0]["condition"] == "Quiet" else 0
        self.assertIn("Inconclusive", verdict(self.session))

    def test_pause_resume_and_export(self):
        self.exp.run()
        self.advance("Countdown")
        self.advance("Still", 0)
        first = self.session.pending["condition"]
        self.exp.pause("Interrupted.")
        self.assertIn("phone", self.exp.message)
        self.assertFalse(self.session.trials)
        self.attach(Session.load(next(self.folder.glob("*.json"))))
        self.assertFalse(self.session.legacy)
        self.assertEqual(self.session.partial[0]["stage"], "PhoneAction")
        self.exp.run()
        self.assertEqual(self.session.pending["condition"], first)
        self.advance("Countdown")
        self.advance("Still", 4)
        self.advance("PhoneAction")
        self.advance("PhoneSettle")
        self.advance("Test", 5)
        self.exp.pause("Manual stop.")
        self.assertEqual(len(self.session.trials), 1)
        self.assertEqual(len(self.session.partial), 1)
        self.assertIn("Inconclusive", verdict(self.session))
        output = self.session.export(self.folder)
        for name in ("trials.csv", "partial.csv"):
            with (output / name).open(encoding="utf-8-sig", newline="") as f:
                row, = csv.DictReader(f)
            self.assertEqual(row["source"], "simulated")
            self.assertEqual(row["mode"], "phone")
            self.assertEqual(row["phone_label"], "Song A, 20%")
            self.assertEqual(row["tone_volume_pct"], "")
            self.assertEqual(row["condition"], first)

    def test_older_tone_labels_unverified(self):
        previous = Session("simulated mouse", source="simulated")
        previous.save(self.folder)
        path = next(self.folder.glob("*.json"))
        old = json.loads(path.read_text(encoding="utf-8"))
        for key in ("mode", "legacy", "phone_label"):
            del old[key]
        path.write_text(json.dumps(old), encoding="utf-8")
        restored = Session.load(path)
        self.assertTrue(restored.legacy)
        self.assertIn("unverified", verdict(restored))
        self.assertEqual(restored.conditions, CONDITIONS)
        self.assertEqual(restored.plan, previous.plan)
        restored.save(self.folder)
        self.assertTrue(Session.load(path).legacy)


if __name__ == "__main__":
    unittest.main(verbosity=2)
