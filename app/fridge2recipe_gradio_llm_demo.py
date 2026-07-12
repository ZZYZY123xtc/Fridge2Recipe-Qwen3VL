import argparse
import gc
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import gradio as gr
import torch
import torch_npu
from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
from qwen_vl_utils import process_vision_info


PROJECT_ROOT = Path("/home/ma-user/work/Fridge2Recipe")

BASE_MODEL = PROJECT_ROOT / "MindSpeed-MM/model_from_hf/Qwen3-VL-8B-Instruct"
FINETUNED_MODEL = PROJECT_ROOT / "models/fridge2recipe-qwen3vl-8b-hf"

DB_PATH = PROJECT_ROOT / "data/recipe_dataset/recipe-dataset/5k-recipes.db"
ALIAS_PATH = PROJECT_ROOT / "data/processed/ingredient_alias.csv"
RECOMMENDER = PROJECT_ROOT / "scripts/recommend_recipes.py"
TRANSLATION_PROMPT = PROJECT_ROOT / "scripts/translate_recipe_prompt.txt"

OUTPUT_DIR = PROJECT_ROOT / "output/gradio_llm_demo"
UPLOAD_DIR = PROJECT_ROOT / "uploads"


# 这里只是推荐前的规则清洗，不是中文翻译。
# water / beverage 不适合进入菜谱检索；vegetable pepper 转成 bell pepper 防止匹配到黑胡椒。
DROP_CATEGORIES = {"beverage"}
DROP_NAMES = {"water"}
NAME_FIX = {
    "pepper": "bell pepper",
}


VISION_PROMPT = """You are a conservative food ingredient recognition assistant for a fridge-to-recipe system.

Identify only clearly visible food ingredients in the image.

Output strict JSON only. Do not output markdown. Do not explain.

JSON schema:
{
  "ingredients": [
    {"name": "tomato", "category": "vegetable"}
  ],
  "uncertain_items": []
}

Rules:
- Use English lowercase ingredient names.
- Only include ingredients that are clearly visible.
- Do not guess hidden or unclear items.
- Do not infer ingredients from common sense.
- Do not include bowls, plates, packages, jars, utensils, fridge shelves, hands, labels, watermarks, or background objects.
- If an item is partially visible but uncertain, put it in uncertain_items instead of ingredients.
- For leafy vegetables, use generic names like "leafy greens", "cabbage", or "lettuce" if the exact type is unclear.
- For meat, use "pork", "beef", "chicken", "sausage", or generic "meat" only if the type is unclear.
- Do not output onion, garlic, mushroom, carrot, or egg unless they are clearly visible.
- Keep the list concise.
"""


def clear_memory():
    gc.collect()
    try:
        torch.npu.empty_cache()
    except Exception:
        pass
    try:
        torch_npu.npu.empty_cache()
    except Exception:
        pass


def extract_json(text: str):
    text = text.strip()
    text = re.sub(r"^```json\s*", "", text)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    try:
        return json.loads(text)
    except Exception:
        pass

    m = re.search(r"\{.*\}", text, flags=re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass

    return {"parse_error": "No valid JSON found", "raw_output": text}


def infer_ingredients(model_path: Path, image_path: Path, label: str):
    device = "npu:0"
    t0 = time.time()

    processor = AutoProcessor.from_pretrained(str(model_path), trust_remote_code=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        str(model_path),
        torch_dtype=torch.bfloat16,
        trust_remote_code=True,
        low_cpu_mem_usage=True,
    )

    model = model.to(device)
    model.eval()
    load_time = time.time() - t0

    messages = [{
        "role": "user",
        "content": [
            {"type": "image", "image": str(image_path)},
            {"type": "text", "text": VISION_PROMPT},
        ],
    }]

    text = processor.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    image_inputs, video_inputs = process_vision_info(messages)

    inputs = processor(
        text=[text],
        images=image_inputs,
        videos=video_inputs,
        padding=True,
        return_tensors="pt",
    ).to(device)

    t1 = time.time()
    with torch.inference_mode():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=256,
            do_sample=False,
        )

    generated_ids_trimmed = generated_ids[:, inputs.input_ids.shape[1]:]

    raw = processor.batch_decode(
        generated_ids_trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )[0]

    infer_time = time.time() - t1
    parsed = extract_json(raw)

    del model
    del processor
    del inputs
    clear_memory()

    return {
        "label": label,
        "model_path": str(model_path),
        "raw_output": raw,
        "parsed": parsed,
        "load_time_sec": round(load_time, 2),
        "inference_time_sec": round(infer_time, 2),
    }


def normalize_ingredients(parsed_json):
    items = []

    for x in parsed_json.get("ingredients", []):
        if not isinstance(x, dict):
            continue

        name = str(x.get("name", "")).strip().lower()
        category = str(x.get("category", "")).strip().lower()

        if not name:
            continue
        if category in DROP_CATEGORIES:
            continue
        if name in DROP_NAMES:
            continue

        if name == "pepper" and category == "vegetable":
            name = "bell pepper"
        else:
            name = NAME_FIX.get(name, name)

        items.append(name)

    return sorted(set(items))


def run_recommender(label, ingredients, run_dir: Path, top_k: int):
    ingredients_str = ",".join(ingredients)

    out_json = run_dir / f"{label}_recipe_results.json"
    out_txt = run_dir / f"{label}_recipe_results_en.txt"
    out_prompt = run_dir / f"{label}_recipe_translation_prompt.txt"

    cmd = [
        "python", str(RECOMMENDER),
        "--db", str(DB_PATH),
        "--alias", str(ALIAS_PATH),
        "--ingredients", ingredients_str,
        "--top-k", str(top_k),
        "--output-json", str(out_json),
        "--output-txt", str(out_txt),
        "--translation-prompt", str(TRANSLATION_PROMPT),
        "--translation-prompt-out", str(out_prompt),
    ]

    subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=True)

    return out_json, out_txt, out_prompt


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def compact_recipe_json(recipe_json_path, top_n=3):
    data = load_json(recipe_json_path)

    result = {}

    section_map = [
        ("strict_best_matches", "A. Strict best matches"),
        ("recommended_with_room_temperature_pantry", "B. Recommended matches with room-temperature pantry staples"),
    ]

    for key, title in section_map:
        recipes = data.get(key, [])[:top_n]
        result[title] = []

        for rec in recipes:
            result[title].append({
                "title": rec.get("title", ""),
                "score": rec.get("total_score", rec.get("score", "")),
                "matched_photo_ingredients": rec.get("matched_photo_ingredients", []),
                "assumed_room_temperature_staples": rec.get("assumed_room_temperature_staples", []),
                "ignored_seasoning_or_aromatics": rec.get("ignored_seasoning_or_aromatics", []),
                "original_ingredients_text": rec.get("original_ingredients_text", rec.get("ingredients_text", "")),
                "steps": rec.get("steps", [])[:4],
            })

    return result


def build_chinese_generation_prompt(base_items, ft_items, base_recipe_json, ft_recipe_json, top_n):
    shared = sorted(set(base_items) & set(ft_items))
    only_base = sorted(set(base_items) - set(ft_items))
    only_ft = sorted(set(ft_items) - set(base_items))

    base_recipes = compact_recipe_json(base_recipe_json, top_n=top_n)
    ft_recipes = compact_recipe_json(ft_recipe_json, top_n=top_n)

    source = {
        "image_recognition_comparison": {
            "base_qwen3_vl_8b": base_items,
            "finetuned_fridge2recipe_qwen3vl_8b": ft_items,
            "shared_ingredients": shared,
            "only_base": only_base,
            "only_finetuned": only_ft,
        },
        "base_model_recipe_recommendations": base_recipes,
        "finetuned_model_recipe_recommendations": ft_recipes,
    }

    return f"""你是 Fridge2Recipe 项目的中文 Demo 文案生成助手。

请根据下面的英文结构化结果，生成适合课堂展示的中文 Demo 输出。

严格要求：
1. 用中文输出 Markdown。
2. 不要编造不存在的食材、菜谱或步骤。
3. 保留“双模型对比”的结构：
   - 原始 Qwen3-VL-8B
   - 微调后 Fridge2Recipe-Qwen3VL-8B
4. 先展示两组模型识别到的食材，并说明共同识别与差异。
5. 然后分别展示两组模型对应的菜谱推荐。
6. 每个模型分成两类：
   - A. 最匹配菜谱：只使用图像识别食材与默认调味料/辛香料。
   - B. 推荐匹配菜谱：允许默认家中有米饭、面条、意面、面粉、面包等常温储备。
7. 每类最多展示 {top_n} 个菜谱。
8. 菜名需要翻译成中文，并在括号里保留英文原名。
9. 做法步骤要压缩成 2-3 条中文，不要逐字长翻译。
10. 输出语气自然，适合 Demo 页面展示。
11. 不要输出英文大段原文。

下面是结构化英文结果：
{json.dumps(source, ensure_ascii=False, indent=2)}
"""


def generate_chinese_with_model(prompt, model_path: Path, max_new_tokens=2048):
    device = "npu:0"

    processor = AutoProcessor.from_pretrained(str(model_path), trust_remote_code=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        str(model_path),
        torch_dtype=torch.bfloat16,
        trust_remote_code=True,
        low_cpu_mem_usage=True,
    )

    model = model.to(device)
    model.eval()

    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": prompt},
        ],
    }]

    text = processor.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    inputs = processor(
        text=[text],
        padding=True,
        return_tensors="pt",
    ).to(device)

    with torch.inference_mode():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
        )

    generated_ids_trimmed = generated_ids[:, inputs.input_ids.shape[1]:]

    output = processor.batch_decode(
        generated_ids_trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )[0].strip()

    del model
    del processor
    del inputs
    clear_memory()

    return output


def save_uploaded_image(image_path):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    src = Path(image_path)
    dst = UPLOAD_DIR / f"demo_{int(time.time())}_{src.name}"
    shutil.copy(src, dst)
    return dst


def run_demo(image, top_k, translate_model_choice):
    if image is None:
        return "请先上传一张图片。", "", "", ""

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    run_id = f"run_{int(time.time())}"
    run_dir = OUTPUT_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    image_path = save_uploaded_image(image)

    logs = []
    logs.append(f"图片已保存：{image_path}")

    logs.append("开始调用原始 Qwen3-VL-8B 识别食材……")
    base_result = infer_ingredients(BASE_MODEL, image_path, "Base Qwen3-VL-8B")
    base_items = normalize_ingredients(base_result["parsed"])
    logs.append(f"原始模型完成：加载 {base_result['load_time_sec']}s，推理 {base_result['inference_time_sec']}s")

    logs.append("开始调用微调后 Fridge2Recipe-Qwen3VL-8B 识别食材……")
    ft_result = infer_ingredients(FINETUNED_MODEL, image_path, "Fine-tuned Fridge2Recipe-Qwen3VL-8B")
    ft_items = normalize_ingredients(ft_result["parsed"])
    logs.append(f"微调模型完成：加载 {ft_result['load_time_sec']}s，推理 {ft_result['inference_time_sec']}s")

    (run_dir / "base_ingredients.json").write_text(
        json.dumps(base_result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (run_dir / "finetuned_ingredients.json").write_text(
        json.dumps(ft_result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    logs.append("开始根据原始模型识别结果推荐菜谱……")
    base_recipe_json, base_recipe_txt, _ = run_recommender("base_model", base_items, run_dir, top_k)

    logs.append("开始根据微调模型识别结果推荐菜谱……")
    ft_recipe_json, ft_recipe_txt, _ = run_recommender("finetuned_model", ft_items, run_dir, top_k)

    comparison = {
        "image": str(image_path),
        "base_items": base_items,
        "finetuned_items": ft_items,
        "shared_ingredients": sorted(set(base_items) & set(ft_items)),
        "only_base": sorted(set(base_items) - set(ft_items)),
        "only_finetuned": sorted(set(ft_items) - set(base_items)),
        "base_recipe_json": str(base_recipe_json),
        "finetuned_recipe_json": str(ft_recipe_json),
    }

    (run_dir / "comparison.json").write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    logs.append("开始调用模型生成中文 Demo 文案……")

    top_n = min(3, int(top_k))
    zh_prompt = build_chinese_generation_prompt(
        base_items=base_items,
        ft_items=ft_items,
        base_recipe_json=base_recipe_json,
        ft_recipe_json=ft_recipe_json,
        top_n=top_n,
    )

    (run_dir / "chinese_generation_prompt.txt").write_text(
        zh_prompt,
        encoding="utf-8",
    )

    translator_model = BASE_MODEL
    if translate_model_choice == "Fine-tuned model":
        translator_model = FINETUNED_MODEL

    zh_result = generate_chinese_with_model(
        prompt=zh_prompt,
        model_path=translator_model,
        max_new_tokens=2048,
    )

    final_md = "\n\n".join([
        "# Fridge2Recipe 中文 Demo 结果",
        zh_result,
        "## 运行记录",
        "\n".join([f"- {x}" for x in logs]),
        f"- 结果目录：{run_dir}",
    ])

    (run_dir / "demo_result_zh.md").write_text(final_md, encoding="utf-8")

    base_json_pretty = json.dumps(base_result["parsed"], ensure_ascii=False, indent=2)
    ft_json_pretty = json.dumps(ft_result["parsed"], ensure_ascii=False, indent=2)

    return final_md, base_json_pretty, ft_json_pretty, str(run_dir)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-name", default="0.0.0.0")
    parser.add_argument("--server-port", type=int, default=7860)
    args = parser.parse_args()

    with gr.Blocks(title="Fridge2Recipe Demo") as demo:
        gr.Markdown(
            """
# Fridge2Recipe：冰箱食材识别与智能菜谱推荐

上传冰箱图片后，系统会完整执行：

1. 原始 Qwen3-VL-8B 识别食材；
2. 微调后 Fridge2Recipe-Qwen3VL-8B 识别食材；
3. 两组食材分别进入 SQLite 菜谱推荐；
4. 调用模型把英文推荐结果整理成中文 Demo 输出。
"""
        )

        with gr.Row():
            with gr.Column(scale=1):
                image = gr.Image(type="filepath", label="上传冰箱 / 食材图片")
                top_k = gr.Slider(
                    minimum=1,
                    maximum=5,
                    value=3,
                    step=1,
                    label="每类推荐数量",
                )
                translate_model_choice = gr.Radio(
                    choices=["Base model", "Fine-tuned model"],
                    value="Base model",
                    label="中文生成使用的模型",
                )
                btn = gr.Button("开始识别并推荐", variant="primary")

            with gr.Column(scale=1):
                base_json = gr.Code(label="原始 Qwen3-VL-8B 识别 JSON", language="json")
                ft_json = gr.Code(label="微调模型识别 JSON", language="json")
                run_dir = gr.Textbox(label="本次运行结果目录")

        final_md = gr.Markdown(label="中文菜谱推荐结果")

        btn.click(
            fn=run_demo,
            inputs=[image, top_k, translate_model_choice],
            outputs=[final_md, base_json, ft_json, run_dir],
        )

    print("\n" + "=" * 80)
    print("[INFO] Gradio service is starting.")
    print(f"[INFO] Local URL: http://127.0.0.1:{args.server_port}")
    print(f"[INFO] In ModelArts/JupyterLab, open this path in your browser:")
    print(f"       /proxy/{args.server_port}/")
    print("[INFO] If your current Notebook URL ends with /lab, replace /lab with the path above.")
    print("=" * 80 + "\n")

    demo.launch(
        server_name=args.server_name,
        server_port=args.server_port,
        share=False,
    )


if __name__ == "__main__":
    main()
