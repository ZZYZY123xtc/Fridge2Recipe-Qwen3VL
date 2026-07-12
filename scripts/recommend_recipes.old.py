#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Recommend recipes from recipe-dataset SQLite DB using canonical English ingredients.

Plan B for Fridge2Recipe:
- Internal retrieval and scoring are English and deterministic.
- Final Chinese presentation can be produced by an LLM using translate_recipe_prompt.txt.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

PROTEIN = {"chicken", "beef", "pork", "fish", "salmon", "shrimp", "egg", "tofu", "milk", "cheese", "yogurt"}
VEGETABLE = {"tomato", "onion", "garlic", "ginger", "carrot", "cucumber", "broccoli", "cabbage", "lettuce", "spinach", "mushroom", "pepper"}
STAPLE = {"rice", "bread", "noodle", "pasta", "corn", "sweet potato", "potato", "flour"}


def normalize_text(text: str) -> str:
    text = (text or "").strip().lower()
    text = text.replace("_", " ").replace("-", " ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def load_alias_map(alias_csv: Path) -> Dict[str, str]:
    """Map aliases and canonical names to canonical names."""
    if not alias_csv.exists():
        raise FileNotFoundError(f"Alias CSV not found: {alias_csv}")

    alias_to_canonical: Dict[str, str] = {}
    with alias_csv.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"canonical_name", "en_aliases", "category"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Alias CSV missing columns: {sorted(missing)}")
        for row in reader:
            canonical = normalize_text(row.get("canonical_name", ""))
            if not canonical:
                continue
            aliases = [canonical]
            aliases.extend((row.get("en_aliases") or "").split(";"))
            for alias in aliases:
                alias_norm = normalize_text(alias)
                if alias_norm:
                    alias_to_canonical[alias_norm] = canonical
    return alias_to_canonical


def parse_user_ingredients(ingredients_text: str, alias_map: Dict[str, str]) -> Tuple[Set[str], List[str]]:
    """
    Convert comma-separated user ingredients to canonical English ingredients.
    Unknown ingredients are kept as normalized strings and returned separately.
    """
    parts = re.split(r"[,，;；\n]+", ingredients_text or "")
    canonical_set: Set[str] = set()
    unknown: List[str] = []

    for part in parts:
        item = normalize_text(part)
        if not item:
            continue
        canonical = alias_map.get(item)
        if canonical:
            canonical_set.add(canonical)
        else:
            canonical_set.add(item)
            unknown.append(item)
    return canonical_set, unknown


def get_columns(conn: sqlite3.Connection, table: str) -> List[str]:
    cur = conn.execute(f'PRAGMA table_info("{table}")')
    return [r[1] for r in cur.fetchall()]


def pick_column(columns: Sequence[str], candidates: Sequence[str]) -> Optional[str]:
    lower_to_original = {c.lower(): c for c in columns}
    for cand in candidates:
        if cand.lower() in lower_to_original:
            return lower_to_original[cand.lower()]
    return None


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    cur = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cur.fetchone() is not None


def split_steps(instructions: str) -> List[str]:
    text = (instructions or "").strip()
    if not text:
        return []

    # Remove some list-like wrappers found in scraped recipe datasets.
    text = text.replace("\\n", "\n")
    text = re.sub(r"^[\[\(\{]+|[\]\)\}]+$", "", text.strip())

    # Prefer newline-based steps if available.
    lines = [re.sub(r"^\s*\d+[\.)]\s*", "", x).strip(" -•\t\r\n'") for x in text.splitlines()]
    lines = [x for x in lines if len(x) > 2]
    if len(lines) >= 2:
        return lines

    # Otherwise split by sentence boundaries.
    pieces = re.split(r"(?<=[.!?])\s+", text)
    pieces = [x.strip(" -•\t\r\n'") for x in pieces if len(x.strip()) > 2]
    return pieces[:20]


def simple_score(step_count: int) -> float:
    if step_count <= 0:
        return 0.5
    if step_count <= 4:
        return 1.0
    if step_count <= 7:
        return 0.8
    if step_count <= 10:
        return 0.6
    return 0.4


def health_score(required: Set[str]) -> float:
    has_protein = bool(required & PROTEIN)
    has_veg = bool(required & VEGETABLE)
    has_staple = bool(required & STAPLE)

    score = 0.25
    if has_protein:
        score += 0.30
    if has_veg:
        score += 0.30
    if has_staple:
        score += 0.15
    return min(score, 1.0)


def balance_score(required: Set[str]) -> float:
    groups = 0
    groups += 1 if required & PROTEIN else 0
    groups += 1 if required & VEGETABLE else 0
    groups += 1 if required & STAPLE else 0
    return min(groups / 3.0, 1.0)


def load_recipe_index(conn: sqlite3.Connection, index_table: str) -> Tuple[Dict[int, Set[str]], Dict[int, Dict[str, str]]]:
    if not table_exists(conn, index_table):
        raise ValueError(
            f"Index table '{index_table}' does not exist. Run build_recipe_index.py before recommendation."
        )
    recipe_to_ingredients: Dict[int, Set[str]] = defaultdict(set)
    ingredient_meta: Dict[int, Dict[str, str]] = defaultdict(dict)
    cur = conn.execute(f'SELECT recipe_rowid, ingredient, category FROM "{index_table}"')
    for recipe_rowid, ingredient, category in cur:
        recipe_to_ingredients[int(recipe_rowid)].add(str(ingredient))
        ingredient_meta[int(recipe_rowid)][str(ingredient)] = str(category)
    return recipe_to_ingredients, ingredient_meta


def fetch_recipes(conn: sqlite3.Connection, table: str, recipe_rowids: Iterable[int]) -> Dict[int, Dict[str, str]]:
    columns = get_columns(conn, table)
    title_col = pick_column(columns, ["Title", "title", "name"])
    ingredients_col = pick_column(columns, ["Ingredients", "ingredients", "ingredient"])
    instructions_col = pick_column(columns, ["Instructions", "instructions", "directions", "steps"])
    if not title_col or not ingredients_col or not instructions_col:
        raise ValueError(f"Missing required columns in table {table}. Columns: {columns}")

    ids = list(recipe_rowids)
    if not ids:
        return {}
    placeholders = ",".join(["?"] * len(ids))
    sql = f'SELECT rowid, "{title_col}", "{ingredients_col}", "{instructions_col}" FROM "{table}" WHERE rowid IN ({placeholders})'
    cur = conn.execute(sql, ids)
    out: Dict[int, Dict[str, str]] = {}
    for rowid, title, ingredients, instructions in cur:
        out[int(rowid)] = {
            "title": str(title or ""),
            "ingredients_text": str(ingredients or ""),
            "instructions": str(instructions or ""),
        }
    return out


def find_recipe_table(conn: sqlite3.Connection, preferred: str) -> str:
    if table_exists(conn, preferred):
        return preferred
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [r[0] for r in cur.fetchall()]
    for table in tables:
        cols = get_columns(conn, table)
        if pick_column(cols, ["Title", "title", "name"]) and pick_column(cols, ["Ingredients", "ingredients"]) and pick_column(cols, ["Instructions", "instructions", "directions", "steps"]):
            print(f"[WARN] Table '{preferred}' not found. Auto-selected '{table}'.")
            return table
    raise ValueError(f"No recipe table found. Available tables: {tables}")


def recommend(
    db_path: Path,
    alias_csv: Path,
    ingredients_text: str,
    top_k: int = 3,
    recipe_table: str = "recipes",
    index_table: str = "recipe_ingredient_index",
    mode: str = "auto",
) -> Dict[str, object]:
    alias_map = load_alias_map(alias_csv)
    user_ingredients, unknown = parse_user_ingredients(ingredients_text, alias_map)

    conn = sqlite3.connect(str(db_path))
    try:
        recipe_table = find_recipe_table(conn, recipe_table)
        recipe_to_required, ingredient_meta = load_recipe_index(conn, index_table)
        recipe_infos = fetch_recipes(conn, recipe_table, recipe_to_required.keys())

        scored = []
        strict_candidates = []
        flexible_candidates = []

        for recipe_rowid, required in recipe_to_required.items():
            if not required:
                continue
            matched = required & user_ingredients
            missing = required - user_ingredients
            if not matched:
                continue

            info = recipe_infos.get(recipe_rowid)
            if not info:
                continue

            steps = split_steps(info["instructions"])
            ingredient_match = len(matched) / max(len(required), 1)
            s_simple = simple_score(len(steps))
            s_health = health_score(required)
            s_balance = balance_score(required)
            total = 0.45 * ingredient_match + 0.25 * s_simple + 0.20 * s_health + 0.10 * s_balance

            item = {
                "recipe_rowid": recipe_rowid,
                "title": info["title"],
                "required_ingredients": sorted(required),
                "matched_ingredients": sorted(matched),
                "missing_ingredients": sorted(missing),
                "ingredient_match_score": round(ingredient_match, 4),
                "simple_score": round(s_simple, 4),
                "health_score": round(s_health, 4),
                "balance_score": round(s_balance, 4),
                "total_score": round(total, 4),
                "step_count": len(steps),
                "ingredients_text": info["ingredients_text"],
                "steps": steps,
            }
            flexible_candidates.append(item)
            if required.issubset(user_ingredients):
                strict_candidates.append(item)

        if mode == "strict":
            selected_pool = strict_candidates
            used_mode = "strict"
        elif mode == "flexible":
            selected_pool = flexible_candidates
            used_mode = "flexible"
        else:
            selected_pool = strict_candidates if strict_candidates else flexible_candidates
            used_mode = "strict" if strict_candidates else "flexible_fallback"

        selected_pool.sort(key=lambda x: (x["total_score"], x["ingredient_match_score"], -x["step_count"]), reverse=True)
        results = selected_pool[:top_k]

        return {
            "input_ingredients_raw": ingredients_text,
            "user_ingredients": sorted(user_ingredients),
            "unknown_ingredients": unknown,
            "mode": used_mode,
            "top_k": top_k,
            "recommendations": results,
        }
    finally:
        conn.close()


def format_recommendation_text(result: Dict[str, object]) -> str:
    lines: List[str] = []
    user_ingredients = result.get("user_ingredients", [])
    unknown = result.get("unknown_ingredients", [])
    lines.append("Detected ingredients: " + ", ".join(user_ingredients))
    if unknown:
        lines.append("Ingredients not found in alias table but kept as input: " + ", ".join(unknown))
    lines.append(f"Recommendation mode: {result.get('mode')}")
    lines.append("")

    recs = result.get("recommendations", [])
    if not recs:
        lines.append("No suitable recipes found. Try adding more ingredients or expanding ingredient_alias.csv.")
        return "\n".join(lines)

    for i, rec in enumerate(recs, start=1):
        lines.append(f"Recommendation {i}: {rec['title']}")
        lines.append(f"Score: {rec['total_score']}")
        lines.append("Matched ingredients: " + ", ".join(rec["matched_ingredients"]))
        if rec.get("missing_ingredients"):
            lines.append("Missing ingredients: " + ", ".join(rec["missing_ingredients"]))
        lines.append(
            "Reason: This recipe has a relatively high ingredient match and is ranked with simple steps, health score, and nutrition balance."
        )
        lines.append("Original ingredients text:")
        lines.append(str(rec.get("ingredients_text", "")).strip())
        lines.append("Steps:")
        steps = rec.get("steps", []) or []
        if steps:
            for j, step in enumerate(steps[:12], start=1):
                lines.append(f"{j}. {step}")
        else:
            lines.append("1. No structured steps found in the database entry.")
        lines.append("")
    return "\n".join(lines).strip()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Recommend recipes from SQLite DB using available ingredients.")
    parser.add_argument("--db", required=True, help="Path to recipe SQLite DB.")
    parser.add_argument("--alias", required=True, help="Path to ingredient_alias.csv.")
    parser.add_argument("--ingredients", required=True, help="Comma-separated English ingredients, e.g. 'tomato,egg,rice'.")
    parser.add_argument("--top-k", type=int, default=3, help="Number of recipes to output.")
    parser.add_argument("--table", default="recipes", help="Recipe table name. Default: recipes; auto-detect if missing.")
    parser.add_argument("--index-table", default="recipe_ingredient_index", help="Ingredient index table name.")
    parser.add_argument("--mode", choices=["auto", "strict", "flexible"], default="auto", help="auto=strict first, flexible fallback.")
    parser.add_argument("--output-json", default="", help="Optional path to save recommendation JSON.")
    parser.add_argument("--output-txt", default="", help="Optional path to save readable English recommendation text.")
    parser.add_argument("--translation-prompt", default="", help="Optional translate_recipe_prompt.txt path.")
    parser.add_argument("--translation-prompt-out", default="", help="Optional path to save Chinese translation prompt with recipe_result filled in.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = recommend(
        db_path=Path(args.db).expanduser().resolve(),
        alias_csv=Path(args.alias).expanduser().resolve(),
        ingredients_text=args.ingredients,
        top_k=args.top_k,
        recipe_table=args.table,
        index_table=args.index_table,
        mode=args.mode,
    )
    text = format_recommendation_text(result)
    print(text)

    if args.output_json:
        out_json = Path(args.output_json).expanduser().resolve()
        out_json.parent.mkdir(parents=True, exist_ok=True)
        with out_json.open("w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\n[OK] JSON saved to: {out_json}")

    if args.output_txt:
        out_txt = Path(args.output_txt).expanduser().resolve()
        out_txt.parent.mkdir(parents=True, exist_ok=True)
        out_txt.write_text(text, encoding="utf-8")
        print(f"[OK] Text saved to: {out_txt}")

    if args.translation_prompt and args.translation_prompt_out:
        prompt_template = Path(args.translation_prompt).expanduser().read_text(encoding="utf-8")
        prompt = prompt_template.replace("{recipe_result}", text)
        out_prompt = Path(args.translation_prompt_out).expanduser().resolve()
        out_prompt.parent.mkdir(parents=True, exist_ok=True)
        out_prompt.write_text(prompt, encoding="utf-8")
        print(f"[OK] Chinese translation prompt saved to: {out_prompt}")


if __name__ == "__main__":
    main()
