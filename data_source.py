"""Data access layer for Phase 1 Recipe Discovery System (sample JSON data)."""

import json
import os
import random
from typing import Any, Dict, List, Optional


class DataSourceError(Exception):
    """Raised when sample data files cannot be loaded or parsed."""


class RecipeDataSource:
    """Loads recipe and reference data from sample JSON files."""

    def _init_(self, data_dir: str = "sample_data") -> None:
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
