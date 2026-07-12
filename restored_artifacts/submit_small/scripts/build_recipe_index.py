#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build an ingredient index for recipe-dataset SQLite DB.

It scans recipe Title + Ingredients with an English alias table and creates:
  recipe_ingredient_index(recipe_rowid, ingredient, category, matched_alias)

This keeps recipe retrieval deterministic: the model recommends from SQLite content,
not from hallucinated free-generation.
"""

from __future__ import annotations

import argparse
import csv
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


def normalize_text(text: str) -> str:
    text = (text or "").strip().lower()
    text = text.replace("_", " ").replace("-", " ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def load_alias_rows(alias_csv: Path) -> List[Dict[str, str]]:
    if not alias_csv.exists():
        raise FileNotFoundError(f"Alias CSV not found: {alias_csv}")

    rows: List[Dict[str, str]] = []
    with alias_csv.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"canonical_name", "en_aliases", "category"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Alias CSV missing columns: {sorted(missing)}")

        for row in reader:
            canonical = normalize_text(row.get("canonical_name", ""))
            category = normalize_text(row.get("category", "")) or "other"
            if not canonical:
                continue
            aliases = [canonical]
            aliases.extend((row.get("en_aliases") or "").split(";"))
            aliases_norm = []
            seen = set()
            for alias in aliases:
                alias_norm = normalize_text(alias)
                if alias_norm and alias_norm not in seen:
                    aliases_norm.append(alias_norm)
                    seen.add(alias_norm)
            rows.append({"canonical_name": canonical, "category": category, "aliases": aliases_norm})
    return rows


def compile_alias_patterns(alias_rows: List[Dict[str, str]]) -> List[Tuple[str, str, str, re.Pattern]]:
    """Return patterns sorted by alias length descending to prefer longer expressions."""
    compiled: List[Tuple[str, str, str, re.Pattern]] = []
    for row in alias_rows:
        canonical = row["canonical_name"]
        category = row["category"]
        for alias in row["aliases"]:  # type: ignore[index]
            alias_pattern = re.escape(alias).replace(r"\ ", r"\s+")
            pattern = re.compile(rf"(?<![a-z0-9]){alias_pattern}(?![a-z0-9])", flags=re.IGNORECASE)
            compiled.append((canonical, category, alias, pattern))
    compiled.sort(key=lambda x: len(x[2]), reverse=True)
    return compiled


def list_tables(conn: sqlite3.Connection) -> List[str]:
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    return [r[0] for r in cur.fetchall()]


def get_columns(conn: sqlite3.Connection, table: str) -> List[str]:
    cur = conn.execute(f'PRAGMA table_info("{table}")')
    return [r[1] for r in cur.fetchall()]


def pick_column(columns: Sequence[str], candidates: Sequence[str]) -> Optional[str]:
    lower_to_original = {c.lower(): c for c in columns}
    for cand in candidates:
        if cand.lower() in lower_to_original:
            return lower_to_original[cand.lower()]
    return None


def auto_pick_table(conn: sqlite3.Connection, preferred: Optional[str]) -> str:
    tables = list_tables(conn)
    if preferred and preferred in tables:
        return preferred
    if preferred and preferred not in tables:
        print(f"[WARN] Requested table '{preferred}' not found. Available tables: {tables}")

    for table in tables:
        cols = get_columns(conn, table)
        title = pick_column(cols, ["Title", "title", "name"])
        ingredients = pick_column(cols, ["Ingredients", "ingredients", "ingredient"])
        instructions = pick_column(cols, ["Instructions", "instructions", "directions", "steps"])
        if title and ingredients and instructions:
            print(f"[INFO] Auto-selected recipe table: {table}")
            return table
    raise ValueError(f"Could not find a recipe table with Title/Ingredients/Instructions. Tables: {tables}")


def create_index_table(conn: sqlite3.Connection, index_table: str) -> None:
    conn.execute(f'DROP TABLE IF EXISTS "{index_table}"')
    conn.execute(
        f'''
        CREATE TABLE "{index_table}" (
            recipe_rowid INTEGER NOT NULL,
            ingredient TEXT NOT NULL,
            category TEXT NOT NULL,
            matched_alias TEXT NOT NULL,
            PRIMARY KEY (recipe_rowid, ingredient)
        )
        '''
    )
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{index_table}_ingredient ON "{index_table}"(ingredient)')
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{index_table}_recipe ON "{index_table}"(recipe_rowid)')


def build_index(
    db_path: Path,
    alias_csv: Path,
    recipe_table: Optional[str] = "recipes",
    index_table: str = "recipe_ingredient_index",
) -> None:
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite DB not found: {db_path}")

    alias_rows = load_alias_rows(alias_csv)
    patterns = compile_alias_patterns(alias_rows)
    print(f"[INFO] Loaded {len(alias_rows)} canonical ingredients and {len(patterns)} alias patterns")

    conn = sqlite3.connect(str(db_path))
    try:
        table = auto_pick_table(conn, recipe_table)
        columns = get_columns(conn, table)
        title_col = pick_column(columns, ["Title", "title", "name"])
        ingredients_col = pick_column(columns, ["Ingredients", "ingredients", "ingredient"])
        instructions_col = pick_column(columns, ["Instructions", "instructions", "directions", "steps"])
        if not title_col or not ingredients_col or not instructions_col:
            raise ValueError(f"Missing required columns in table {table}. Columns: {columns}")

        create_index_table(conn, index_table)

        sql = f'SELECT rowid, "{title_col}", "{ingredients_col}" FROM "{table}"'
        cur = conn.execute(sql)

        rows_to_insert: List[Tuple[int, str, str, str]] = []
        recipe_count = 0
        indexed_recipe_count = 0
        ingredient_counter = defaultdict(int)

        for recipe_rowid, title, ingredients in cur:
            recipe_count += 1
            searchable_text = normalize_text(f"{title or ''} {ingredients or ''}")
            found: Dict[str, Tuple[str, str]] = {}

            for canonical, category, alias, pattern in patterns:
                if canonical in found:
                    continue
                if pattern.search(searchable_text):
                    found[canonical] = (category, alias)

            if found:
                indexed_recipe_count += 1
            for canonical, (category, alias) in sorted(found.items()):
                rows_to_insert.append((int(recipe_rowid), canonical, category, alias))
                ingredient_counter[canonical] += 1

        conn.executemany(
            f'INSERT OR REPLACE INTO "{index_table}" (recipe_rowid, ingredient, category, matched_alias) VALUES (?, ?, ?, ?)',
            rows_to_insert,
        )
        conn.commit()

        print(f"[OK] Recipes scanned: {recipe_count}")
        print(f"[OK] Recipes with at least one indexed ingredient: {indexed_recipe_count}")
        print(f"[OK] Ingredient index rows inserted: {len(rows_to_insert)}")
        print(f"[OK] Index table created: {index_table}")
        print("[INFO] Top indexed ingredients:")
        for ingredient, count in sorted(ingredient_counter.items(), key=lambda x: x[1], reverse=True)[:20]:
            print(f"  - {ingredient}: {count}")
    finally:
        conn.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build recipe ingredient index for Fridge2Recipe.")
    parser.add_argument("--db", required=True, help="Path to recipe SQLite DB, e.g. 5k-recipes.db")
    parser.add_argument("--alias", required=True, help="Path to ingredient_alias.csv")
    parser.add_argument("--table", default="recipes", help="Recipe table name. Default: recipes; auto-detect if missing.")
    parser.add_argument("--index-table", default="recipe_ingredient_index", help="Index table name to create.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    build_index(
        db_path=Path(args.db).expanduser().resolve(),
        alias_csv=Path(args.alias).expanduser().resolve(),
        recipe_table=args.table,
        index_table=args.index_table,
    )


if __name__ == "__main__":
    main()
