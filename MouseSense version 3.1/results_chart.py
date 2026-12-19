"""Inspect completed trial totals without storing any individual mouse updates."""
import tkinter as tk


PANEL, GRID, FOCUS = "#12283b", "#29455f", "#1e4056"
BLUE, MINT, TEXT, SOFT = "#88bcff", "#70ecd0", "#eef6ff", "#b6cedf"


class ResultsChart(tk.Frame):
    """A pair of bars for each complete trial. A dot marks a count of zero."""

    def __init__(self, parent, height=164):
        super().__init__(parent, bg=PANEL)
        self.canvas = tk.Canvas(self, bg=PANEL, width=1, height=height,
                                highlightthickness=0, takefocus=False)
        self.canvas.pack(fill="both", expand=True)
        self._session_id = None
        self._rows = ()
        self._hover = self._pin = None
        self._plot = None
        self.canvas.bind("<Configure>", self._draw)
        self.canvas.bind("<Motion>", self._inspect)
        self.canvas.bind("<Leave>", self._inspect)
        self.canvas.bind("<Button-1>", self._click)

    def update_session(self, session):
        """Refresh from completed rows only. Pass None to clear the chart."""
        key = session.id if session else None
        rows = tuple((row["trial"], row["condition"], row["still"], row["test"])
                     for row in session.trials) if session else ()
        if key != self._session_id or len(rows) < len(self._rows):
            self._pin = None
        elif rows == self._rows:
            return
        self._session_id, self._rows = key, rows
        self._hover = None
        self._draw()

    def _index(self, event):
        if not self._plot or event.type == tk.EventType.Leave:
            return None
        left, top, right, bottom = self._plot
        if left <= event.x < right and top <= event.y < bottom:
            return int((event.x - left) * len(self._rows) / (right - left))
        return None

    def _inspect(self, event):
        index = self._index(event)
        if self._hover != index:
            self._hover = index
            self.canvas.config(cursor="hand2" if index is not None else "")
            self._draw()

    def _click(self, event):
        index = self._index(event)
        self._pin = None if index == self._pin else index
        self._hover = index
        self._draw()

    def _draw(self, event=None):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        c.delete("all")
        self._plot = None
        if w < 2 or h < 2:
            return
        size = max(11, min(15, h // 12, w // 52))

        def label(x, y, text, color=SOFT, anchor="center", bold=False):
            font = ("Segoe UI", -size, "bold" if bold else "normal")
            return c.create_text(x, y, text=text, fill=color, font=font, anchor=anchor)

        # The legend and details stay outside the plot, even on a short window.
        label(15, 15, "Movement reports by trial", TEXT, "w", True)
        for x, color, name in ((w - 11 * size, BLUE, "Before"), (w - 5 * size, MINT, "Test")):
            c.create_rectangle(x, 11, x + 8, 19, fill=color, outline="")
            label(x + 14, 15, name, TEXT, "w")
        if not self._rows:
            label(w/2, h/2 + 8, "Your first completed trial will appear here.")
            return

        left, right = 54, w - 14
        top, bottom = 34, h - 44
        if right <= left or bottom <= top:
            return
        self._plot = left, top - 4, right, bottom + 19
        step = (right - left) / len(self._rows)
        peak = max(max(before, test) for _, _, before, test in self._rows)
        current = self._hover if self._hover is not None else self._pin
        if current is None:
            current = len(self._rows) - 1
        x = left + step * (current + .5)
        halo = min(step / 2 - 1, 32)
        c.create_rectangle(x - halo, top - 4, x + halo, bottom + 19, fill=FOCUS, outline="")

        ticks = [0]
        if peak > 1 and bottom - top >= 60:
            ticks.append(peak // 2)
        if peak:
            ticks.append(peak)
        else:
            label(w/2, (top + bottom)/2, "No movement reports in these trials")
        for tick in ticks:
            y = bottom - (bottom - top) * tick / max(1, peak)
            c.create_line(left, y, right, y, fill=GRID)
            label(left - 8, y, f"{tick:,}", anchor="e")
        label(left - 8, bottom + 11, "Trial", anchor="e")
        width = max(2, min(14, int(step * .27)))
        for i, (number, _, before, test) in enumerate(self._rows):
            x = left + (i + .5) * step
            for center, count, color in ((x - width/2 - 1.5, before, BLUE),
                                         (x + width/2 + 1.5, test, MINT)):
                if count:
                    height = max(2, (bottom - top) * count / peak)
                    c.create_rectangle(center - width/2, bottom - height,
                                       center + width/2, bottom, fill=color, outline="")
                else:
                    c.create_oval(center - 2, bottom - 2, center + 2, bottom + 2,
                                  fill=color, outline="")
            label(x, bottom + 11, number, TEXT if i == current else SOFT, bold=i == current)

        number, condition, before, test = self._rows[current]
        details = (f"Trial {number}   ·   {condition}      Before {before:,}      "
                   f"Test {test:,}      Change {test-before:+,}")
        detail = label(15, h - 12, details, TEXT, "w", True)
        hint = "Click a trial to pin" if self._pin is None else f"Trial {self._rows[self._pin][0]} pinned"
        if c.bbox(detail)[2] < w - size * 11:
            label(w - 15, h - 12, hint, MINT, "e")
