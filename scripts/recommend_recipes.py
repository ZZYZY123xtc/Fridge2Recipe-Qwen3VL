#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import ast
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


DEFAULT_PANTRY = {
    "salt", "kosher salt", "pepper", "black pepper", "white pepper",
    "water", "sugar", "oil", "olive oil", "vegetable oil",
    "soy sauce", "vinegar", "apple cider vinegar",
    "garlic", "ginger", "flour", "butter",
}

OPTIONAL_STAPLES = {
    "rice", "cooked rice", "bread", "noodles", "pasta",
}


def normalize(text: str) -> str:
    text = (text or "").strip().lower()
    text = text.replace("_", " ").replace("-", " ")
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    simple_map = {
        "tomatoes": "tomato",
        "potatoes": "potato",
        "eggs": "egg",
        "apples": "apple",
        "carrots": "carrot",
        "mushrooms": "mushroom",
        "onions": "onion",
        "peppers": "pepper",
        "strawberries": "strawberry",
        "bananas": "banana",
        "lemons": "lemon",
        "olives": "olive",
        "peas": "pea",
    }
    return simple_map.get(text, text)


def unique(items: Iterable[str]) -> list[str]:
    out = []
    seen = set()
    for item in items:
        item = normalize(item)
        if item and item not in seen:
            out.append(item)
            seen.add(item)
    return out


def parse_python_list(text: str) -> list[str]:
    try:
        value = ast.literal_eval(text)
        if isinstance(value, list):
            return [str(x) for x in value]
    except Exception:
        pass
    return []


@dataclass
class Recipe:
    recipe_id: int
    title: str
    raw_ingredients: list[str]
    instructions: str
    indexed_ingredients: list[str]


def nutrition_score(ingredients: list[str], instructions: str) -> float:
    joined = " ".join(ingredients).lower()
    instructions_l = instructions.lower()

    score = 0.5

    vegetables = {
        "broccoli", "cauliflower", "carrot", "spinach", "tomato",
        "pepper", "onion", "cabbage", "zucchini", "lettuce",
        "squash", "mushroom", "pea", "bean",
    }
    proteins = {
        "egg", "chicken", "fish", "salmon", "tuna", "tofu",
        "bean", "lentil", "beef", "pork",
    }

    veg_count = sum(1 for x in ingredients if x in vegetables)
    protein_count = sum(1 for x in ingredients if x in proteins)

    score += min(veg_count, 3) * 0.08
    score += min(protein_count, 2) * 0.07

    if any(x in instructions_l for x in ["steam", "boil", "bake", "roast"]):
        score += 0.08
    if any(x in joined for x in ["bacon", "sausage", "cream", "heavy cream"]):
        score -= 0.08
    if any(x in instructions_l for x in ["deep fry", "deep-fry"]):
        score -= 0.12

    return max(0.0, min(1.0, score))


def ease_score(raw_ingredients: list[str], instructions: str) -> float:
    ingredient_count = len(raw_ingredients)
    instruction_length = len(instructions.split())

    ingredient_part = max(0.0, 1.0 - max(0, ingredient_count - 5) / 20)
    instruction_part = max(0.0, 1.0 - max(0, instruction_length - 80) / 500)

    difficult_terms = [
        "marinate", "ferment", "proof", "debone",
        "deep-fry", "deep fry", "reduce until",
    ]
    penalty = 0.08 * sum(term in instructions.lower() for term in difficult_terms)

    score = 0.55 * ingredient_part + 0.45 * instruction_part - penalty
    return max(0.0, min(1.0, score))


def fetch_recipes(conn: sqlite3.Connection) -> list[Recipe]:
    rows = conn.execute(
        'SELECT id, Title, Ingredients, Instructions FROM recipes'
    ).fetchall()

    index_rows = conn.execute(
        """
        SELECT recipe_rowid, ingredient
        FROM recipe_ingredient_index
        ORDER BY recipe_rowid, ingredient
        """
    ).fetchall()

    by_recipe: dict[int, list[str]] = {}
    for recipe_id, ingredient in index_rows:
        by_recipe.setdefault(int(recipe_id), []).append(normalize(ingredient))

    recipes = []
    for recipe_id, title, ingredients_text, instructions in rows:
        recipes.append(
            Recipe(
                recipe_id=int(recipe_id),
                title=title or "",
                raw_ingredients=parse_python_list(ingredients_text or "[]"),
                instructions=instructions or "",
                indexed_ingredients=unique(by_recipe.get(int(recipe_id), [])),
            )
        )
    return recipes


def recommend(
    recipes: list[Recipe],
    user_ingredients: list[str],
    include_staples: bool,
    top_k: int,
) -> dict:
    owned = set(unique(user_ingredients))
    pantry = set(DEFAULT_PANTRY)

    if include_staples:
        pantry |= OPTIONAL_STAPLES

    ready = []
    one_missing = []

    for recipe in recipes:
        core = [
            x for x in recipe.indexed_ingredients
            if x not in pantry
        ]

        if not core:
            continue

        matched = sorted(set(core) & owned)
        missing = sorted(set(core) - owned)

        if len(missing) > 1:
            continue

        match_ratio = len(matched) / len(set(core))
        nutrition = nutrition_score(core, recipe.instructions)
        ease = ease_score(recipe.raw_ingredients, recipe.instructions)

        internal_score = (
            0.50 * match_ratio
            + 0.30 * nutrition
            + 0.20 * ease
            - 0.15 * len(missing)
        )

        item = {
            "recipe_id": recipe.recipe_id,
            "title": recipe.title,
            "matched_ingredients": matched,
            "missing_ingredients": missing,
            "status": "ready_now" if not missing else "buy_one",
            "reason": (
                "You already have the required core ingredients."
                if not missing
                else f"Only one additional core ingredient is needed: {missing[0]}."
            ),
            "ingredients": recipe.raw_ingredients,
            "instructions": recipe.instructions,
            "_internal_score": internal_score,
        }

        if not missing:
            ready.append(item)
        else:
            one_missing.append(item)

    ready.sort(
        key=lambda x: (
            -x["_internal_score"],
            x["title"].lower(),
        )
    )
    one_missing.sort(
        key=lambda x: (
            -x["_internal_score"],
            x["title"].lower(),
        )
    )

    ready = ready[:top_k]
    one_missing = one_missing[:top_k]

    for item in ready + one_missing:
        item.pop("_internal_score", None)

    return {
        "input_ingredients": sorted(owned),
        "ready_now": ready,
        "buy_one": one_missing,
    }


def write_text(result: dict, output_txt: Path) -> None:
    lines = []

    lines.append("READY TO MAKE NOW")
    lines.append("=" * 60)

    if not result["ready_now"]:
        lines.append("No suitable recipes found.")
    else:
        for idx, item in enumerate(result["ready_now"], start=1):
            lines.append(f"{idx}. {item['title']}")
            lines.append(
                "Matched ingredients: "
                + ", ".join(item["matched_ingredients"])
            )
            lines.append("Missing ingredients: none")
            lines.append(f"Why recommended: {item['reason']}")
            lines.append("")

    lines.append("")
    lines.append("BUY ONE MORE INGREDIENT")
    lines.append("=" * 60)

    if not result["buy_one"]:
        lines.append("No suitable recipes found.")
    else:
        for idx, item in enumerate(result["buy_one"], start=1):
            lines.append(f"{idx}. {item['title']}")
            lines.append(
                "Matched ingredients: "
                + ", ".join(item["matched_ingredients"])
            )
            lines.append(
                "Missing ingredient: "
                + ", ".join(item["missing_ingredients"])
            )
            lines.append(f"Why recommended: {item['reason']}")
            lines.append("")

    output_txt.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--ingredients", required=True)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--include-staples", action="store_true")
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-txt", required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    db = Path(args.db)
    output_json = Path(args.output_json)
    output_txt = Path(args.output_txt)

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_txt.parent.mkdir(parents=True, exist_ok=True)

    user_ingredients = unique(args.ingredients.split(","))

    conn = sqlite3.connect(db)
    try:
        recipes = fetch_recipes(conn)
    finally:
        conn.close()

    result = recommend(
        recipes=recipes,
        user_ingredients=user_ingredients,
        include_staples=args.include_staples,
        top_k=args.top_k,
    )

    output_json.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_text(result, output_txt)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("\nJSON:", output_json)
    print("TXT:", output_txt)


if __name__ == "__main__":
    main()
