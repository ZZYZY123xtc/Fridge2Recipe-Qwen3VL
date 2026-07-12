#!/usr/bin/env python3
import argparse
import csv
import json
import re
import sqlite3
from pathlib import Path


SEASONING_STAPLES = {
    "salt", "pepper", "oil", "vinegar", "sugar", "water",
    "soy sauce", "sesame oil", "sauce", "spice", "spices",
    "paprika", "oregano", "basil", "cumin", "cinnamon",
    "chili", "chili powder", "garlic powder", "onion powder",
    "baking powder", "baking soda"
}

ROOM_TEMP_STAPLES = {
    "rice", "noodle", "noodles", "pasta", "spaghetti", "macaroni",
    "flour", "bread", "oats", "oatmeal", "cereal", "starch",
    "cornmeal", "breadcrumbs", "lentil", "lentils",
    "chickpea", "chickpeas"
}

AROMATIC_STAPLES = {
    "garlic", "ginger"
}

ALWAYS_AVAILABLE = SEASONING_STAPLES | AROMATIC_STAPLES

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

STAPLE = ROOM_TEMP_STAPLES | {"potato", "corn", "sweet potato"}


def load_alias(alias_path):
    alias_to_canonical = {}

    with open(alias_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []

        for row in reader:
            canonical = (
                row.get("canonical")
                or row.get("canonical_name")
                or row.get("name")
                or row.get("en_name")
                or row.get(fields[0])
            )
            if not canonical:
                continue

            canonical = canonical.strip().lower()
            alias_to_canonical[canonical] = canonical

            for _, value in row.items():
                if not value:
                    continue
                for part in re.split(r"[;|,/]", str(value)):
                    part = part.strip().lower()
                    if part:
                        alias_to_canonical[part] = canonical

    return alias_to_canonical


def normalize_user_ingredients(raw, alias_to_canonical):
    items = []
    for x in re.split(r"[,，;；\n]+", raw):
        x = x.strip().lower()
        if not x:
            continue
        canonical = alias_to_canonical.get(x, x)
        if canonical in SEASONING_STAPLES or canonical in AROMATIC_STAPLES:
            continue
        items.append(canonical)
    return sorted(set(items))


def split_steps(instructions):
    if not instructions:
        return []

    text = instructions.strip()

    # Source DB often stores Python-list-like strings.
    try:
        maybe = json.loads(text.replace("'", '"'))
        if isinstance(maybe, list):
            return [str(x).strip() for x in maybe if str(x).strip()]
    except Exception:
        pass

    parts = re.split(r"\n+|\.\s+(?=[A-Z0-9])", text)
    return [p.strip().rstrip(".") + "." for p in parts if p.strip()]


def title_is_non_meal(title):
    t = (title or "").lower()
    return any(k in t for k in NON_MEAL_TITLE_KEYWORDS)


def has_real_rice_usage(text):
    """
    Avoid false positive:
    rice vinegar / rice wine vinegar should not count as rice.
    """
    t = (text or "").lower()

    # Remove common non-rice phrases first.
    cleaned = re.sub(r"\brice\s+wine\s+vinegar\b", "", t)
    cleaned = re.sub(r"\brice\s+vinegar\b", "", cleaned)

    return re.search(r"\brice\b", cleaned) is not None


def fix_false_positive_ingredients(indexed, ingredients_text):
    indexed = set(indexed)

    if "rice" in indexed and not has_real_rice_usage(ingredients_text):
        indexed.remove("rice")

    return indexed


def infer_balance_score(matched, assumed_room_temp):
    s = set(matched) | set(assumed_room_temp)
    has_protein = bool(s & PROTEIN)
    has_veg = bool(s & VEGETABLE)
    has_staple = bool(s & STAPLE)
    return round((has_protein + has_veg + has_staple) / 3, 4)


def score_recipe(user_set, recipe_ingredients, matched, missing, assumed_room_temp, steps):
    coverage_score = len(matched) / max(len(user_set), 1)
    specificity_score = len(matched) / max(len(recipe_ingredients), 1)

    step_count = len(steps)
    simple_score = 1.0 if step_count <= 5 else max(0.35, 1.0 - (step_count - 5) * 0.08)

    balance_score = infer_balance_score(matched, assumed_room_temp)

    missing_penalty = min(len(missing) * 0.08, 0.35)
    pantry_bonus = min(len(assumed_room_temp) * 0.03, 0.09)

    total_score = (
        0.42 * coverage_score
        + 0.28 * specificity_score
        + 0.18 * balance_score
        + 0.12 * simple_score
        + pantry_bonus
        - missing_penalty
    )

    return {
        "coverage_score": round(coverage_score, 4),
        "specificity_score": round(specificity_score, 4),
        "balance_score": round(balance_score, 4),
        "simple_score": round(simple_score, 4),
        "total_score": round(total_score, 4),
        "step_count": step_count,
    }


def make_record(row, recipe_ingredients, matched, missing, ignored, assumed_room_temp, user_set):
    steps = split_steps(row["instructions"])
    scores = score_recipe(user_set, recipe_ingredients, matched, missing, assumed_room_temp, steps)

    return {
        "recipe_id": row["recipe_id"],
        "title": row["title"],
        "required_recipe_ingredients": sorted(recipe_ingredients),
        "matched_photo_ingredients": sorted(matched),
        "missing_non_pantry_ingredients": sorted(missing),
        "assumed_room_temperature_staples": sorted(assumed_room_temp),
        "ignored_seasoning_or_aromatics": sorted(ignored),
        **scores,
        "ingredients_text": row["ingredients_text"],
        "steps": steps[:8],
    }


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

    alias_to_canonical = load_alias(args.alias)
    user_ingredients = normalize_user_ingredients(args.ingredients, alias_to_canonical)
    user_set = set(user_ingredients)

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    tables = {
        r["name"]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if "recipe_ingredient_index" not in tables:
        raise SystemExit("recipe_ingredient_index not found. Please run build_recipe_index.py first.")

    index_cols = [r["name"] for r in conn.execute("PRAGMA table_info(recipe_ingredient_index)")]
    if "recipe_rowid" in index_cols:
        recipe_key_col = "recipe_rowid"
    elif "recipe_id" in index_cols:
        recipe_key_col = "recipe_id"
    elif "id" in index_cols:
        recipe_key_col = "id"
    else:
        raise SystemExit(f"Cannot find recipe id column. Columns are: {index_cols}")

    rows = conn.execute(f"""
        SELECT
            r.id AS recipe_id,
            r.Title AS title,
            r.Ingredients AS ingredients_text,
            r.Instructions AS instructions,
            GROUP_CONCAT(DISTINCT i.ingredient) AS indexed_ingredients
        FROM recipes r
        JOIN recipe_ingredient_index i ON r.id = i.{recipe_key_col}
        GROUP BY r.id, r.Title, r.Ingredients, r.Instructions
    """).fetchall()

    strict_candidates = []
    pantry_candidates = []

    for row in rows:
        title = row["title"] or ""
        if title_is_non_meal(title):
            continue

        indexed = set((row["indexed_ingredients"] or "").split(","))
        indexed = {x.strip().lower() for x in indexed if x.strip()}
        indexed = fix_false_positive_ingredients(indexed, row["ingredients_text"])

        ignored = indexed & ALWAYS_AVAILABLE

        # Ingredients after removing seasonings/aromatics.
        recipe_without_seasoning = indexed - ALWAYS_AVAILABLE

        # Strict mode: room-temp staples are NOT assumed.
        strict_required = recipe_without_seasoning
        strict_matched = strict_required & user_set
        strict_missing = strict_required - user_set

        # Pantry mode: room-temp staples ARE assumed available.
        pantry_required = recipe_without_seasoning - ROOM_TEMP_STAPLES
        pantry_matched = pantry_required & user_set
        pantry_missing = pantry_required - user_set
        assumed_room_temp = (recipe_without_seasoning & ROOM_TEMP_STAPLES) - user_set

        if len(recipe_without_seasoning) < 2:
            continue

        if len(strict_matched) >= args.min_core_matches and not strict_missing:
            strict_candidates.append(
                make_record(
                    row=row,
                    recipe_ingredients=strict_required,
                    matched=strict_matched,
                    missing=strict_missing,
                    ignored=ignored,
                    assumed_room_temp=set(),
                    user_set=user_set,
                )
            )

        if len(pantry_matched) >= args.min_core_matches and not pantry_missing:
            pantry_candidates.append(
                make_record(
                    row=row,
                    recipe_ingredients=recipe_without_seasoning,
                    matched=pantry_matched,
                    missing=pantry_missing,
                    ignored=ignored,
                    assumed_room_temp=assumed_room_temp,
                    user_set=user_set,
                )
            )

    def sort_key(x):
        return (
            x["total_score"],
            len(x["matched_photo_ingredients"]),
            x["coverage_score"],
            x["balance_score"],
        )

    strict_candidates.sort(key=sort_key, reverse=True)
    pantry_candidates.sort(key=sort_key, reverse=True)

    strict_top = strict_candidates[:args.top_k]

    strict_ids = {x["recipe_id"] for x in strict_top}
    pantry_top = [x for x in pantry_candidates if x["recipe_id"] not in strict_ids][:args.top_k]

    result = {
        "input_ingredients_raw": args.ingredients,
        "detected_photo_ingredients": user_ingredients,
        "mode": "dual-output: strict-best + pantry-recommended",
        "seasonings_and_aromatics_assumed_available": sorted(ALWAYS_AVAILABLE),
        "room_temperature_staples_assumed_available_in_recommended_mode": sorted(ROOM_TEMP_STAPLES),
        "top_k": args.top_k,
        "strict_best_matches": strict_top,
        "recommended_with_room_temperature_pantry": pantry_top,
    }

    Path(args.output_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_txt).parent.mkdir(parents=True, exist_ok=True)

    Path(args.output_json).write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    lines = []
    lines.append("Detected photo ingredients: " + ", ".join(user_ingredients))
    lines.append("Mode: dual-output")
    lines.append("Section A: Strict best matches use only detected photo ingredients plus common seasonings/aromatics.")
    lines.append("Section B: Recommended matches may additionally assume room-temperature staples such as rice, noodles, pasta, flour and bread.\n")

    def add_section(title, recs):
        lines.append("=" * 80)
        lines.append(title)
        lines.append("=" * 80)
        if not recs:
            lines.append("No candidates found.\n")
            return
        for idx, rec in enumerate(recs, 1):
            lines.append(f"Recommendation {idx}: {rec['title']}")
            lines.append(f"Score: {rec['total_score']}")
            lines.append("Matched photo ingredients: " + ", ".join(rec["matched_photo_ingredients"]))
            if rec["assumed_room_temperature_staples"]:
                lines.append("Assumed room-temperature staples: " + ", ".join(rec["assumed_room_temperature_staples"]))
            if rec["ignored_seasoning_or_aromatics"]:
                lines.append("Ignored seasonings/aromatics: " + ", ".join(rec["ignored_seasoning_or_aromatics"]))
            if rec["missing_non_pantry_ingredients"]:
                lines.append("Missing non-pantry ingredients: " + ", ".join(rec["missing_non_pantry_ingredients"]))
            lines.append("Original ingredients text:")
            lines.append(str(rec["ingredients_text"]))
            lines.append("Steps:")
            for i, step in enumerate(rec["steps"], 1):
                lines.append(f"{i}. {step}")
            lines.append("")

    add_section("A. Strict Best Matches", strict_top)
    add_section("B. Recommended Matches With Room-Temperature Pantry Staples", pantry_top)

    Path(args.output_txt).write_text("\n".join(lines), encoding="utf-8")

    if args.translation_prompt_out:
        prompt = ""
        if args.translation_prompt and Path(args.translation_prompt).exists():
            prompt = Path(args.translation_prompt).read_text(encoding="utf-8")
        prompt += "\n\n请将下面的英文菜谱推荐结果翻译并本地化成自然中文。需要保留两类输出：A类是最匹配菜谱，B类是推荐匹配菜谱。解释清楚B类默认用户家中有米饭、面条、面粉等常温储备食材。\n\n"
        prompt += "\n".join(lines)
        Path(args.translation_prompt_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.translation_prompt_out).write_text(prompt, encoding="utf-8")

    print("Detected photo ingredients:", ", ".join(user_ingredients))
    print("Mode: dual-output")
    print("\nA. Strict Best Matches")
    for i, rec in enumerate(strict_top, 1):
        print(f"{i}. {rec['title']} | score={rec['total_score']} | matched={', '.join(rec['matched_photo_ingredients'])}")

    print("\nB. Recommended Matches With Room-Temperature Pantry Staples")
    for i, rec in enumerate(pantry_top, 1):
        assumed = ", ".join(rec["assumed_room_temperature_staples"]) or "-"
        print(f"{i}. {rec['title']} | score={rec['total_score']} | matched={', '.join(rec['matched_photo_ingredients'])} | assumed={assumed}")

    print(f"\n[OK] JSON saved to: {Path(args.output_json).resolve()}")
    print(f"[OK] Text saved to: {Path(args.output_txt).resolve()}")
    if args.translation_prompt_out:
        print(f"[OK] Chinese translation prompt saved to: {Path(args.translation_prompt_out).resolve()}")


if __name__ == "__main__":
    main()
