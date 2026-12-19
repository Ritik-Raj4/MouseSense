"""Exercise the chart without reading any sessions or opening a visible window."""
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from results_chart import ResultsChart


def trial(number, condition, before, test):
    return dict(trial=number, condition=condition, still=before, test=test)


class ChartTests(unittest.TestCase):
    def setUp(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        self.chart = ResultsChart(root)
        self.canvas = self.chart.canvas
        self.canvas.winfo_width = Mock(return_value=650)
        self.canvas.winfo_height = Mock(return_value=140)
        self.session = SimpleNamespace(id="a", trials=[], partial=[trial(1, "Quiet", 90, 55)])
        self.chart._draw()

    def labels(self):
        return " ".join(self.canvas.itemcget(item, "text") for item in self.canvas.find_all()
                        if self.canvas.type(item) == "text")

    def test_only_completed_trials_and_zero_counts(self):
        self.chart.update_session(self.session)
        self.assertIn("first completed trial", self.labels())
        self.session.trials.append(trial(1, "220 Hz", 0, 0))
        self.chart.update_session(self.session)
        self.assertIn("No movement reports", self.labels())
        self.assertIn("Before 0", self.labels())
        self.assertIn("Test 0", self.labels())
        self.assertNotIn("Quiet", self.labels())
        self.assertNotIn("55", self.labels())
        self.chart.update_session(None)
        self.assertIn("first completed trial", self.labels())

    def test_inspect_and_pin(self):
        self.session.trials = [trial(1, "Phone audio", 9, 2), trial(2, "Quiet", 2, 4)]
        self.chart.update_session(self.session)
        self.assertIn("Change +2", self.labels())
        event = SimpleNamespace(x=150, y=50, type=tk.EventType.Motion)
        self.chart._inspect(event)
        self.assertIn("Phone audio", self.labels())
        self.assertIn("Change -7", self.labels())
        self.chart._click(event)
        self.chart._inspect(SimpleNamespace(type=tk.EventType.Leave))
        self.assertIn("Trial 1 pinned", self.labels())
        self.session.trials.append(trial(3, "Quiet", 2, 1))
        self.chart.update_session(self.session)
        self.assertIn("Phone audio", self.labels())
        self.session.id = "b"
        self.chart.update_session(self.session)
        self.assertNotIn("pinned", self.labels())
        self.assertIn("Change -1", self.labels())

    def test_resize_complete_session(self):
        self.session.trials = [trial(i, "440 Hz", 1, 12000) for i in range(1, 19)]
        self.chart.update_session(self.session)
        for width, height in [(650, 140), (830, 164), (1100, 210)]:
            self.canvas.winfo_width.return_value = width
            self.canvas.winfo_height.return_value = height
            self.chart._draw()
            self.assertIn("Trial 18", self.labels())
            self.assertIn("Change +11,999", self.labels())
            x1, y1, x2, y2 = self.canvas.bbox("all")
            self.assertGreaterEqual(min(x1, y1), 0)
            self.assertLessEqual(x2, width)
            self.assertLessEqual(y2, height)


if __name__ == "__main__":
    unittest.main()
