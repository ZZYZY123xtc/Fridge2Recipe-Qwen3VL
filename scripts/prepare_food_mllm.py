#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Convert FOOD-INGREDIENTS COCO annotations into multimodal SFT JSON.

Input directory expected:
  data/food_ingredients/
  ├── train/_annotations.coco.json
  ├── valid/_annotations.coco.json
  └── test/_annotations.coco.json

Output files:
  food_ingredients_mllm_train.json
  food_ingredients_mllm_valid.json
  food_ingredients_mllm_test.json
  unmapped_categories_train.txt / valid / test

Design choice for Fridge2Recipe Plan B:
- The model is trained to output English structured ingredient JSON.
- Recipe retrieval uses English canonical ingredients.
- Final user-facing Chinese translation is handled after recommendation.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

USER_PROMPT = (
    "Identify the visible food ingredients in this image and output strict JSON. "
    "The JSON must contain two fields: ingredients and uncertain_items. "
    "ingredients must be a list of objects, and each object must contain name and category. "
    "Use English lowercase ingredient names. "
    "Do not output any extra explanation."
)

VALID_SPLITS = ("train", "valid", "test")


def normalize_text(text: str) -> str:
    """Normalize labels and aliases for matching."""
    text = (text or "").strip().lower()
    text = text.replace("_", " ").replace("-", " ")
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def simple_singular_forms(label: str) -> List[str]:
    """Return a few simple singular variants to improve category matching."""
    forms = [label]
    if label.endswith("ies") and len(label) > 3:
        forms.append(label[:-3] + "y")
    if label.endswith("oes") and len(label) > 3:
        forms.append(label[:-2])  # tomatoes -> tomato
    if label.endswith("es") and len(label) > 2:
        forms.append(label[:-2])
    if label.endswith("s") and len(label) > 1:
        forms.append(label[:-1])
    # preserve order, remove duplicates
    out = []
    seen = set()
    for x in forms:
        if x and x not in seen:
            out.append(x)
            seen.add(x)
    return out


def load_alias_table(alias_csv: Path) -> Dict[str, Dict[str, str]]:
    """
    Load ingredient_alias.csv and build alias -> canonical entry map.

    Required columns:
      canonical_name,en_aliases,category
    """
    if not alias_csv.exists():
        raise FileNotFoundError(f"Alias CSV not found: {alias_csv}")

    alias_map: Dict[str, Dict[str, str]] = {}
    with alias_csv.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"canonical_name", "en_aliases", "category"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Alias CSV missing columns: {sorted(missing)}")

        for row in reader:
            canonical = normalize_text(row["canonical_name"])
            category = normalize_text(row["category"])
            if not canonical:
                continue
            entry = {"canonical_name": canonical, "category": category or "other"}
            alias_map[canonical] = entry
            aliases = [canonical]
            aliases.extend((row.get("en_aliases") or "").split(";"))
            for alias in aliases:
                alias_norm = normalize_text(alias)
                if alias_norm:
                    alias_map[alias_norm] = entry
    return alias_map


def canonicalize_label(raw_label: str, alias_map: Dict[str, Dict[str, str]]) -> Optional[Dict[str, str]]:
    """Map a raw COCO category name to canonical ingredient entry."""
    label = normalize_text(raw_label)
    for candidate in simple_singular_forms(label):
        if candidate in alias_map:
            return alias_map[candidate]
    return None


def read_coco_annotations(annotation_file: Path) -> Tuple[Dict[int, str], Dict[int, str], Dict[int, List[int]]]:
    """Return image_id->file_name, category_id->name, image_id->category_ids."""
    with annotation_file.open("r", encoding="utf-8") as f:
        coco = json.load(f)

    image_id_to_file: Dict[int, str] = {}
    for img in coco.get("images", []):
        if "id" in img and "file_name" in img:
            image_id_to_file[int(img["id"])] = str(img["file_name"])

    category_id_to_name: Dict[int, str] = {}
    for cat in coco.get("categories", []):
        if "id" in cat and "name" in cat:
            category_id_to_name[int(cat["id"])] = str(cat["name"])

    image_id_to_cats: Dict[int, List[int]] = defaultdict(list)
    for ann in coco.get("annotations", []):
        if "image_id" in ann and "category_id" in ann:
            image_id_to_cats[int(ann["image_id"])].append(int(ann["category_id"]))

    return image_id_to_file, category_id_to_name, image_id_to_cats


def resolve_image_path(split_dir: Path, data_root: Path, file_name: str) -> Path:
    """Resolve image path from COCO file_name."""
    p1 = split_dir / file_name
    p2 = data_root / file_name
    if p1.exists():
        return p1.resolve()
    if p2.exists():
        return p2.resolve()
    # Roboflow usually stores images inside split dir; return expected absolute path even if not present yet.
    return p1.resolve()


def build_samples_for_split(
    data_root: Path,
    split: str,
    output_dir: Path,
    alias_map: Dict[str, Dict[str, str]],
    max_samples: Optional[int] = None,
    keep_unmapped: bool = False,
) -> Dict[str, int]:
    split_dir = data_root / split
    annotation_file = split_dir / "_annotations.coco.json"
    if not annotation_file.exists():
        print(f"[WARN] Skip split '{split}', annotation not found: {annotation_file}")
        return {"samples": 0, "images_seen": 0, "unmapped_unique": 0}

    image_id_to_file, category_id_to_name, image_id_to_cats = read_coco_annotations(annotation_file)

    samples: List[Dict[str, object]] = []
    unmapped_counter: Counter[str] = Counter()
    images_seen = 0

    for image_id in sorted(image_id_to_file.keys()):
        images_seen += 1
        raw_category_names = []
        for cat_id in image_id_to_cats.get(image_id, []):
            cat_name = category_id_to_name.get(cat_id)
            if cat_name:
                raw_category_names.append(cat_name)

        # Deduplicate raw labels while preserving normalized alphabetical order.
        raw_category_names = sorted(set(raw_category_names), key=lambda x: normalize_text(x))

        ingredient_entries = []
        seen_canonical = set()
        for raw_label in raw_category_names:
            mapped = canonicalize_label(raw_label, alias_map)
            if mapped is None:
                norm = normalize_text(raw_label)
                if norm:
                    unmapped_counter[norm] += 1
                    if keep_unmapped and norm not in seen_canonical:
                        ingredient_entries.append({"name": norm, "category": "other"})
                        seen_canonical.add(norm)
                continue

            canonical = mapped["canonical_name"]
            if canonical not in seen_canonical:
                ingredient_entries.append({"name": canonical, "category": mapped["category"]})
                seen_canonical.add(canonical)

        # If no usable ingredient remains, skip this image.
        if not ingredient_entries:
            continue

        assistant_json = {
            "ingredients": ingredient_entries,
            "uncertain_items": [],
        }
        image_path = resolve_image_path(split_dir, data_root, image_id_to_file[image_id])
        sample = {
            "images": [str(image_path)],
            "messages": [
                {"role": "user", "content": USER_PROMPT},
                {
                    "role": "assistant",
                    "content": json.dumps(assistant_json, ensure_ascii=False, separators=(",", ":")),
                },
            ],
        }
        samples.append(sample)
        if max_samples is not None and max_samples > 0 and len(samples) >= max_samples:
            break

    output_file = output_dir / f"food_ingredients_mllm_{split}.json"
    with output_file.open("w", encoding="utf-8") as f:
        json.dump(samples, f, ensure_ascii=False, indent=2)

    unmapped_file = output_dir / f"unmapped_categories_{split}.txt"
    with unmapped_file.open("w", encoding="utf-8") as f:
        for name, count in unmapped_counter.most_common():
            f.write(f"{name}\t{count}\n")

    print(f"[OK] {split}: wrote {len(samples)} samples -> {output_file}")
    print(f"[OK] {split}: wrote unmapped labels -> {unmapped_file}")
    return {
        "samples": len(samples),
        "images_seen": images_seen,
        "unmapped_unique": len(unmapped_counter),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare FOOD-INGREDIENTS multimodal SFT JSON for Fridge2Recipe.")
    parser.add_argument("--data-root", required=True, help="Root directory of FOOD-INGREDIENTS COCO dataset.")
    parser.add_argument("--output-dir", required=True, help="Directory to write processed JSON files.")
    parser.add_argument("--alias", required=True, help="Path to ingredient_alias.csv.")
    parser.add_argument("--max-train", type=int, default=1000, help="Maximum train samples. Use <=0 for no limit.")
    parser.add_argument("--max-valid", type=int, default=200, help="Maximum valid samples. Use <=0 for no limit.")
    parser.add_argument("--max-test", type=int, default=200, help="Maximum test samples. Use <=0 for no limit.")
    parser.add_argument(
        "--keep-unmapped",
        action="store_true",
        help="Keep categories not found in alias CSV as category='other'. Default: skip unmapped labels.",
    )
    return parser.parse_args()


def limit_or_none(value: int) -> Optional[int]:
    return None if value is None or value <= 0 else value


def main() -> None:
    args = parse_args()
    data_root = Path(args.data_root).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    alias_csv = Path(args.alias).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    alias_map = load_alias_table(alias_csv)
    print(f"[INFO] Loaded {len(alias_map)} alias entries from {alias_csv}")

    split_limits = {
        "train": limit_or_none(args.max_train),
        "valid": limit_or_none(args.max_valid),
        "test": limit_or_none(args.max_test),
    }
    summary = {}
    for split in VALID_SPLITS:
        summary[split] = build_samples_for_split(
            data_root=data_root,
            split=split,
            output_dir=output_dir,
            alias_map=alias_map,
            max_samples=split_limits[split],
            keep_unmapped=args.keep_unmapped,
        )

    summary_file = output_dir / "prepare_food_mllm_summary.json"
    with summary_file.open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"[OK] Summary -> {summary_file}")


if __name__ == "__main__":
    main()
