"""MouseSense V3 trial logic. Times are monotonic seconds, counts are period totals."""
import csv
import json
import random
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from statistics import mean

CONDITIONS = ("Silence", "220 Hz", "440 Hz")
PHONE_CONDITIONS = ("Quiet", "Phone audio")
MODES = {"tones": CONDITIONS, "phone": PHONE_CONDITIONS}
DEFAULT_VOLUME = 10.0
LEGACY_VOLUME = 5.5
BLOCKS = 6
SECONDS = 5
COUNTDOWN = 3
LIMIT = 0.25
DURATIONS = {"Move": 4, "Settle": COUNTDOWN, "Idle": SECONDS,
             "Countdown": COUNTDOWN, "Still": SECONDS, "Test": SECONDS,
             "PhoneAction": 5, "PhoneSettle": 3, "PhoneStop": 5}
MEASURED = {"Move", "Idle", "Still", "Test"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def schedule(conditions=CONDITIONS):
    return [c for _ in range(BLOCKS) for c in random.sample(conditions, len(conditions))]


@dataclass
class Session:
    mouse: str
    source: str = "physical"
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created: str = field(default_factory=now)
    plan: list | None = None
    checks: list = field(default_factory=list)
    trials: list = field(default_factory=list)
    partial: list = field(default_factory=list)
    pending: dict | None = None
    tone_volume_pct: float = DEFAULT_VOLUME
    mode: str = "tones"
    phone_label: str = ""
    legacy: bool = False

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError("Unknown experiment mode.")
        if self.plan is None:
            self.plan = schedule(self.conditions)
        elif any(condition not in self.conditions for condition in self.plan):
            raise ValueError("Trial plan does not match this experiment mode.")

    @property
    def conditions(self):
        return MODES[self.mode]

    @property
    def volume_locked(self):
        return bool(self.pending or self.trials or self.partial)

    @property
    def complete(self):
        return len(self.trials) == len(self.plan)

    def save(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (self.id + ".json")
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(path)

    def interrupt(self, reason):
        if self.pending:
            self.partial.append(dict(self.pending, reason=reason, stopped=now()))
            self.pending = None

    @classmethod
    def load(cls, path, *, recover=True):
        data = json.loads(path.read_text(encoding="utf-8"))
        # Earlier V3 sessions all used a fixed peak of 1800 out of 32767.
        data.setdefault("tone_volume_pct", LEGACY_VOLUME)
        # Older records label the app's requested tones, even if the speaker
        # was actually connected to a phone. Keep their original rows intact.
        if "mode" not in data:
            data["legacy"] = True
        session = cls(**data)
        if not 0 <= session.tone_volume_pct <= 100:
            raise ValueError("Invalid saved tone volume.")
        if session.id != path.stem or session.source != path.parent.name:
            raise ValueError("Session ID or data source does not match the folder.")
        if session.pending and recover:
            session.interrupt("Unexpected exit. Only the last saved stage is known.")
            session.save(path.parent)
        return session

    def export(self, folder):
        dest = folder / self.id
        dest.mkdir(parents=True, exist_ok=True)
        label = self.phone_label.strip() if self.mode == "phone" else ""
        if label.startswith(("=", "+", "-", "@")):
            label = "'" + label
        common = dict(session_id=self.id, source=self.source, mode=self.mode,
                      legacy=self.legacy, phone_label=label, mouse=self.mouse,
                      created_utc=self.created, period_seconds=SECONDS)
        for name, rows, columns in [
            ("trials", self.trials, "trial block condition started still test change still_s test_s"),
            ("partial", self.partial, "trial block condition started stage still still_s test elapsed_s partial_count stopped reason"),
            ("checks", self.checks, "started move_seconds move idle_seconds idle passed")
        ]:
            with (dest / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
                settings = {} if name == "checks" else {
                    "tone_volume_pct": self.tone_volume_pct if self.mode == "tones" else ""}
                out = csv.DictWriter(f, fieldnames=[*common, *columns.split(), *settings])
                out.writeheader()
                for row in rows:
                    out.writerow({**common, **row, **settings})
        (dest / "results.txt").write_text(report(self), encoding="utf-8")
        return dest


def summary(session):
    # Compare like periods within each randomized block. Ties are not wins.
    by_condition = {c: {} for c in session.conditions}
    for row in session.trials:
        by_condition[row["condition"]][row["block"]] = row["change"]
    silence = by_condition[session.conditions[0]]
    result = {}
    for c, values in by_condition.items():
        paired = values.keys() & silence.keys()
        wins = sum(values[b] > silence[b] for b in paired)
        result[c] = (len(values), mean(values.values()) if values else None,
                     wins, len(paired))
    return result


def verdict(session):
    if session.legacy:
        return "Earlier session. Actual speaker playback is unverified."
    if session.mode == "phone":
        if not session.complete:
            return "Inconclusive so far. Finish all six rounds of phone audio and quiet."
        _, _, wins, pairs = summary(session)["Phone audio"]
        if wins == pairs == BLOCKS:
            return "Larger changes in all six phone audio trials. Repeat to check the pattern."
        return f"Inconclusive. Phone audio exceeded quiet in {wins} of {pairs} rounds."
    if not session.complete:
        return "Inconclusive so far. Finish all six blocks to compare tones with silence."
    candidates = [c for c, (_, _, wins, n) in summary(session).items()
                  if c != "Silence" and wins == n == BLOCKS]
    if not candidates:
        return "Inconclusive. Neither tone beat silence in every block."
    return "Higher in all six blocks at " + " and ".join(candidates) + ". Repeat independently."


def report(session):
    """Explain aggregate results without attributing motion to sound."""
    lines = [f"MouseSense   /   {session.id[:8].upper()}   /   {session.source}",
             f"{len(session.trials)} of {len(session.plan)} trials complete. "
             f"{len(session.partial)} interrupted attempts excluded."]
    if session.legacy:
        lines.append("Original playback was unverified. The old labels describe PC commands only.")
    elif session.mode == "phone":
        lines.append("Phone playback was controlled manually. MouseSense could not verify the audio.")
        if session.phone_label:
            lines.append("Clip and volume supplied by the user — " + session.phone_label)
    else:
        lines.append(f"PC tones were set to {session.tone_volume_pct:g}% in the app.")
    groups = session.conditions if not session.legacy else ("All trials",)
    for name in groups:
        rows = [r for r in session.trials if session.legacy or r["condition"] == name]
        if not rows:
            continue
        before = sum(r["still"] for r in rows)
        test = sum(r["test"] for r in rows)
        active = sum(r["test"] > 0 for r in rows)
        lines.append(f"{name} — {active} of {len(rows)} test periods had movement. "
                     f"Total reports went from {before} during baselines to {test} during tests.")
    lines.extend(["", verdict(session),
                  "These counts cannot identify pitch, loudness, words or the cause of movement."])
    return "\n".join(lines) + "\n"


class Experiment:
    """One foreground experiment. The UI supplies the clock, reader, audio and storage."""
    def __init__(self, session, reader, sound, save, clock):
        self.s, self.reader, self.sound = session, reader, sound
        self.save, self.clock = save, clock
        self.stage = None
        self.checked = False
        self.message = "Check the mouse first. Move only the mouse you want to test."

    def enter(self, stage):
        if self.s.pending:
            self.s.pending["stage"] = stage
        if stage == "Test" and self.s.mode == "tones":
            self.sound.play(self.s.pending["condition"])
        if stage in MEASURED:
            self.reader.begin()
        self.stage = stage
        self.started = self.last = self.clock()

    def check(self):
        if self.stage or self.s.complete:
            return
        self.reader.status()
        self.checked = False
        self.check_time = now()
        self.enter("Move")

    def run(self):
        if self.stage or self.s.complete or not self.checked:
            return
        self.reader.status()
        if self.s.mode == "tones":
            self.sound.prepare(self.s.tone_volume_pct)
        index = len(self.s.trials)
        self.s.pending = dict(trial=index + 1, block=index // len(self.s.conditions) + 1,
                              condition=self.s.plan[index], started=now(), stage="Countdown")
        self.save()
        self.enter("Countdown")

    def pause(self, reason):
        stage = self.stage
        self.stage = None
        if self.s.mode == "tones":
            self.sound.stop()
        elif stage in {"PhoneAction", "PhoneSettle", "Test", "PhoneStop"}:
            reason += " Stop playback on your phone."
        count = self.reader.end() if stage in MEASURED else None
        if self.s.pending:
            if stage == self.s.pending["stage"]:
                self.s.pending.update(elapsed_s=round(self.clock() - self.started, 3),
                                      partial_count=count)
            self.s.interrupt(reason)
        self.message = reason
        self.save()

    def tick(self):
        if not self.stage:
            return
        self.reader.status()
        t = self.clock()
        if t - self.last > LIMIT:
            self.pause("Timer delayed over 250 ms. Retry when the computer is ready.")
            return
        self.last = t
        stage = self.stage
        if t - self.started < DURATIONS[stage]:
            return
        count = self.reader.end() if stage in MEASURED else None
        self.stage = None
        if stage == "Move":
            self.move = count
            self.enter("Settle")
        elif stage == "Settle":
            self.enter("Idle")
        elif stage == "Idle":
            # A practical device check, not a sensor calibration.
            self.checked = self.move >= 20 and self.move / DURATIONS["Move"] > 2 * count / DURATIONS["Idle"]
            self.s.checks.append(dict(started=self.check_time, move_seconds=DURATIONS["Move"],
                                      move=self.move, idle_seconds=DURATIONS["Idle"],
                                      idle=count, passed=self.checked))
            self.message = ("Mouse verified. Press Space when ready." if self.checked else
                            "Movement unclear. Try another device or move steadily for four seconds.")
            self.save()
        elif stage == "Countdown":
            self.enter("Still")
        elif stage == "Still":
            self.s.pending.update(still=count, still_s=round(t - self.started, 4))
            # Run the same unmeasured intervals for quiet and phone audio.
            self.enter("PhoneAction" if self.s.mode == "phone" else "Test")
        elif stage == "PhoneAction":
            self.enter("PhoneSettle")
        elif stage == "PhoneSettle":
            self.enter("Test")
        elif stage == "Test":
            if self.s.mode == "tones":
                self.sound.stop()
            row = self.s.pending
            row.pop("stage")
            row.update(test=count, change=count - row["still"], test_s=round(t - self.started, 4))
            self.s.trials.append(row)
            self.s.pending = None
            self.save()
            if self.s.mode == "phone":
                self.enter("PhoneStop")
            else:
                self.next_trial()
        elif stage == "PhoneStop":
            self.next_trial()

    def next_trial(self):
        if self.s.complete:
            self.message = "Session complete. Press E to export your results."
        else:
            self.run()
