"""Gym and martial arts trainer. Fixed programmes and a local log; works offline."""

from dataclasses import dataclass
from datetime import date
import re

from .storage import Store

FOCUSES = ("gym", "martial", "both")
MAX_DAYS = 5
MAX_NOTE = 300
SAFETY = (
    "Stop if you feel sharp pain, dizziness or chest pain. "
    "If you have an injury or a health condition, ask a doctor before you start."
)


@dataclass(frozen=True)
class Level:
    sets: int
    spare: str
    rounds: int
    minutes: int


LEVELS = {
    "beginner": Level(2, "3", 4, 2),
    "intermediate": Level(3, "2", 6, 2),
    "advanced": Level(4, "1 to 2", 6, 3),
}


@dataclass(frozen=True)
class Session:
    title: str
    items: tuple[str, ...]
    martial: bool = False


# Gym items are exercises with a rep target. Martial items are solo drills, one per round.
FULL = (
    Session("Full body A", ("Squat, 6-10 reps", "Bench press or push-up, 6-10 reps", "Row, 8-12 reps",
                            "Plank, 20-45 seconds")),
    Session("Full body B", ("Romanian deadlift, 8-10 reps", "Overhead press, 6-10 reps",
                            "Lat pulldown or pull-up, 6-12 reps", "Dead bug, 8-12 reps each side")),
    Session("Full body C", ("Lunge or split squat, 8-12 reps each side", "Incline press, 8-12 reps",
                            "Seated row, 8-12 reps", "Farmer's carry, 30-40 seconds")),
)
SPLIT = (
    Session("Upper body A", ("Bench press, 6-10 reps", "Row, 6-10 reps", "Overhead press, 8-12 reps",
                             "Lat pulldown or pull-up, 8-12 reps", "Biceps curl, 10-15 reps")),
    Session("Lower body A", ("Squat, 6-10 reps", "Romanian deadlift, 8-10 reps", "Calf raise, 10-15 reps",
                             "Plank, 20-45 seconds")),
    Session("Upper body B", ("Incline press, 8-12 reps", "Seated row, 8-12 reps", "Lateral raise, 12-15 reps",
                             "Face pull, 12-15 reps", "Triceps pushdown, 10-15 reps")),
    Session("Lower body B", ("Deadlift, 5-8 reps", "Lunge or split squat, 8-12 reps each side",
                             "Leg curl, 10-15 reps", "Dead bug, 8-12 reps each side")),
)
CONDITIONING = Session("Conditioning and core", (
    "Brisk incline walk, bike or row, 20-30 minutes at a pace where you can still talk",
    "Side plank, 20-40 seconds each side", "Farmer's carry, 30-40 seconds",
))
MARTIAL = (
    Session("Striking basics", ("Stance and guard, moving slowly", "Jab and cross", "Front kick, both legs",
                                "Jab, cross, front kick"), True),
    Session("Footwork and defence", ("Step in, out and sideways in stance", "Slip and roll under imagined punches",
                                     "Block or parry, then reply with a cross", "Circle away after each reply"), True),
    Session("Solo grappling movement", ("Hip escapes, both sides", "Bridges, controlled", "Technical stand-ups",
                                        "Slow sprawls, back to stance"), True),
    Session("Combinations", ("Jab, cross, hook", "Jab, cross, low kick", "Hook, cross, step out",
                             "Free shadow-boxing using all of them"), True),
    Session("Conditioning rounds", ("Light shadow-boxing", "Knee strikes, alternating",
                                    "Push-ups or plank, steady pace", "Shadow-boxing at a strong, controlled pace"), True),
)


@dataclass(frozen=True)
class Programme:
    focus: str
    days: int
    level: str

    @classmethod
    def parse(cls, text: str) -> "Programme":
        """Read "FOCUS DAYS LEVEL". Raises ValueError with a readable reason."""
        parts = text.lower().split()
        if len(parts) != 3:
            raise ValueError("give a focus, days a week and a level, such as gym 3 beginner")
        focus, days, level = parts
        if focus not in FOCUSES:
            raise ValueError("focus must be one of: " + ", ".join(FOCUSES))
        if days not in {str(n) for n in range(1, MAX_DAYS + 1)}:
            raise ValueError(f"days must be a number from 1 to {MAX_DAYS}")
        if level not in LEVELS:
            raise ValueError("level must be one of: " + ", ".join(LEVELS))
        return cls(focus, int(days), level)

    def __str__(self):
        return f"{self.focus} {self.days} {self.level}"

    def sessions(self) -> tuple[Session, ...]:
        if self.focus == "martial":
            return MARTIAL[:self.days]
        if self.focus == "both":
            # Alternate, starting with the gym, so similar work is spread out.
            return tuple((MARTIAL if n % 2 else FULL)[n // 2] for n in range(self.days))
        if self.days <= len(FULL):
            return FULL[:self.days]
        return SPLIT if self.days == 4 else (*SPLIT[:2], CONDITIONING, *SPLIT[2:])

    def render(self, session: Session) -> str:
        level = LEVELS[self.level]
        if session.martial:
            lines = [
                "Warm up: 5-10 minutes of easy skipping, hip circles and arm circles",
                *(f"Round {n + 1}: {session.items[n % len(session.items)]}" for n in range(level.rounds)),
                f"Each round is {level.minutes} minutes, then rest 1 minute. Work alone, without contact.",
            ]
        else:
            lines = [
                "Warm up: 5-10 minutes of easy cardio, then light practice sets",
                *(f"- {item}" + ("" if "minutes" in item else f", {level.sets} sets") for item in session.items),
                f"Finish each set with about {level.spare} good reps left. Rest 1-3 minutes between sets.",
                "When you reach the top of a rep range in every set, add a little weight next time.",
            ]
        return "\n".join([session.title, *lines])


LIFT = re.compile(r"(?P<name>.+?)\s+(?P<weight>\d{1,4}(?:\.\d{1,2})?)\s*[x×]\s*(?P<reps>\d{1,3})", re.IGNORECASE)


def _name(text: str) -> str:
    name = " ".join(text.lower().split())
    if not 0 < len(name) <= 50:
        raise ValueError("use an exercise name of up to 50 characters")
    return name


def _lift(row) -> str:
    load = f"{row['weight']:g} {row['unit']}" if row["weight"] else "bodyweight"
    return f"{load} x {row['reps']}"


class Trainer:
    def __init__(self, store: Store):
        self.store = store

    def programme(self) -> Programme | None:
        try:
            return Programme.parse(self.store.setting("training") or "")
        except ValueError:
            return None

    def _position(self, programme: Programme) -> int:
        value = self.store.setting("training_next") or "0"
        return int(value) % programme.days if value.isascii() and value.isdigit() and len(value) < 4 else 0

    def setup(self, text: str) -> str:
        programme = Programme.parse(text)
        self.store.start_programme(str(programme))
        return f"{self.week()}\n\n{SAFETY}\nType /train to see your first workout."

    def _required(self) -> Programme:
        programme = self.programme()
        if programme is None:
            raise ValueError("no programme yet. Start with /train setup gym 3 beginner")
        return programme

    def next(self) -> str:
        programme = self._required()
        session = programme.sessions()[self._position(programme)]
        note = ("You already logged a workout today, so rest is fine. Next time:\n"
                if self.store.trained_on(date.today().isoformat()) else "")
        return f"{note}{programme.render(session)}\n\nType /train done when you finish."

    def week(self) -> str:
        programme = self._required()
        position = self._position(programme)
        return "\n".join([
            f"Programme: {programme.focus}, {programme.days} a week, {programme.level}",
            *(f"{n + 1}. {session.title}{' (next)' if n == position else ''}"
              for n, session in enumerate(programme.sessions())),
        ])

    def done(self, note: str) -> str:
        programme = self._required()
        if len(note) > MAX_NOTE:
            raise ValueError(f"the note is too long (maximum {MAX_NOTE} characters)")
        sessions, position = programme.sessions(), self._position(programme)
        following = (position + 1) % programme.days
        self.store.log_workout(date.today().isoformat(), sessions[position].title, note, str(following))
        return f"Well done. Logged: {sessions[position].title}. Next: {sessions[following].title}."

    def lift(self, text: str, unit: str) -> str:
        match = LIFT.fullmatch(text)
        if match is None:
            return self._history(_name(text))
        name, reps = _name(match["name"]), int(match["reps"])
        if reps < 1:
            raise ValueError("reps must be 1 or more")
        before = self.store.lifts(name)
        self.store.log_lift(date.today().isoformat(), name, float(match["weight"]), unit, reps)
        now = self.store.lifts(name)[0]
        previous = f" Last time: {_lift(before[0])}." if before else ""
        return f"Logged: {name} {_lift(now)}.{previous}"

    def _history(self, name: str) -> str:
        rows = self.store.lifts(name)
        if not rows:
            raise ValueError(f"nothing logged for {name}. Log a set like this: /train lift squat 60x5")
        lines = [f"{name}:", *(f"{row['day']}: {_lift(row)}" for row in rows[:10])]
        # Kilograms and pounds are never compared with each other.
        for unit in sorted({row["unit"] for row in rows}):
            best = max((row for row in rows if row["unit"] == unit), key=lambda row: (row["weight"], row["reps"]))
            lines.append(f"Heaviest: {_lift(best)} ({best['day']})")
        return "\n".join(lines)

    @staticmethod
    def describe(row) -> str:
        if row["kind"] == "lift":
            return f"{row['day']}: {row['name']} {_lift(row)}"
        return f"{row['day']}: {row['name']}" + (f" - {row['note']}" if row["note"] else "")

    def log(self) -> str:
        return "\n".join(self.describe(row) for row in self.store.training_log(20)) or "Nothing logged yet."

    def last(self):
        return next(iter(self.store.training_log(1)), None)

    def undo(self, entry_id: int) -> str:
        return "Entry removed." if self.store.delete_training(entry_id) else "No such entry."
