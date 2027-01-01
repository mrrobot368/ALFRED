"""Permissions, weather and recipes (v0.3). No test uses the network."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

from alfred.cli import main
from alfred.core import Alfred
from alfred.permissions import Action, needs_approval
from alfred.storage import Store
from alfred.web import MAX_BYTES, LookupFailed, get_json

PARIS = {"name": "Paris", "admin1": "Île-de-France", "country": "France", "country_code": "FR",
         "latitude": 48.85, "longitude": 2.35}
TEXAS = {"name": "Paris", "admin1": "Texas", "country": "United States", "country_code": "US",
         "latitude": 33.66, "longitude": -95.55}
FORECAST = {
    "current": {"temperature_2m": 11.6, "apparent_temperature": 9.2, "weather_code": 61, "wind_speed_10m": 14.4},
    "daily": {"time": ["2027-01-01", "2027-01-02"], "weather_code": [3, 1234],
              "temperature_2m_max": [12.4, 8], "temperature_2m_min": [5.5, -0.6],
              "precipitation_probability_max": [80, None]},
}
SOUP = {"strMeal": "Leek Soup", "strArea": "French", "strCategory": "Starter",
        "strInstructions": "Chop.\r\n\r\nBoil.", "strIngredient1": "Leek", "strMeasure1": "2 ",
        "strIngredient2": "Salt", "strMeasure2": " ", "strIngredient3": "", "strIngredient4": None}


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.alfred = Alfred(self.store)

    def say(self, text):
        return self.alfred.handle(text)


class PermissionTests(Base):
    def setUp(self):
        super().setUp()
        self.say("/remember city Paris")

    def test_rules(self):
        self.assertEqual({a for a in Action if needs_approval(a)}, {Action.SPEND, Action.SEND, Action.DELETE})
        self.assertTrue(needs_approval("something new"))
        self.assertIn("Delete anything: asks you first", self.say("/permissions").text)

    def test_delete_waits_for_yes(self):
        self.assertIn("Delete the memory city?", self.say("/forget city").text)
        self.assertEqual(self.store.recall("city"), "Paris")
        self.assertEqual(self.say(" YES ").text, "Memory removed.")
        self.assertIsNone(self.store.recall("city"))

    def test_any_other_answer_cancels(self):
        for answer in ["no", "", "yes please", "/time", "/unknown", "a" * 8001]:
            with self.subTest(answer=answer[:20]):
                self.say("/forget city")
                self.assertIn("Cancelled", self.say(answer).text)
                self.say("yes")
                self.assertEqual(self.store.recall("city"), "Paris")

    def test_new_request_replaces_old_one(self):
        self.say("/remember pet Rex")
        self.say("/forget city")
        self.say("/forget pet")
        self.say("yes")
        self.assertEqual(self.store.recall("city"), "Paris")
        self.assertIsNone(self.store.recall("pet"))

    def test_missing_memory_is_not_asked_about(self):
        self.assertEqual(self.say("/forget other").text, "No such memory.")
        self.assertIsNone(self.alfred.pending)

    def test_model_reply_cannot_approve(self):
        model = Mock()
        model.ask.return_value = "yes"
        alfred = Alfred(self.store, model)
        alfred.handle("/forget city")
        alfred.handle("/ask approve it")
        self.assertEqual(self.store.recall("city"), "Paris")

    def test_one_shot_needs_yes_flag(self):
        command = ["--db", str(self.path), "-c", "/forget city"]
        with patch("builtins.print") as output:
            self.assertEqual(main(command), 2)
            self.assertIn("Nothing was done", output.call_args.args[0])
            self.assertEqual(self.store.recall("city"), "Paris")
            self.assertEqual(main([*command, "--yes"]), 0)
        self.assertIsNone(self.store.recall("city"))

    def test_yes_flag_needs_command(self):
        with patch("sys.stderr"), self.assertRaises(SystemExit):
            main(["--yes"])


class WeatherTests(Base):
    def setUp(self):
        super().setUp()
        patcher = patch("alfred.weather.get_json", side_effect=self.reply)
        self.get = patcher.start()
        self.addCleanup(patcher.stop)
        self.places = {"results": [PARIS, TEXAS]}
        self.forecast = FORECAST

    def reply(self, url, params):
        return self.places if "geocoding" in url else self.forecast

    def test_report(self):
        self.assertEqual(self.say("/weather Paris").text, "\n".join([
            "Paris, Île-de-France, France: light rain, 12°C (feels like 9°C), wind 14 km/h",
            "2027-01-01: overcast, 6 to 12°C, chance of rain or snow 80%",
            "2027-01-02: unknown, -1 to 8°C, chance of rain or snow ?%",
            "Weather data by Open-Meteo.com",
        ]))
        self.assertEqual(self.get.call_args.args[1]["temperature_unit"], "celsius")

    def test_region_or_country_narrows(self):
        for text in ("/weather Paris, Texas", "/weather paris, us", "/weather Paris, Texas, United States"):
            self.assertIn("Texas", self.say(text).text)
        self.assertTrue(self.say("/weather Paris, Japan").error)

    def test_saved_city_and_units(self):
        self.assertTrue(self.say("/weather").error)
        self.say("/settings city Paris, Texas")
        self.say("/settings units imperial")
        text = self.say("/weather").text
        self.assertIn("Texas", text)
        self.assertIn("°F", text)
        self.assertEqual(self.get.call_args.args[1]["wind_speed_unit"], "mph")
        self.assertTrue(self.say("/settings units kelvin").error)

    def test_repeated_place_name_is_shown_once(self):
        self.places = {"results": [{**PARIS, "admin1": "Paris"}]}
        self.assertTrue(self.say("/weather Paris").text.startswith("Paris, France:"))

    def test_bad_replies(self):
        self.places = {}
        self.assertIn("No such place", self.say("/weather Nowhere").text)
        for places, forecast in [({"results": [{}]}, FORECAST), ({"results": "x"}, FORECAST),
                                 ({"results": [PARIS]}, {}), ({"results": [PARIS]}, {"current": [], "daily": {}})]:
            with self.subTest(places=places, forecast=forecast):
                self.places, self.forecast = places, forecast
                self.assertTrue(self.say("/weather Paris").error)


class RecipeTests(Base):
    def setUp(self):
        super().setUp()
        patcher = patch("alfred.recipes.get_json", side_effect=lambda url, params: {
            "meals": self.replies.get(urlsplit(url).path.rsplit("/", 1)[1])
        })
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_single_match(self):
        self.replies = {"search.php": [SOUP]}
        self.assertEqual(
            self.say("/recipe leek").text,
            "Leek Soup (French, Starter)\n\nIngredients:\n- 2 Leek\n- Salt\n\n"
            "Method:\nChop.\nBoil.\n\nRecipe from TheMealDB.com",
        )

    def test_several_matches_then_exact_name(self):
        self.replies = {"search.php": [SOUP, {**SOUP, "strMeal": "Leek Soup Deluxe"}]}
        self.assertIn("- Leek Soup Deluxe", self.say("/recipe soup").text)
        self.assertIn("Ingredients:", self.say("/recipe leek soup").text)

    def test_ingredient_fallback_is_limited(self):
        self.replies = {"filter.php": [{"strMeal": f"Dish {n}"} for n in range(20)]}
        text = self.say("/recipe chicken").text
        self.assertIn("- Dish 14", text)
        self.assertNotIn("- Dish 15", text)
        self.assertIn("5 more", text)

    def test_random_and_failures(self):
        self.replies = {"random.php": [SOUP]}
        self.assertIn("Leek Soup", self.say("/recipe random").text)
        self.assertTrue(self.say("/recipe").error)
        for meals in (None, "no data", []):
            self.replies = {"search.php": meals, "filter.php": meals}
            self.assertIn("No recipe found", self.say("/recipe xyz").text)
        self.replies = {"search.php": [7]}
        self.assertTrue(self.say("/recipe xyz").error)


class WebTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("alfred.web.build_opener")
        self.open = patcher.start().return_value.open
        self.read = self.open.return_value.__enter__.return_value.read
        self.addCleanup(patcher.stop)

    def test_query_is_encoded(self):
        self.read.return_value = json.dumps({"ok": 1}).encode()
        self.assertEqual(get_json("https://example.com/x", {"q": "a&b=c é"}), {"ok": 1})
        url = urlsplit(self.open.call_args.args[0].full_url)
        self.assertEqual((url.netloc, url.path, parse_qs(url.query)), ("example.com", "/x", {"q": ["a&b=c é"]}))

    def test_failures(self):
        for raw in (b"[]", b"not json", b"\xff", b"x" * (MAX_BYTES + 1)):
            self.read.return_value = raw
            with self.subTest(raw=raw[:10]), self.assertRaises(LookupFailed):
                get_json("https://example.com/x", {})
        self.open.side_effect = URLError("private detail")
        with self.assertRaisesRegex(LookupFailed, "could not be reached"):
            get_json("https://example.com/x", {})


if __name__ == "__main__":
    unittest.main()
