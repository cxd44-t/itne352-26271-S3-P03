"""Data access layer for Phase 1 Recipe Discovery System (sample JSON data)."""

import json
import os
import random
from typing import Any, Dict, List, Optional


class DataSourceError(Exception):
    """Raised when sample data files cannot be loaded or parsed."""


class RecipeDataSource:
    """Loads recipe and reference data from sample JSON files."""

    def __init__(self, data_dir: str = "sample_data") -> None:
        """Initialize the data source with a directory of sample JSON files."""
        self.data_dir = data_dir
        self._meals: List[Dict[str, Any]] = []
        self._categories: List[str] = []
        self._areas: List[str] = []
        self._ingredients: List[str] = []
        self._load_samples()

    def _load_json_file(self, filename: str) -> Any:
        """Read and parse a JSON file from the configured data directory."""
        filepath = os.path.join(self.data_dir, filename)
        if not os.path.exists(filepath):
            raise DataSourceError(f"Sample file not found: {filepath}")
        try:
            with open(filepath, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise DataSourceError(f"Failed to read JSON file {filepath}: {exc}") from exc

    def _load_samples(self) -> None:
        """Load meals and reference lists from sample JSON files."""
        meals_data = self._load_json_file("meals.json")
        if isinstance(meals_data, dict) and isinstance(meals_data.get("meals"), list):
            self._meals = meals_data["meals"]
        elif isinstance(meals_data, list):
            self._meals = meals_data
        else:
            raise DataSourceError("Invalid structure in meals.json")

        ref_data = self._load_json_file("reference.json")
        if not isinstance(ref_data, dict):
            raise DataSourceError("Invalid structure in reference.json")

        self._categories = [
            str(item.get("strCategory", item)) if isinstance(item, dict) else str(item)
            for item in ref_data.get("categories", [])
        ]
        self._areas = [
            str(item.get("strArea", item)) if isinstance(item, dict) else str(item)
            for item in ref_data.get("areas", [])
        ]
        self._ingredients = [
            str(item.get("strIngredient", item)) if isinstance(item, dict) else str(item)
            for item in ref_data.get("ingredients", [])
        ]

    @staticmethod
    def _to_summary(meal: Dict[str, Any]) -> Dict[str, str]:
        """Convert a full meal record to a summary dict (ID, name, thumbnail)."""
        return {
            "id": str(meal.get("idMeal", "")),
            "name": str(meal.get("strMeal", "")),
            "thumbnail": str(meal.get("strMealThumb", "")),
        }

    def get_reference_lists(self) -> Dict[str, List[str]]:
        """Return reference lists for categories, areas, and ingredients."""
        return {
            "categories": list(self._categories),
            "areas": list(self._areas),
            "ingredients": list(self._ingredients),
        }

    def search_by_name(self, query: str) -> List[Dict[str, str]]:
        """Search recipes by case-insensitive substring match on meal name (max 15)."""
        needle = query.strip().lower()
        if not needle:
            return []
        matches = [
            self._to_summary(meal)
            for meal in self._meals
            if needle in str(meal.get("strMeal", "")).lower()
        ]
        return matches[:15]

    def filter_by(self, filter_type: str, value: str) -> List[Dict[str, str]]:
        """Filter recipes by category, area, or main ingredient (max 15)."""
        target = value.strip().lower()
        if not target:
            return []

        results: List[Dict[str, str]] = []
        for meal in self._meals:
            matched = False
            if filter_type == "category":
                matched = str(meal.get("strCategory", "")).strip().lower() == target
            elif filter_type == "area":
                matched = str(meal.get("strArea", "")).strip().lower() == target
            elif filter_type == "ingredient":
                main_ing = str(meal.get("strIngredient1", "")).strip().lower()
                if main_ing == target:
                    matched = True
                else:
                    for idx in range(1, 21):
                        ing_val = str(meal.get(f"strIngredient{idx}", "")).strip().lower()
                        if ing_val == target:
                            matched = True
                            break
            if matched:
                results.append(self._to_summary(meal))
            if len(results) >= 15:
                break
        return results

    def get_details(self, meal_id: str) -> Optional[Dict[str, Any]]:
        """Return full recipe details for a given meal ID, or None if not found."""
        clean_id = meal_id.strip()
        for meal in self._meals:
            if str(meal.get("idMeal", "")).strip() == clean_id:
                return self._format_details(meal)
        return None

    def get_random(self) -> Optional[Dict[str, Any]]:
        """Return full details for a random recipe, or None if no recipes exist."""
        if not self._meals:
            return None
        chosen = random.choice(self._meals)
        return self._format_details(chosen)

    @staticmethod
    def _format_details(meal: Dict[str, Any]) -> Dict[str, Any]:
        """Extract clean recipe fields including non-empty ingredient/measure pairs."""
        ingredients: List[Dict[str, str]] = []
        for idx in range(1, 21):
            raw_ing = meal.get(f"strIngredient{idx}")
            raw_msr = meal.get(f"strMeasure{idx}")
            ing = raw_ing.strip() if isinstance(raw_ing, str) else ""
            msr = raw_msr.strip() if isinstance(raw_msr, str) else ""
            if ing:
                ingredients.append({"ingredient": ing, "measure": msr})

        return {
            "id": str(meal.get("idMeal", "")),
            "name": str(meal.get("strMeal", "")),
            "category": str(meal.get("strCategory", "")),
            "area": str(meal.get("strArea", "")),
            "instructions": str(meal.get("strInstructions", "")),
            "thumbnail": str(meal.get("strMealThumb", "")),
            "ingredients": ingredients,
        }
