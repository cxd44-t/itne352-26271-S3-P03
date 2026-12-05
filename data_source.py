"""Data access layer for Recipe Discovery System (thread-safe sample JSON data)."""

import json
import os
import random
import threading
from typing import Any, Dict, List, Optional


class DataSourceError(Exception):
    """Raised when sample data files cannot be loaded or parsed."""


class RecipeDataSource:
    """Thread-safe loader and query interface for sample recipe and reference data."""

    def __init__(self, data_dir: str = "sample_data") -> None:
        """Initialize the data source and load sample JSON files."""
        self.data_dir = data_dir
        self._lock = threading.Lock()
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
        with self._lock:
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
        with self._lock:
            matches = [
                self._to_summary(meal)
                for meal in self._meals
                if needle in str(meal.get("strMeal", "")).lower()
            ]
        return matches[:15]

    def _matches_filter(self, meal: Dict[str, Any], filter_type: str, target: str) -> bool:
        """Return True if a meal matches the given category, area, or ingredient."""
        if filter_type == "category":
            return str(meal.get("strCategory", "")).strip().lower() == target
        if filter_type == "area":
            return str(meal.get("strArea", "")).strip().lower() == target
        if filter_type == "ingredient":
            if str(meal.get("strIngredient1", "")).strip().lower() == target:
                return True
            for idx in range(2, 21):
                ing_val = str(meal.get(f"strIngredient{idx}", "")).strip().lower()
                if ing_val == target:
                    return True
        return False

    def filter_by(self, filter_type: str, value: str) -> List[Dict[str, str]]:
        """Filter recipes by category, area, or ingredient (max 15)."""
        target = value.strip().lower()
        if not target:
            return []

        results: List[Dict[str, str]] = []
        with self._lock:
            for meal in self._meals:
                if self._matches_filter(meal, filter_type, target):
                    results.append(self._to_summary(meal))
                if len(results) >= 15:
                    break
        return results

    def get_details(self, meal_id: str) -> Optional[Dict[str, Any]]:
        """Return full recipe details for a given meal ID, or None if not found."""
        clean_id = meal_id.strip()
        if not clean_id:
            return None
        with self._lock:
            for meal in self._meals:
                if str(meal.get("idMeal", "")).strip() == clean_id:
                    return self._format_details(meal)
        return None

    def get_random(self) -> Optional[Dict[str, Any]]:
        """Return full details for a random recipe, or None if no recipes exist."""
        with self._lock:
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
