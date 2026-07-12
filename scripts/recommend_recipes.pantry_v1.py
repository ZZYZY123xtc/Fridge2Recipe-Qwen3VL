#!/usr/bin/env python3
import argparse
import csv
import json
import re
import sqlite3
from pathlib import Path


PANTRY_STAPLES = {
    "salt", "pepper", "oil", "vinegar", "sugar", "water",
    "soy sauce", "sauce", "spice", "spices",
    "paprika", "oregano", "basil", "cumin", "cinnamon",
    "chili", "chili powder", "garlic powder", "onion powder",
    "baking powder", "baking soda"
}

NON_MEAL_TITLE_KEYWORDS = {
    "sauce", "dressing", "syrup", "cocktail", "drink", "beverage",
    "juice", "smoothie", "jam", "jelly", "pickle", "pickled",
    "marinade", "vinaigrette", "icing", "frosting", "glaze",
    "ices", "ice", "stock", "broth"
}

PROTEIN = {
    "chicken", "beef", "pork", "fish", "shrimp", "egg", "tofu",
    "sausage", "turkey", "lamb", "cheese", "milk"
}

VEGETABLE = {
    "tomato", "onion", "potato", "carrot", "mushroom", "cabbage",
    "lettuce", "spinach", "broccoli", "cucumber", "corn", "pepper",
    "eggplant", "zucchini", "pumpkin"
}

STAPLE = {
    "rice", "noodle", "noodles", "pasta", "bread", "flour",
    "potato", "corn"
}


def load_alias(alias_path):
    alias_to_canonical = {}
    canonical_set = set()

    with open(alias_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []

        for row in reader:
            canonical = (
                row.get("canonical")
                or row.get("canonical_name")
                or row.get("name")
                or row.get(fields[0])
            )
            if not canonical:
                continue

            canonical = canonical.strip().lower()
            canonical_set.add(canonical)
            alias_to_canonical[canonical] = canonical

            for key, value in row.items():
                if not value:
                    continue
                for part in re.split(r"[;|,/]", value):
                    part = part.strip().lower()
                    if part:
                        alias_to_canonical[part] = canonical

    return alias_to_canonical, canonical_set


def normalize_user_ingredients(raw, alias_to_canonical):
    items = []
    unknown = []

    for x in re.split(r"[,，;；\n]+", raw):
        x = x.strip().lower()
        if not x:
            continue

        canonical = alias_to_canonical.get(x, x)
        if canonical in PANTRY_STAPLES:
            continue

        items.append(canonical)

    items = sorted(set(items))
    return items, unknown


def split_steps(instructions):
    if not instructions:
        return []

    text = instructions.strip()

    # The source DB often stores Python-list-like strings.
    try:
        maybe = json.loads(text.replace("'", '"'))
        if isinstance(maybe, list):
            return [str(x).strip() for x in maybe if str(x).strip()]
    except Exception:
        pass

    parts = re.split(r"\n+|\.\s+(?=[A-Z0-9])", text)
    return [p.strip().rstrip(".") + "." for p in parts if p.strip()]


def title_is_non_meal(title):
    t = title.lower()
    return any(k in t for k in NON_MEAL_TITLE_KEYWORDS)


def infer_balance_score(matched):
    s = set(matched)
    has_protein = bool(s & PROTEIN)
    has_veg = bool(s & VEGETABLE)
    has_staple = bool(s & STAPLE)
    return round((has_protein + has_veg + has_staple) / 3, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--alias", required=True)
    ap.add_argument("--ingredients", required=True)
    ap.add_argument("--top-k", type=int, default=3)
    ap.add_argument("--output-json", default="output/recipe_results.json")
    ap.add_argument("--output-txt", default="output/recipe_results_en.txt")
    ap.add_argument("--translation-prompt", default=None)
    ap.add_argument("--translation-prompt-out", default=None)
    ap.add_argument("--min-core-matches", type=int, default=2)
    args = ap.parse_args()

    alias_to_canonical, _ = load_alias(args.alias)
    user_ingredients, unknown = normalize_user_ingredients(args.ingredients, alias_to_canonical)
    user_set = set(user_ingredients)

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    tables = {
        r["name"]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if "recipe_ingredient_index" not in tables:
        raise SystemExit("recipe_ingredient_index not found. Please run build_recipe_index.py first.")

    rows = conn.execute("""
        SELECT
            r.id AS recipe_id,
            r.Title AS title,
            r.Ingredients AS ingredients_text,
            r.Instructions AS instructions,
            GROUP_CONCAT(DISTINCT i.ingredient) AS indexed_ingredients
        FROM recipes r
        JOIN recipe_ingredient_index i ON r.id = i.recipe_rowid
        GROUP BY r.id, r.Title, r.Ingredients, r.Instructions
    """).fetchall()

    recommendations = []

    for row in rows:
        title = row["title"] or ""
        indexed = set((row["indexed_ingredients"] or "").split(","))
        indexed = {x.strip().lower() for x in indexed if x.strip()}

        recipe_core = sorted(indexed - PANTRY_STAPLES)
        recipe_core_set = set(recipe_core)

        matched = sorted(recipe_core_set & user_set)
        missing = sorted(recipe_core_set - user_set)

        # Rule 1: ignore non-meal formulas such as sauces, drinks, syrups.
        if title_is_non_meal(title):
            continue

        # Rule 2: avoid recipes that only use one visible ingredient.
        if len(matched) < args.min_core_matches:
            continue

        # Rule 3: avoid recipes whose indexed core is too tiny.
        if len(recipe_core_set) < 2:
            continue

        # Coverage: how many fridge ingredients are used.
        coverage_score = len(matched) / max(len(user_set), 1)

        # Specificity: among indexed core recipe ingredients, how many are already available.
        specificity_score = len(matched) / max(len(recipe_core_set), 1)

        # Missing penalty is softened because DB extraction is incomplete.
        missing_penalty = min(len(missing) * 0.05, 0.25)

        steps = split_steps(row["instructions"])
        step_count = len(steps)
        simple_score = 1.0 if step_count <= 5 else max(0.35, 1.0 - (step_count - 5) * 0.08)

        balance_score = infer_balance_score(matched)

        total_score = (
            0.45 * coverage_score
            + 0.30 * specificity_score
            + 0.15 * balance_score
            + 0.10 * simple_score
            - missing_penalty
        )

        recommendations.append({
            "recipe_id": row["recipe_id"],
            "title": title,
            "required_core_ingredients": recipe_core,
            "matched_ingredients": matched,
            "missing_core_ingredients": missing,
            "ignored_pantry_staples": sorted(indexed & PANTRY_STAPLES),
            "coverage_score": round(coverage_score, 4),
            "specificity_score": round(specificity_score, 4),
            "balance_score": round(balance_score, 4),
            "simple_score": round(simple_score, 4),
            "total_score": round(total_score, 4),
            "step_count": step_count,
            "ingredients_text": row["ingredients_text"],
            "steps": steps[:8],
        })

    recommendations.sort(
        key=lambda x: (
            x["total_score"],
            len(x["matched_ingredients"]),
            x["coverage_score"],
            x["balance_score"],
        ),
        reverse=True,
    )

    final = recommendations[:args.top_k]

    result = {
        "input_ingredients_raw": args.ingredients,
        "user_ingredients": user_ingredients,
        "unknown_ingredients": unknown,
        "mode": "pantry-aware",
        "pantry_staples_are_assumed_available": sorted(PANTRY_STAPLES),
        "top_k": args.top_k,
        "recommendations": final,
    }

    Path(args.output_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_txt).parent.mkdir(parents=True, exist_ok=True)

    Path(args.output_json).write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    lines = []
    lines.append("Detected core ingredients: " + ", ".join(user_ingredients))
    lines.append("Recommendation mode: pantry-aware")
    lines.append("Note: common pantry seasonings such as salt, oil, vinegar, sugar and pepper are assumed to be available.\n")

    for idx, rec in enumerate(final, 1):
        lines.append(f"Recommendation {idx}: {rec['title']}")
        lines.append(f"Score: {rec['total_score']}")
        lines.append("Matched core ingredients: " + ", ".join(rec["matched_ingredients"]))
        if rec["missing_core_ingredients"]:
            lines.append("Optional/missing core ingredients: " + ", ".join(rec["missing_core_ingredients"]))
        if rec["ignored_pantry_staples"]:
            lines.append("Ignored pantry staples: " + ", ".join(rec["ignored_pantry_staples"]))
        lines.append("Original ingredients text:")
        lines.append(str(rec["ingredients_text"]))
        lines.append("Steps:")
        for i, step in enumerate(rec["steps"], 1):
            lines.append(f"{i}. {step}")
        lines.append("")

    Path(args.output_txt).write_text("\n".join(lines), encoding="utf-8")

    if args.translation_prompt_out:
        prompt = ""
        if args.translation_prompt and Path(args.translation_prompt).exists():
            prompt = Path(args.translation_prompt).read_text(encoding="utf-8")
        prompt += "\n\nPlease translate and localize the following recipe recommendation result into natural Chinese:\n\n"
        prompt += "\n".join(lines)
        Path(args.translation_prompt_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.translation_prompt_out).write_text(prompt, encoding="utf-8")

    print("Detected core ingredients:", ", ".join(user_ingredients))
    print("Recommendation mode: pantry-aware")
    for i, rec in enumerate(final, 1):
        print(f"\nRecommendation {i}: {rec['title']}")
        print("Score:", rec["total_score"])
        print("Matched core ingredients:", ", ".join(rec["matched_ingredients"]))
        print("Ignored pantry staples:", ", ".join(rec["ignored_pantry_staples"]))
    print(f"\n[OK] JSON saved to: {Path(args.output_json).resolve()}")
    print(f"[OK] Text saved to: {Path(args.output_txt).resolve()}")
    if args.translation_prompt_out:
        print(f"[OK] Chinese translation prompt saved to: {Path(args.translation_prompt_out).resolve()}")


if __name__ == "__main__":
    main()
