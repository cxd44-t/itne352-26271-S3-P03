"""Data access layer for the Recipe Discovery System (TheMealDB API)."""

import json
import logging
import os
import threading
from typing import Any, Dict, List, Optional

import requests

BASE_URL = "https://www.themealdb.com/api/json/v1/1/"
REQUEST_TIMEOUT = 10
MAX_RESULTS = 15

FILTER_PARAMS = {"category": "c", "area": "a", "ingredient": "i"}
REFERENCE_LISTS = {
    "categories": ("c", "strCategory"),
    "areas": ("a", "strArea"),
    "ingredients": ("i", "strIngredient"),
}

logger = logging.getLogger("recipe_server.data_source")


class DataSourceError(Exception):
    """Base error for any problem in the data layer."""


class ApiError(DataSourceError):
    """Raised on API timeout, connection problem, or HTTP error."""


class NoResultsError(DataSourceError):
    """Raised when TheMealDB returns no meals (meals is null)."""


def _text(value: Any) -> str:
    """Return a stripped string, or an empty string for null values."""
    return value.strip() if isinstance(value, str) else ""


class RecipeDataSource:
    """Thread-safe interface to TheMealDB and the reference file."""

    def __init__(self, group_id: str = "03", data_dir: str = ".") -> None:
        """Fetch the reference lists once and save them to a file."""
        self.reference_file = os.path.join(
            data_dir, f"reference_{group_id}.json"
        )
        self._lock = threading.Lock()
        self._load_reference_lists()

    @staticmethod
    def _call_api(endpoint: str, params: Dict[str, str]) -> Any:
        """Send one GET request to TheMealDB and return the parsed JSON."""
        logger.info("API call: %s %s", endpoint, params)
        try:
            response = requests.get(
                BASE_URL + endpoint, params=params, timeout=REQUEST_TIMEOUT
            )
            response.raise_for_status()
            return response.json()
        except requests.Timeout as exc:
            raise ApiError("TheMealDB request timed out") from exc
        except requests.HTTPError as exc:
            raise ApiError(f"TheMealDB HTTP error: {exc}") from exc
        except requests.ConnectionError as exc:
            raise ApiError("Cannot connect to TheMealDB") from exc
        except ValueError as exc:
            raise ApiError("TheMealDB returned invalid JSON") from exc

    def _get_meals(
        self, endpoint: str, params: Dict[str, str]
    ) -> List[Dict[str, Any]]:
        """Call the API and return the meals list, or raise NoResultsError."""
        data = self._call_api(endpoint, params)
        meals = data.get("meals") if isinstance(data, dict) else None
        if not isinstance(meals, list) or not meals:
            raise NoResultsError("No results found")
        return meals

    def _load_reference_lists(self) -> None:
        """Fetch categories, areas and ingredients once; save to the file."""
        reference: Dict[str, List[str]] = {}
        for key, (param, field) in REFERENCE_LISTS.items():
            meals = self._get_meals("list.php", {param: "list"})
            reference[key] = [
                _text(item.get(field)) for item in meals
                if _text(item.get(field))
            ]
        try:
            with self._lock:
                with open(self.reference_file, "w", encoding="utf-8") as fh:
                    json.dump(reference, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise DataSourceError(
                f"Cannot write {self.reference_file}: {exc}"
            ) from exc
        logger.info(
            "Reference lists fetched once from API and saved to %s",
            self.reference_file,
        )

    def get_reference_lists(self) -> Dict[str, List[str]]:
        """Return the reference lists from the file (no API call)."""
        try:
            with self._lock:
                with open(self.reference_file, "r", encoding="utf-8") as fh:
                    reference = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise DataSourceError(
                f"Cannot read {self.reference_file}: {exc}"
            ) from exc
        logger.info(
            "Reference lists served from %s (no API call)",
            self.reference_file,
        )
        return reference

    @staticmethod
    def _to_summary(meal: Dict[str, Any]) -> Dict[str, str]:
        """Convert a meal record to a summary (ID, name, thumbnail)."""
        return {
            "id": _text(meal.get("idMeal")),
            "name": _text(meal.get("strMeal")),
            "thumbnail": _text(meal.get("strMealThumb")),
        }

    def search_by_name(self, query: str) -> List[Dict[str, str]]:
        """Search recipes by name through the API (max 15 results)."""
        meals = self._get_meals("search.php", {"s": query.strip()})
        return [self._to_summary(meal) for meal in meals[:MAX_RESULTS]]

    def filter_by(self, filter_type: str, value: str) -> List[Dict[str, str]]:
        """Filter recipes by category, area or ingredient (max 15)."""
        param = FILTER_PARAMS.get(filter_type)
        if param is None:
            raise ValueError(f"Unknown filter type '{filter_type}'")
        meals = self._get_meals("filter.php", {param: value.strip()})
        return [self._to_summary(meal) for meal in meals[:MAX_RESULTS]]

    def get_details(self, meal_id: str) -> Optional[Dict[str, Any]]:
        """Return full details for a meal ID, or None if it does not exist."""
        try:
            meals = self._get_meals("lookup.php", {"i": meal_id.strip()})
        except NoResultsError:
            return None
        return self._format_details(meals[0])

    def get_random(self) -> Dict[str, Any]:
        """Return full details for one random recipe (one step)."""
        meals = self._get_meals("random.php", {})
        return self._format_details(meals[0])

    @staticmethod
    def _format_details(meal: Dict[str, Any]) -> Dict[str, Any]:
        """Build recipe details with non-empty ingredient/measure pairs."""
        ingredients: List[Dict[str, str]] = []
        for idx in range(1, 21):
            ingredient = _text(meal.get(f"strIngredient{idx}"))
            measure = _text(meal.get(f"strMeasure{idx}"))
            if ingredient:
                ingredients.append(
                    {"ingredient": ingredient, "measure": measure}
                )
        return {
            "id": _text(meal.get("idMeal")),
            "name": _text(meal.get("strMeal")),
            "category": _text(meal.get("strCategory")),
            "area": _text(meal.get("strArea")),
            "instructions": _text(meal.get("strInstructions")),
            "thumbnail": _text(meal.get("strMealThumb")),
            "ingredients": ingredients,
        }
