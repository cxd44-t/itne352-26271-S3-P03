ITNE352 - Network Programming - Term Project (Semester 26271)
SAMPLE DATA FOR PHASES 1 AND 2
==============================================================================

READ THIS FILE FIRST. It explains what is in this folder and how to use it.


1. WHAT THIS FOLDER IS
----------------------
These files are a saved copy ("snapshot") of real data from TheMealDB
(https://www.themealdb.com), the web service your project will use in
Phase 3. Your server uses these files in Phases 1 and 2 instead of calling
the web service.

Why you get a copy instead of the live service:
  - You learn how to call a web service (HTTP, REST, JSON) in Chapter 9,
    which comes later. You do not need it to build a TCP client and server.
  - Everyone works with the same data, so results are comparable and fair.
  - Your project works without Internet, on any machine, in the VM, and in
    the lab. No service outage can block you.
  - The data is real. It has the awkward details you must handle: long
    recipes with line breaks, empty ingredient slots, and empty results.

In Phase 3 you replace the inside of your data functions with real calls to
TheMealDB. If you follow the rules in section 5, the rest of your code does
not change.


2. THE FILES
------------
Open each file in VS Code and LOOK at it before you write any code.

  categories.json
      The list of recipe categories. Used for menu option 2.1 (list all
      categories) and as the valid values for option 1.2.

  areas.json
      The list of areas (cuisines). Used for option 2.2 and for option 1.3.

  ingredients.json
      The list of ingredients. Used for option 2.3 and for option 1.4.

  meals.json
      Full details of many recipes. This is your recipe database in
      Phases 1 and 2. It looks like {"meals": [ {...}, {...}, ... ]}.
      Each recipe has an ID, a name, a category, an area, instructions,
      a thumbnail link, and ingredient and measure fields
      (strIngredient1 ... strIngredient20 and strMeasure1 ... strMeasure20).
      Empty ingredient and measure slots are common.

  no_results.json
      What the real service returns when a search finds nothing:
      {"meals": null}. Use it to test your "no results" error path.

  example_filter_category.json
      A REAL example of a LIST response (what filter by category returns).
      It has only three fields per recipe: ID, name, and thumbnail link.

  example_lookup.json
      A REAL example of a DETAILS response (what a lookup by ID returns).
      It has all the fields of one recipe.

  README.txt
      This file.

The two "example_" files show you the SHAPE of the two kinds of responses.
Look at them while you design your protocol in Phase 0: a list contains
little data, details contain a lot.


3. HOW TO READ THE FILES
------------------------
Use the standard library (you learned this in Chapter 3). Always open the
files as UTF-8, because some recipes contain non-English characters.

    import json
    from pathlib import Path

    DATA = Path(__file__).parent / "sample_data"

    with open(DATA / "meals.json", encoding="utf-8") as f:
        meals = json.load(f)["meals"]

Use a path built from __file__ (as above) so your program works no matter
which folder you start it from.


4. RULES
--------
  - Use these files only through your data module (data_source.py). Your
    server code must never open them directly.
  - Do NOT edit or reformat the files. If something looks strange, that is
    probably on purpose, and your program must cope with it.
  - Do NOT call the TheMealDB web service in Phases 1 and 2. That is Phase 3.
  - Keep the sample_data folder in your repository and in your Blackboard
    package. Do NOT commit files that your own program creates (for
    example reference_<group_ID>.json and the per-client JSON files): put
    them in .gitignore.
  - Do not share these files outside the course.


5. WHAT YOUR DATA FUNCTIONS MUST DO
-----------------------------------
All data access goes through functions in data_source.py. The names below
are the recommended ones. What matters is that each function returns the
SAME SHAPE as the real service returns in Phase 3.

  get_reference_lists()
      Returns the three reference lists (categories, areas, ingredients),
      read from categories.json, areas.json, and ingredients.json.

  search_by_name(text)
      Returns the recipes whose name contains the text. The search ignores
      upper and lower case. Returns the LIST SHAPE (see below).

  filter_by(kind, value)
      kind is category, area, or ingredient. Returns the recipes that match,
      in the LIST SHAPE. Category and area compare the recipe's category and
      area. An ingredient matches if it appears in ANY of the 20 ingredient
      slots of a recipe. Ignore upper and lower case. (The real service
      writes ingredients with underscores, for example chicken_breast; be
      ready for spaces and underscores.)

  get_details(meal_id)
      Returns the full recipe with that ID, or nothing if the ID does not
      exist.

  get_random()
      Returns the full details of one random recipe.

The LIST SHAPE: one entry per recipe with ONLY three fields, idMeal,
strMeal, and strMealThumb, exactly as in example_filter_category.json.
Do not put the full recipe in a list. The real service does not.

The DETAILS SHAPE: the full recipe with all its fields, exactly as in
example_lookup.json.

A search that finds nothing must give the same answer as the real service:
{"meals": null} in the file, which is None in Python after json.load.

Limiting a list to 15 items is a rule of your SERVER (see the project
description), not of the data functions.


6. THINGS THAT WILL TRIP YOU UP
-------------------------------
  - Instructions contain line breaks. A message that ends at the first
    line break will break. Read the Phase 0 guide again.
  - Many ingredient and measure slots are empty. Empty ones may be "" or
    null (None in Python), and measures may contain only spaces.
  - A category, area, or ingredient in the reference lists may have NO
    recipe in meals.json. Filtering by it must give a clean "no results"
    answer, not a crash.
  - Some values have extra spaces or different capitalization. Compare
    carefully.
  - The data is a snapshot. It will not change while you work, and it is
    not complete: the real service has more recipes.


7. WHEN YOU MOVE TO PHASE 3
---------------------------
You will keep the function names and the shapes, and replace what is inside
the functions with real web-service calls. Your server and client should not
need to change. If you had to change them, your data layer was not separate
enough: that is a sign to fix your design.


Questions: ask in class or in the help sessions, not by copying code from
other groups.
