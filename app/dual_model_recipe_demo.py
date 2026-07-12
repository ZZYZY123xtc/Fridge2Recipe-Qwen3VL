import argparse
import json
import subprocess
from pathlib import Path


DROP_CATEGORIES = {"beverage"}
DROP_NAMES = {"water"}

NAME_FIX = {
    "pepper": "bell pepper",
}


def load_model_ingredients(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    items = []
    for x in data.get("ingredients", []):
        if not isinstance(x, dict):
            continue

        name = str(x.get("name", "")).strip().lower()
        category = str(x.get("category", "")).strip().lower()

        if not name:
            continue

        # 饮料/水先不进入菜谱推荐，避免推荐饮品。
        if category in DROP_CATEGORIES:
            continue
        if name in DROP_NAMES:
            continue

        # 模型输出 vegetable pepper 时，转成 bell pepper，避免和 black pepper 调味料混淆。
        if name == "pepper" and category == "vegetable":
            name = "bell pepper"
        else:
            name = NAME_FIX.get(name, name)

        items.append(name)

    return sorted(set(items)), data


def run_recommender(label, ingredients, args):
    ingredients_str = ",".join(ingredients)

    out_json = Path(args.output_dir) / f"{label}_recipe_results.json"
    out_txt = Path(args.output_dir) / f"{label}_recipe_results_en.txt"
    out_prompt = Path(args.output_dir) / f"{label}_recipe_translation_prompt.txt"

    cmd = [
        "python", "scripts/recommend_recipes.py",
        "--db", args.db,
        "--alias", args.alias,
        "--ingredients", ingredients_str,
        "--top-k", str(args.top_k),
        "--output-json", str(out_json),
        "--output-txt", str(out_txt),
        "--translation-prompt", args.translation_prompt,
        "--translation-prompt-out", str(out_prompt),
    ]

    print(f"\n[RUN] {label}")
    print("[INGREDIENTS]", ingredients_str)
    subprocess.run(cmd, check=True)

    return out_json, out_txt, out_prompt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-json", required=True)
    parser.add_argument("--finetuned-json", required=True)
    parser.add_argument("--db", default="/home/ma-user/work/Fridge2Recipe/data/recipe_dataset/recipe-dataset/5k-recipes.db")
    parser.add_argument("--alias", default="/home/ma-user/work/Fridge2Recipe/data/processed/ingredient_alias.csv")
    parser.add_argument("--translation-prompt", default="scripts/translate_recipe_prompt.txt")
    parser.add_argument("--output-dir", default="output/dual_model_demo")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    base_items, base_raw = load_model_ingredients(args.base_json)
    ft_items, ft_raw = load_model_ingredients(args.finetuned_json)

    base_recipe_json, base_recipe_txt, base_prompt = run_recommender("base_model", base_items, args)
    ft_recipe_json, ft_recipe_txt, ft_prompt = run_recommender("finetuned_model", ft_items, args)

    comparison = {
        "base_model": {
            "source_json": args.base_json,
            "ingredients_for_recipe": base_items,
            "raw_model_output": base_raw,
            "recipe_json": str(base_recipe_json),
            "recipe_txt": str(base_recipe_txt),
            "translation_prompt": str(base_prompt),
        },
        "finetuned_model": {
            "source_json": args.finetuned_json,
            "ingredients_for_recipe": ft_items,
            "raw_model_output": ft_raw,
            "recipe_json": str(ft_recipe_json),
            "recipe_txt": str(ft_recipe_txt),
            "translation_prompt": str(ft_prompt),
        },
        "shared_ingredients": sorted(set(base_items) & set(ft_items)),
        "only_base": sorted(set(base_items) - set(ft_items)),
        "only_finetuned": sorted(set(ft_items) - set(base_items)),
    }

    comparison_json = out_dir / "dual_model_comparison.json"
    comparison_json.write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    md = []
    md.append("# Fridge2Recipe Dual-Model Demo Result\n")
    md.append("## 1. Image Recognition Comparison\n")
    md.append("| Model | Ingredients used for recipe recommendation |")
    md.append("|---|---|")
    md.append(f"| Base Qwen3-VL-8B | {', '.join(base_items)} |")
    md.append(f"| Fine-tuned Fridge2Recipe-Qwen3VL-8B | {', '.join(ft_items)} |")
    md.append("")
    md.append("## 2. Difference\n")
    md.append(f"- Shared ingredients: {', '.join(comparison['shared_ingredients']) or '-'}")
    md.append(f"- Only in base model: {', '.join(comparison['only_base']) or '-'}")
    md.append(f"- Only in fine-tuned model: {', '.join(comparison['only_finetuned']) or '-'}")
    md.append("")
    md.append("## 3. Base Model Recipe Recommendation\n")
    md.append(Path(base_recipe_txt).read_text(encoding="utf-8"))
    md.append("")
    md.append("## 4. Fine-tuned Model Recipe Recommendation\n")
    md.append(Path(ft_recipe_txt).read_text(encoding="utf-8"))

    summary_md = out_dir / "dual_model_summary.md"
    summary_md.write_text("\n".join(md), encoding="utf-8")

    print("\n[OK] comparison json:", comparison_json)
    print("[OK] summary markdown:", summary_md)
    print("\n===== INGREDIENT COMPARISON =====")
    print("Base:", ", ".join(base_items))
    print("Fine-tuned:", ", ".join(ft_items))
    print("Shared:", ", ".join(comparison["shared_ingredients"]) or "-")
    print("Only base:", ", ".join(comparison["only_base"]) or "-")
    print("Only fine-tuned:", ", ".join(comparison["only_finetuned"]) or "-")


if __name__ == "__main__":
    main()
