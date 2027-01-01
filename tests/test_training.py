"""Gym and martial arts trainer (v0.4)."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from alfred.core import Alfred
from alfred.storage import Store
from alfred.training import FOCUSES, LEVELS, MAX_DAYS, Programme


class ProgrammeTests(unittest.TestCase):
    def test_every_programme_is_complete(self):
        for focus in FOCUSES:
            for days in range(1, MAX_DAYS + 1):
                for level in LEVELS:
                    with self.subTest(focus=focus, days=days, level=level):
                        programme = Programme.parse(f"{focus} {days} {level}")
                        sessions = programme.sessions()
                        self.assertEqual(len({s.title for s in sessions}), days)
                        for session in sessions:
                            self.assertIn("Warm up", programme.render(session))

    def test_both_alternates(self):
        kinds = [s.martial for s in Programme.parse("both 5 beginner").sessions()]
        self.assertEqual(kinds, [False, True, False, True, False])

    def test_level_changes_amount(self):
        gym = {level: Programme("gym", 1, level) for level in LEVELS}
        self.assertIn("Squat, 6-10 reps, 2 sets", gym["beginner"].render(gym["beginner"].sessions()[0]))
        self.assertIn("Squat, 6-10 reps, 4 sets", gym["advanced"].render(gym["advanced"].sessions()[0]))
        martial = Programme("martial", 1, "intermediate")
        text = martial.render(martial.sessions()[0])
        self.assertIn("Round 6:", text)
        self.assertNotIn("Round 7:", text)


class TrainerTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.model = Mock()
        self.model.ask.return_value = "answer"
        self.alfred = Alfred(self.store, self.model)

    def say(self, text):
        return self.alfred.handle(text)

    def test_setup_then_work_through_the_week(self):
        reply = self.say("/train setup GYM 2 beginner")
        self.assertFalse(reply.error)
        self.assertIn("1. Full body A (next)", reply.text)
        self.assertIn("ask a doctor", reply.text)
        self.assertTrue(self.say("/train").text.startswith("Full body A"))
        self.assertIn("Next: Full body B", self.say("/train done felt good").text)
        self.assertIn("already logged a workout today", self.say("/train").text)
        self.assertIn("2. Full body B (next)", self.say("/train week").text)
        self.assertIn("Next: Full body A", self.say("/train done").text)
        self.assertIn("Full body A - felt good", self.say("/train log").text)

    def test_progress_persists_and_new_setup_keeps_log(self):
        self.say("/train setup gym 3 beginner")
        self.say("/train done")
        other = Store(self.path)
        self.addCleanup(other.close)
        self.assertIn("2. Full body B (next)", Alfred(other).handle("/train week").text)
        self.assertIn("1. Striking basics (next)", self.say("/train setup martial 2 advanced").text)
        self.assertIn("Full body A", self.say("/train log").text)

    def test_needs_setup(self):
        for text in ("/train", "/train week", "/train done"):
            self.assertIn("/train setup gym 3 beginner", self.say(text).text)
            self.assertTrue(self.say(text).error)
        self.assertEqual(self.say("/train log").text, "Nothing logged yet.")
        self.assertEqual(self.say("/train undo").text, "Nothing logged yet.")

    def test_invalid(self):
        self.say("/train setup gym 3 beginner")
        for text in ["/train setup", "/train setup yoga 3 beginner", "/train setup gym 0 beginner",
                     "/train setup gym 6 beginner", "/train setup gym 3 expert", "/train other", "/train week now",
                     "/train lift", "/train lift squat", "/train lift squat 60x0", "/train lift " + "a" * 51 + " 60x5",
                     "/train done " + "a" * 301]:
            with self.subTest(text=text[:40]):
                self.assertTrue(self.say(text).error)
        self.assertEqual(self.say("/train log").text, "Nothing logged yet.")

    def test_lifts(self):
        self.assertEqual(self.say("/train lift Bench  Press 57.5x8").text, "Logged: bench press 57.5 kg x 8.")
        self.assertEqual(self.say("/train lift bench press 60 x 5").text,
                         "Logged: bench press 60 kg x 5. Last time: 57.5 kg x 8.")
        self.say("/train lift bench press 55x10")
        text = self.say("/train lift BENCH PRESS").text
        self.assertIn("Heaviest: 60 kg x 5", text)
        self.assertEqual(self.say("/train lift push-up 0x20").text, "Logged: push-up bodyweight x 20.")

    def test_units_are_not_mixed(self):
        self.say("/train lift squat 100x5")
        self.say("/settings units imperial")
        self.say("/train lift squat 200x5")
        text = self.say("/train lift squat").text
        self.assertIn("Heaviest: 100 kg x 5", text)
        self.assertIn("Heaviest: 200 lb x 5", text)

    def test_undo_asks_and_moves_programme_back(self):
        self.say("/train setup gym 3 beginner")
        self.say("/train done")
        self.assertIn("Full body A)?", self.say("/train undo").text)
        self.say("no")
        self.assertIn("2. Full body B (next)", self.say("/train week").text)
        self.say("/train undo")
        self.assertEqual(self.say("yes").text, "Entry removed.")
        self.assertIn("1. Full body A (next)", self.say("/train week").text)

    def test_undo_lift_keeps_programme_position(self):
        self.say("/train setup gym 3 beginner")
        self.say("/train done")
        self.say("/train lift squat 600x5")
        self.say("/train undo")
        self.say("yes")
        self.assertTrue(self.say("/train lift squat").error)
        self.assertIn("2. Full body B (next)", self.say("/train week").text)

    def test_undo_old_workout_does_not_move_new_programme(self):
        self.say("/train setup gym 3 beginner")
        self.say("/train done")
        self.say("/train done")
        self.say("/train setup martial 3 beginner")
        self.say("/train undo")
        self.assertEqual(self.say("yes").text, "Entry removed.")
        self.assertIn("1. Striking basics (next)", self.say("/train week").text)

    def test_many_sets_do_not_hide_todays_workout(self):
        self.say("/train setup gym 3 beginner")
        self.say("/train done")
        for _ in range(25):
            self.say("/train lift squat 60x5")
        self.assertIn("already logged a workout today", self.say("/train").text)

    def test_damaged_settings_do_not_crash(self):
        self.say("/train setup gym 3 beginner")
        for value in ("x", "-1", "99", "²"):
            self.store.save_setting("training_next", value)
            self.assertFalse(self.say("/train").error)
        self.store.save_setting("training", "broken")
        self.assertTrue(self.say("/train").error)

    def test_log_is_not_sent_to_model(self):
        self.say("/train setup gym 3 beginner")
        self.say("/train done private-note")
        self.say("/ask hello")
        self.assertNotIn("private-note", str(self.model.ask.call_args))


if __name__ == "__main__":
    unittest.main()
