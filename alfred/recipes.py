"""Recipes from TheMealDB, using its public test key."""

from .web import LookupFailed, get_json

BASE_URL = "https://www.themealdb.com/api/json/v1/1"
MAX_LISTED = 15


def _meals(endpoint: str, params: dict[str, str]) -> list[dict]:
    meals = get_json(f"{BASE_URL}/{endpoint}.php", params).get("meals")
    # No match is null, or for some requests a text message.
    return [meal for meal in meals if meal.get("strMeal")] if isinstance(meals, list) else []


def _render(meal: dict) -> str:
    about = ", ".join(meal[field] for field in ("strArea", "strCategory") if meal.get(field))
    lines = [meal["strMeal"] + (f" ({about})" if about else ""), "", "Ingredients:"]
    for number in range(1, 21):
        ingredient = (meal.get(f"strIngredient{number}") or "").strip()
        if ingredient:
            measure = (meal.get(f"strMeasure{number}") or "").strip()
            lines.append(f"- {measure} {ingredient}" if measure else f"- {ingredient}")
    steps = [line.strip() for line in (meal.get("strInstructions") or "").splitlines() if line.strip()]
    return "\n".join([*lines, "", "Method:", *steps, "", "Recipe from TheMealDB.com"])


def find(query: str) -> str:
    """Show one matching recipe, or list several. Searches dish names, then main ingredient."""
    try:
        if query.casefold() == "random":
            if meals := _meals("random", {}):
                return _render(meals[0])
            raise LookupFailed("No recipe found. Try again.")
        meals = _meals("search", {"s": query})
        for meal in meals:
            if len(meals) == 1 or meal["strMeal"].casefold() == query.casefold():
                return _render(meal)
        meals = meals or _meals("filter", {"i": query})
        if not meals:
            raise LookupFailed("No recipe found. Try a dish such as lasagne, or one main ingredient.")
        names = [f"- {meal['strMeal']}" for meal in meals[:MAX_LISTED]]
        if len(meals) > MAX_LISTED:
            names.append(f"...and {len(meals) - MAX_LISTED} more.")
        return "\n".join(["Recipes found. Type /recipe and a full name to see one:", *names])
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise LookupFailed("The recipe service sent an unexpected reply. Try again later.") from exc
