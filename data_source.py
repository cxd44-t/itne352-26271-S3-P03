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
