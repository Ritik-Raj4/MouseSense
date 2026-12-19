"""MouseSense V3 desktop application. Run with Start MouseSense.cmd."""
import ctypes
from datetime import datetime
import math
import sys
from pathlib import Path
import time
import tkinter as tk
from tkinter import messagebox, ttk

from experiment import BLOCKS, DURATIONS, Session, Experiment, report, summary, verdict
from results_chart import ResultsChart
from windows_io import MouseReader, Sound

FOLDER = Path(__file__).resolve().parent / "sessions" / "physical"
BG, PANEL, TEXT, SOFT = "#091624", "#12283b", "#eef6ff", "#b6cedf"
MINT, BLUE, GOLD = "#70ecd0", "#88bcff", "#ffce85"
CUES = {"Move": "Move the selected mouse steadily", "Settle": "Let go and keep the desk still",
        "Idle": "Hands off • checking idle movement", "Countdown": "Hands off • get ready",
        "Still": "Quiet baseline", "Test": "Test period"}


class App:
    def __init__(self, root, reader, sound, folder=FOLDER, clock=time.perf_counter):
        self.root, self.reader, self.sound, self.folder, self.clock = root, reader, sound, folder, clock
        self.exp = None
        self.pressed = set()
        self.connected = False
        self.dirty = False
        self.volume_file = folder / "tone-volume.txt"
        self.volume_timer = None
        self.preferred_volume = None
        try:
            saved = float(self.volume_file.read_text(encoding="utf-8"))
            if 0 <= saved <= 100 and (saved * 2).is_integer():
                self.preferred_volume = saved
        except (OSError, ValueError):
            pass  # First launch or unreadable preference. Use the session's level.
        root.title("MouseSense 3.1  |  Desk vibration study")
        self.mode = None
        self.scale = min(1.24, max(.81, min(root.winfo_screenheight()/900, root.winfo_screenwidth()/1200)))
        px = lambda n: round(n*self.scale)
        root.configure(bg=BG, padx=px(20), pady=px(14))
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)
        self.buttons = {}

        def label(parent, size=14, color=TEXT, bold=False, **kwargs):
            return tk.Label(parent, bg=parent["bg"], fg=color, anchor="w", justify="left",
                            font=("Segoe UI", -px(size), "bold" if bold else "normal"), **kwargs)

        def button(parent, key, title, fn, primary=False, **pack):
            b = tk.Button(parent, text=title, command=lambda: self.safe(fn),
                          font=("Segoe UI", -px(13), "bold"),
                          bg=MINT if primary else "#23445d", fg=BG if primary else TEXT,
                          disabledforeground="#7893a6", activebackground=BLUE, activeforeground=BG,
                          padx=px(11), pady=px(7), relief="flat", borderwidth=0, cursor="hand2", takefocus=0)
            b.pack(**(pack or dict(side="left", padx=(0, px(7)))))
            self.buttons[key] = b

        top = tk.Frame(root, bg=BG)
        top.grid(row=0, column=0, sticky="ew", pady=(0, px(12)))
        label(top, 25, TEXT, True, text="MouseSense").pack(side="left")
        label(top, 13, MINT, True, text="3.1").pack(side="left", padx=(4, px(18)))
        self.ident = label(top, 13, SOFT, True)
        self.ident.pack(side="left")
        button(top, "t", "T    Audio to text", self.transcribe, side="right")
        button(top, "h", "H    History", self.history, side="right", padx=px(8))
        upper = tk.Frame(root, bg=BG)
        upper.grid(row=1, column=0, sticky="ew", pady=(0, px(12)))
        upper.columnconfigure(1, weight=1)
        setup = tk.Frame(upper, bg=PANEL, padx=px(16), pady=px(12))
        setup.grid(row=0, column=0, sticky="nsew", padx=(0, px(12)))
        setup.columnconfigure(0, weight=1, minsize=px(316))
        label(setup, 12, BLUE, True, text="01    MOUSE").grid(row=0, sticky="ew")
        row = tk.Frame(setup, bg=PANEL)
        row.grid(row=1, sticky="ew", pady=(px(6), px(8)))
        self.device = ttk.Combobox(row, state="readonly", width=23,
                                   font=("Consolas", -px(13)))
        self.device.pack(side="left", fill="x", expand=True, padx=(0, px(6)))
        self.device.bind("<<ComboboxSelected>>", lambda e: self.safe(self.select))
        button(row, "r", "R   Refresh", self.refresh, side="right")
        setup_row = tk.Frame(setup, bg=PANEL)
        button(setup_row, "c", "C    Check mouse", self.check, fill="x")
        setup_row.grid(row=2, sticky="ew")
        self.checkline = label(setup, 13, SOFT, wraplength=px(304), height=2)
        self.checkline.grid(row=3, sticky="ew", pady=px(5))
        tk.Frame(setup, bg="#29455f", height=1).grid(row=4, sticky="ew", pady=px(6))
        label(setup, 12, BLUE, True, text="02    PLAYBACK SOURCE").grid(row=5, sticky="ew", pady=px(5))
        modes = tk.Frame(setup, bg=PANEL)
        modes.grid(row=6, sticky="ew", pady=(0, px(7)))
        button(modes, "p", "P    Phone audio", lambda: self.switch("phone"), side="left", expand=True, fill="x", padx=(0,4))
        button(modes, "w", "W    PC tones", lambda: self.switch("tones"), side="left", expand=True, fill="x")
        self.audio = tk.Frame(setup, bg=PANEL)
        self.audio.grid(row=7, sticky="nsew")
        adjust = tk.Frame(self.audio, bg=PANEL)
        adjust.pack(fill="x")
        label(adjust, 13, TEXT, True, text="Tone volume").pack(side="left")
        self.volume = tk.DoubleVar(root)
        self.slider = tk.Scale(adjust, from_=0, to=100, resolution=.5, orient="horizontal",
                               variable=self.volume, showvalue=False, bg=MINT, troughcolor="#29455f",
                               activebackground=BLUE, foreground=MINT, highlightthickness=0,
                               borderwidth=1, sliderlength=22, width=16, takefocus=0)
        self.slider.pack(side="left", expand=True, fill="x", padx=8)
        self.level = label(adjust, 14, MINT, True, width=6)
        self.level.config(anchor="e")
        self.level.pack(side="right")
        button(self.audio, "v", "V    Preview PC sound", self.preview, fill="x", pady=px(5))
        self.volume_hint = label(self.audio, 13, SOFT, wraplength=px(302), height=3)
        self.volume_hint.pack(fill="x")
        self.volume.trace_add("write", self.volume_changed)
        self.phone = tk.Frame(setup, bg=PANEL)
        self.phone.grid(row=7, sticky="nsew")
        label(self.phone, 13, TEXT, True, text="Clip and volume  ·  optional").pack(fill="x")
        self.clip = tk.StringVar(root)
        self.entry = tk.Entry(self.phone, textvariable=self.clip, relief="flat", bg="#203e55", fg=TEXT,
                              insertbackground=MINT, readonlybackground=BG, font=("Segoe UI", -px(14)),
                              validate="key", validatecommand=(root.register(lambda v: len(v) <= 80 and
                                  (not v or v.isprintable())), "%P"))
        self.entry.pack(fill="x", ipady=px(5), pady=px(5))
        self.entry.bind("<Return>", lambda event: root.focus_set())
        self.entry.bind("<Escape>", lambda event: root.focus_set())
        label(self.phone, 13, SOFT, height=3, wraplength=px(302),
              text="Hold the phone off the desk. Start with audio paused. Follow the play and stop cues.").pack(fill="x")

        right = tk.Frame(upper, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1, minsize=px(596))
        right.rowconfigure(1, weight=1)
        panel = tk.Frame(right, bg=PANEL, padx=px(18), pady=px(12))
        panel.grid(row=0, sticky="ew", pady=(0,px(12)))
        self.phase = label(panel, 12, BLUE, True)
        self.phase.pack(fill="x")
        self.cue = label(panel, 24, TEXT, True)
        self.cue.pack(fill="x", pady=(px(3),px(7)))
        self.bar = tk.Canvas(panel, height=px(6), bg="#29455f", highlightthickness=0)
        self.bar.pack(fill="x")
        self.status = label(panel, 14, SOFT, wraplength=px(550), height=2)
        self.status.pack(fill="x", pady=px(6))
        controls = tk.Frame(panel, bg=PANEL)
        controls.pack(fill="x")
        button(controls, "space", "Space   Start", self.run, True)
        button(controls, "escape", "Esc   Pause", self.pause)
        button(controls, "e", "E   CSV + TXT", self.export)
        button(controls, "n", "N   New", self.new, side="right")
        table = tk.Frame(right, bg=PANEL, padx=px(18), pady=px(10))
        table.grid(row=1, sticky="nsew")
        self.cells = []
        for i, title in enumerate(["Condition", "Trials", "Avg. change", "Above quiet"]):
            table.columnconfigure(i, weight=1, uniform="stats")
            label(table, 13, SOFT, True, text=title).grid(row=0, column=i, sticky="w", pady=2)
        for j in range(1, 4):
            cells = []
            for k in range(4):
                cell = label(table, 15, MINT if k == 2 else TEXT, k == 0)
                cell.grid(row=j, column=k, sticky="w")
                cells.append(cell)
            self.cells.append(cells)
        self.result = label(table, 14, GOLD, True, wraplength=px(540), height=2)
        self.result.grid(row=4, columnspan=4, sticky="ew", pady=(px(4),0))
        label(table, 12, SOFT, text="Change = test count − baseline count. Above quiet compares changes within a round.").grid(
            row=5, columnspan=4, sticky="w")
        self.chart = ResultsChart(root, height=max(px(172), 146))
        self.chart.grid(row=2, column=0, sticky="nsew")
        label(root, 12, SOFT, text="Mouse reports measure movement only. To transcribe speech, open Audio to text and choose an audio file.").grid(
            row=3, sticky="w", pady=(px(8),0))
        root.bind("<KeyPress>", self.key)
        root.bind("<KeyRelease>", lambda e: self.pressed.discard(e.keysym.lower()))
        # Child controls can lose focus when starting a check from the clip field.
        # Pause only when the entire dashboard has lost keyboard focus.
        root.bind("<FocusOut>", self.check_focus)
        root.bind("<Unmap>", lambda e: self.lost_focus(e) if e.widget == root else None)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.safe(self.refresh)
        root.update_idletasks()
        root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())
        self.loop()

    def key(self, event):
        if event.widget == self.entry and self.entry["state"] == "normal":
            return
        key = event.keysym.lower()
        if key in self.buttons:
            if key not in self.pressed:
                self.pressed.add(key)
                self.buttons[key].invoke()
            return "break"

    def safe(self, fn, redraw=True):
        try:
            fn()
        except (OSError, ValueError, RuntimeError) as exc:
            redraw = True
            self.connected = False
            if self.exp:
                self.exp.checked = False
                try:
                    self.exp.pause(str(exc))
                except (OSError, RuntimeError) as save_error:
                    self.exp.message = f"Could not save. {save_error}"
            else:
                self.status.config(text=str(exc))
        if redraw:
            self.render()

    def save(self):
        self.remember_clip()
        self.dirty = True
        self.exp.s.save(self.folder)
        self.dirty = False

    def refresh(self):
        if self.dirty:
            self.save()
        previous = self.device.get()
        self.connected = False
        self.devices = self.reader.devices()
        names = sorted(self.devices, key=lambda name: ("30FA-1440" not in name, name))
        self.device.config(values=names)
        if not names:
            self.device.set("")
            self.exp = None
            raise OSError("No Windows mouse found. Connect it and press R.")
        self.device.set(previous if previous in names else names[0])
        self.select()

    def remember_clip(self):
        if self.exp and self.exp.s.mode == "phone" and not self.exp.s.volume_locked:
            self.exp.s.phone_label = self.clip.get().strip()

    def switch(self, mode):
        if mode == self.mode or (self.exp and self.exp.stage):
            return
        if self.mode == "tones":
            self.sound.stop()
        if self.exp and self.mode == "phone" and self.clip.get().strip() and not self.exp.s.volume_locked:
            self.save()
        self.mode = mode
        self.select()

    def select(self, fresh=False):
        if self.dirty:
            self.save()
        self.connected = False
        name = self.device.get()
        self.reader.select(self.devices[name])
        session = None
        if not fresh:
            for path in sorted(self.folder.glob("*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True):
                saved = Session.load(path, recover=False)
                if saved.mouse != name:
                    continue
                if self.mode is None:
                    self.mode = "phone" if saved.legacy else saved.mode
                if not saved.legacy and saved.mode == self.mode:
                    session = Session.load(path) if saved.pending else saved
                    break
        self.mode = self.mode or "tones"
        if session is None:
            session = Session(name, source=self.folder.name, mode=self.mode)
        if self.preferred_volume is None:
            self.preferred_volume = session.tone_volume_pct
        elif not session.volume_locked:
            session.tone_volume_pct = self.preferred_volume
        self.exp = Experiment(session, self.reader, self.sound, self.save, self.clock)
        self.clip.set(session.phone_label)
        self.volume.set(session.tone_volume_pct)
        if self.mode == "phone":
            self.exp.message = "Press C and move only this mouse. Leave the song paused until you see Play."
        if session.complete:
            self.exp.message = "Session complete. Press E to export or N for a new session."
        elif session.partial or session.trials:
            why = session.partial[-1]["reason"] if session.partial else "Progress restored."
            self.exp.message = why + " Check the mouse again before resuming."
        if fresh:
            self.save()
        self.connected = True
        self.root.focus_set()

    def volume_changed(self, *_):
        value = self.volume.get()
        self.level.config(text=f"{value:g}%")
        if not self.exp or self.mode != "tones" or self.exp.stage or self.exp.s.volume_locked:
            return
        if self.exp.s.tone_volume_pct != value:
            self.sound.stop()
            self.exp.s.tone_volume_pct = value
            self.preferred_volume = value
            # Save once after the drag, even if no trial is started.
            if self.volume_timer is not None:
                self.root.after_cancel(self.volume_timer)
            self.volume_timer = self.root.after(250, self.save_volume)
            self.exp.message = ("Press V to preview, then Space to start." if self.exp.checked
                                else "Press V to preview, then C to check the mouse.")
            self.render()

    def save_volume(self):
        self.volume_timer = None
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            tmp = self.volume_file.with_suffix(".tmp")
            tmp.write_text(f"{self.preferred_volume:g}", encoding="utf-8")
            tmp.replace(self.volume_file)
        except OSError:
            self.volume_hint.config(text="Could not save the volume. It will be remembered only while the app is open.")

    def preview(self):
        self.sound.prepare(self.exp.s.tone_volume_pct)
        self.sound.play("Preview")
        self.exp.message = f"Preview at {self.exp.s.tone_volume_pct:g}%. Check the speaker sounds comfortable."

    def check(self):
        self.root.focus_set()
        self.remember_clip()
        if self.mode == "tones":
            self.sound.stop()
        self.exp.check()

    def run(self):
        self.remember_clip()
        if self.mode == "tones":
            self.sound.stop()
        self.exp.run()

    def pause(self, reason="Paused by keyboard or button."):
        if self.exp and self.exp.stage:
            self.exp.pause(reason)

    def check_focus(self, event):
        if self.exp and self.exp.stage:
            self.root.after_idle(self.pause_if_unfocused)

    def pause_if_unfocused(self):
        if self.root.focus_displayof() is None:
            self.lost_focus(None)

    def lost_focus(self, event):
        self.pressed.clear()
        if self.exp and self.exp.stage:
            self.safe(lambda: self.pause("Window lost focus or was minimized."))

    def new(self):
        if not self.exp.s.complete and (self.exp.s.trials or self.exp.s.partial):
            if not messagebox.askyesno("New session", "Keep this session on disk and start a new one? Only the latest session for this device reopens automatically."):
                return
        self.select(fresh=True)

    def transcribe(self):
        from speech_demo import open_demo
        if self.mode == "tones":
            self.sound.stop()
        open_demo(self.root)

    def history(self):
        sessions = []
        for path in sorted(self.folder.glob("*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True):
            saved = Session.load(path, recover=False)
            if saved.trials or saved.partial:
                sessions.append(saved)
        if not sessions:
            messagebox.showinfo("History", "Complete a trial to see it here.", parent=self.root)
            return
        window = tk.Toplevel(self.root, bg=BG, padx=18, pady=16)
        window.title("MouseSense  /  Session history")
        window.transient(self.root)
        window.minsize(750, 390)
        window.columnconfigure(0, weight=1)
        window.rowconfigure(3, weight=1)
        tk.Label(window, text="Session history", fg=TEXT, bg=BG, font=("Segoe UI", -21, "bold")).grid(
            row=0, sticky="w", pady=(0, 8))
        choices = []
        for saved in sessions:
            stamp = datetime.fromisoformat(saved.created).astimezone().strftime("%d %b %Y   %H:%M")
            source = "Unverified playback" if saved.legacy else "Phone" if saved.mode == "phone" else "PC tones"
            choices.append(f"{stamp}     /     {source}     /     {len(saved.trials)} of {len(saved.plan)} trials     /     {saved.id[:8]}")
        chooser = ttk.Combobox(window, values=choices, state="readonly", font=("Segoe UI", -15))
        chooser.grid(row=1, sticky="ew")
        detail = tk.Label(window, fg=SOFT, bg=BG, font=("Segoe UI", -14), wraplength=706, justify="left")
        detail.grid(row=2, sticky="w", pady=10)
        chart = ResultsChart(window, height=190)
        chart.grid(row=3, sticky="nsew")
        from tkinter.scrolledtext import ScrolledText
        note = ScrolledText(window, fg=TEXT, bg=BG, font=("Segoe UI", -14), wrap="word",
                            height=9, width=70, relief="flat", padx=5)
        note.grid(row=4, sticky="ew", pady=(10, 0))

        def show(event=None):
            saved = sessions[chooser.current()]
            chart.update_session(saved)
            if saved.legacy:
                caption = "The labels below are PC commands. Phone songs were not synchronized with them."
            elif saved.mode == "phone":
                caption = saved.phone_label or "Phone playback controlled manually"
            else:
                caption = f"PC tone level {saved.tone_volume_pct:g}%"
            detail.config(text=f"{saved.mouse}    •    {len(saved.partial)} interrupted\n{caption}")
            note.config(state="normal")
            note.delete("1.0", "end")
            note.insert("1.0", report(saved))
            note.config(state="disabled")

        chooser.bind("<<ComboboxSelected>>", show)
        chooser.current(0)
        show()
        window.bind("<Escape>", lambda event: window.destroy())
        window.grab_set()
        chooser.focus_set()

    def export(self):
        self.remember_clip()
        dest = self.exp.s.export(self.folder)
        self.exp.message = f"Saved results.txt and three CSV files in sessions / {self.folder.name} / {dest.name}"

    def render(self):
        e = self.exp
        busy = bool(e and e.stage)
        ready = self.connected and not busy and not e.s.complete
        phone = self.mode == "phone"
        audible = bool(e and (phone or e.s.tone_volume_pct > 0))
        locked = bool(e and e.s.volume_locked)
        self.chart.update_session(e.s if e else None)
        self.entry.config(state="normal" if ready and phone and not locked else "readonly")
        self.slider.config(state="normal" if ready and not phone and not locked else "disabled")
        if phone:
            self.audio.grid_remove()
            self.phone.grid()
        else:
            self.phone.grid_remove()
            self.audio.grid()
        for key, selected in (("p", phone), ("w", not phone)):
            self.buttons[key].config(bg=MINT if selected else "#23445d", fg=BG if selected else TEXT,
                                     disabledforeground=BG if selected else "#7893a6")
        self.volume_hint.config(text=(
            f"Volume fixed for this session. Press N to start a new session at {self.preferred_volume:g}%." if locked and not busy else
            "Volume fixed during trials. Press Esc to pause." if locked else
            "Tones muted. Raise the slider to enable preview and start." if e and not audible else
            "Start with low speaker volume. Press V to preview. The slider controls only MouseSense."
        ))
        self.device.config(state="disabled" if busy or self.dirty else "readonly")
        for key, enabled in {"c": ready, "space": ready and e.checked and audible, "escape": busy,
                             "r": not busy, "v": self.connected and not busy and audible and not phone,
                             "p": self.connected and not busy, "w": self.connected and not busy,
                             "h": not busy, "t": not busy,
                             "n": self.connected and not busy, "e": e and not busy}.items():
            self.buttons[key].config(state="normal" if enabled else "disabled")
        self.bar.delete("all")
        if not e:
            self.ident.config(text="")
            self.phase.config(text="DEVICE SETUP")
            self.cue.config(text="Select a mouse")
            self.checkline.config(text="")
            self.result.config(text="")
            for cells in self.cells:
                for cell in cells:
                    cell.config(text="—")
            return
        s = e.s
        self.ident.config(text=f"{s.source.upper()}   /   SESSION {s.id[:8].upper()}")
        self.buttons["space"].config(text="Space   Resume" if (s.trials or s.partial) and not s.complete else "Space   Start",
                                     bg=MINT if ready and e.checked else "#23445d",
                                     fg=BG if ready and e.checked else TEXT)
        self.phase.config(text=f"{len(s.trials)} / {len(s.plan)} COMPLETE     •     {len(s.partial)} INTERRUPTED     •     {'PHONE' if phone else 'PC TONES'}")
        self.cue.config(fg=TEXT)
        self.cue.config(text="Session complete" if s.complete else "Ready to start" if e.checked else "Mouse check needed")
        self.status.config(text=e.message)
        if s.checks:
            last = s.checks[-1]
            info = f"Last check    •    Moving  {last['move']} in 4 s\nIdle movement    •    {last['idle']} in 5 s"
        else:
            info = "Move for 4 s, let go for 3 s, then stay still for 5 s."
        self.checkline.config(text=info)
        for cell in self.cells[-1]:
            cell.config(text="")
        for cells, (condition, (n, avg, wins, pairs)) in zip(self.cells, summary(s).items()):
            for cell, value in zip(cells, (condition, n, f"{avg:+.1f}" if n else "—",
                                           f"{wins} / {pairs}" if pairs and condition != s.conditions[0] else "—")):
                cell.config(text=value)
        self.result.config(text=verdict(s))
        if busy:
            self.timer()

    def timer(self):
        e = self.exp
        duration = DURATIONS[e.stage]
        elapsed = self.clock() - e.started
        cue = CUES.get(e.stage, "")
        hint = "Move only the selected mouse. Stop when prompted." if e.stage == "Move" else "Keep the mouse and desk still."
        color = TEXT
        if e.s.pending or e.stage == "PhoneStop":
            row = e.s.pending or e.s.trials[-1]
            self.phase.config(text=f"ROUND {row['block']} / {BLOCKS}     •     TRIAL {row['trial']} / {len(e.s.plan)}")
            hint = "Keep still through both periods, even if you hear nothing. Esc pauses this trial."
            if e.s.mode == "phone":
                playing = row["condition"] == "Phone audio"
                if e.stage in ("Countdown", "Still"):
                    hint = "Keep your phone silent. Wait for the next instruction."
                elif e.stage == "PhoneAction":
                    cue = "Play phone audio now" if playing else "Keep the phone silent"
                    hint = "Use your phone away from the desk. No movement is being counted yet."
                    color = MINT if playing else BLUE
                elif e.stage == "PhoneSettle":
                    cue = "Hands off the desk"
                    hint = "Let the clip keep playing." if playing else "Leave the clip paused."
                elif e.stage == "Test":
                    cue = "Measuring phone audio" if playing else "Measuring quiet"
                    hint = "Keep still. If playback did not match the cue, press Esc to retry."
                elif e.stage == "PhoneStop":
                    cue = "Pause phone audio now" if playing else "Keep the phone silent"
                    color = GOLD if playing else BLUE
                    hint = "Trial saved. Check that playback is paused before the next baseline."
        self.cue.config(text=f"{cue}   ·   {max(0, math.ceil(duration-elapsed))} s", fg=color)
        self.status.config(text=hint)
        self.bar.delete("all")
        self.bar.create_rectangle(0, 0, self.bar.winfo_width()*min(1, elapsed/duration), 6,
                                  fill=MINT, outline="")

    def loop(self):
        if self.exp and self.exp.stage:
            before = self.exp.stage
            self.safe(self.exp.tick, redraw=False)
            if self.exp.stage != before:
                self.render()
            elif self.exp.stage:
                self.timer()
        self.next_tick = self.root.after(16 if self.exp and self.exp.stage else 60, self.loop)

    def close(self):
        self.safe(lambda: self.pause("Window closed."))
        if self.dirty and not messagebox.askyesno("Unsaved results", "Saving failed. Close without saving the latest progress?"):
            return
        self.root.after_cancel(self.next_tick)
        if self.volume_timer is not None:
            self.root.after_cancel(self.volume_timer)
            self.save_volume()
        self.root.destroy()


def main():
    ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    root.withdraw()
    try:
        reader = MouseReader()
        try:
            sound = Sound()
            try:
                app = App(root, reader, sound)
                if sys.argv[1:] == ["--check-startup"]:
                    print("MouseSense startup check. Devices found:", len(app.devices))
                    app.close()
                    return
                root.deiconify()
                root.mainloop()
            finally:
                sound.close()
        finally:
            reader.close()
    except OSError as exc:
        messagebox.showerror("MouseSense could not start", f"{exc}\nCheck mouse_reader.dll and 64-bit Python.")
        raise


if __name__ == "__main__":
    main()
