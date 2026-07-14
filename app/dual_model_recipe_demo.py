#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import gc
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

import gradio as gr
import torch
import torch_npu
from PIL import Image
from transformers import AutoProcessor, Qwen3VLForConditionalGeneration


ROOT = Path("/home/ma-user/work/Fridge2Recipe")

BASE_MODEL = ROOT / "models/Qwen3-VL-8B-Instruct-ready"
TUNED_MODEL = ROOT / "models/fridge2recipe-recall-1050-hf"
RECIPE_DB = ROOT / "data/recipe_dataset/recipe-dataset/5k-recipes.db"

sys.path.insert(0, str(ROOT / "scripts"))
from recommend_recipes import fetch_recipes, recommend  # noqa: E402


INFERENCE_PROMPT = """Carefully inspect every region of the image and list all food ingredients you can confidently identify. Check small, partially occluded, and edge objects. Do not guess and do not repeat ingredients. Use English lowercase ingredient names. Output strict JSON only, in this format:
{"ingredients":["ingredient1","ingredient2"]}"""


def clear_npu() -> None:
    gc.collect()
    try:
        torch.npu.empty_cache()
    except Exception:
        pass
    gc.collect()


def extract_ingredients(text: str) -> list[str]:
    text = text.strip()

    try:
        result = json.loads(text)
    except Exception:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            return []
        try:
            result = json.loads(match.group(0))
        except Exception:
            return []

    values = result.get("ingredients", [])
    output: list[str] = []
    seen: set[str] = set()

    for value in values:
        if isinstance(value, dict):
            value = value.get("name", "")
        value = str(value).strip().lower()

        if value and value not in seen:
            output.append(value)
            seen.add(value)

    return output


def load_model(model_path: Path):
    processor = AutoProcessor.from_pretrained(
        model_path,
        trust_remote_code=True,
    )

    model = Qwen3VLForConditionalGeneration.from_pretrained(
        model_path,
        dtype=torch.bfloat16,
        trust_remote_code=True,
    )

    model = model.to("npu:0")
    model.eval()

    return model, processor


def run_image_inference(
    model,
    processor,
    image: Image.Image,
) -> tuple[list[str], str]:
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image", "image": image},
                {"type": "text", "text": INFERENCE_PROMPT},
            ],
        }
    ]

    chat_text = processor.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    inputs = processor(
        text=[chat_text],
        images=[image],
        padding=True,
        return_tensors="pt",
    )

    inputs = {
        key: value.to("npu:0") if hasattr(value, "to") else value
        for key, value in inputs.items()
    }

    with torch.no_grad():
        generated = model.generate(
            **inputs,
            max_new_tokens=256,
            do_sample=False,
        )

    trimmed = [
        output[len(input_ids):]
        for input_ids, output in zip(inputs["input_ids"], generated)
    ]

    raw_text = processor.batch_decode(
        trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )[0]

    return extract_ingredients(raw_text), raw_text


def load_all_recipes():
    conn = sqlite3.connect(RECIPE_DB)
    try:
        return fetch_recipes(conn)
    finally:
        conn.close()


RECIPES = load_all_recipes()


def recommend_for_ingredients(ingredients: list[str]) -> dict[str, Any]:
    if not ingredients:
        return {
            "input_ingredients": [],
            "ready_now": [],
            "buy_one": [],
        }

    return recommend(
        recipes=RECIPES,
        user_ingredients=ingredients,
        include_staples=True,
        top_k=3,
    )


def compact_recipe_data(result: dict[str, Any]) -> dict[str, Any]:
    def compact(items):
        return [
            {
                "title": item["title"],
                "matched_ingredients": item["matched_ingredients"],
                "missing_ingredients": item["missing_ingredients"],
                "reason": item["reason"],
                "ingredients": item["ingredients"],
                "instructions": item["instructions"],
            }
            for item in items
        ]

    return {
        "input_ingredients": result["input_ingredients"],
        "ready_now": compact(result["ready_now"]),
        "buy_one": compact(result["buy_one"]),
    }



def format_recognized_ingredients(
    ingredients: list[str],
    model_label: str,
) -> str:
    """展示由大模型翻译后的食材名称。"""
    if not ingredients:
        return (
            f"### {model_label}识别到的食材\n\n"
            "未解析到有效食材。"
        )

    return (
        f"### {model_label}识别到的食材\n\n"
        + "、".join(ingredients)
        + "\n\n"
        + "> 以下菜谱仅依据上述识别结果与 SQLite 数据库索引进行匹配。"
    )


def translate_ingredient_names(
    model,
    processor,
    ingredients: list[str],
) -> list[str]:
    """使用 Base 大模型将英文食材名称翻译为中文。"""
    if not ingredients:
        return []

    source = json.dumps(
        {"ingredients": ingredients},
        ensure_ascii=False,
    )

    prompt = f"""请将下面 JSON 中的英文食材名称准确翻译为简体中文：

{source}

严格要求：
1. 只翻译食材名称，不增加、不删除、不合并任何食材。
2. 保持原顺序。
3. 只输出严格 JSON，格式如下：
{{"ingredients":["中文食材1","中文食材2"]}}
4. 不输出解释、Markdown 或其他文字。
"""

    messages = [
        {
            "role": "user",
            "content": [{"type": "text", "text": prompt}],
        }
    ]

    chat_text = processor.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    inputs = processor(
        text=[chat_text],
        padding=True,
        return_tensors="pt",
    )

    inputs = {
        key: value.to("npu:0") if hasattr(value, "to") else value
        for key, value in inputs.items()
    }

    with torch.no_grad():
        generated = model.generate(
            **inputs,
            max_new_tokens=256,
            do_sample=False,
        )

    trimmed = [
        output[len(input_ids):]
        for input_ids, output in zip(inputs["input_ids"], generated)
    ]

    translated_text = processor.batch_decode(
        trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )[0]

    translated = extract_ingredients(translated_text)

    # 翻译异常时保留原始结果，避免页面空白
    if len(translated) != len(ingredients):
        return ingredients

    return translated



def translate_recipes(
    model,
    processor,
    result: dict[str, Any],
    model_label: str,
) -> str:
    if not result["ready_now"] and not result["buy_one"]:
        return "没有找到满足当前筛选条件的菜谱。"

    recipe_json = json.dumps(
        compact_recipe_data(result),
        ensure_ascii=False,
    )

    prompt = f"""你是 Fridge2Recipe 的中文菜谱整理助手。

下面是根据“{model_label}”识别结果，从 SQLite 菜谱数据库检索得到的英文内容：

{recipe_json}

请整理成简洁、自然的中文 Markdown。

必须严格遵守以下规则：

1. 只允许使用以下两个固定标题：
   ### 现在就能做
   ### 补买一种食材即可

2. 标题后面不得添加任何括号说明。
   禁止写：
   - 已有全部核心食材
   - 已有食材：……
   - 食材已经齐全
   - 用户家中已经具备……

3. 不要推断用户实际拥有菜谱所需的全部食材。
   只能根据数据库给出的 matched_ingredients 和 missing_ingredients 描述匹配结果。

4. 每道菜只展示：
   - 中文菜名
   - 本次匹配到的食材
   - 还需补充的食材
   - 简要做法

5. 如果 missing_ingredients 为空，写：
   - 还需补充：无（依据当前数据库索引结果）

6. 如果 missing_ingredients 不为空，如实列出缺少的食材。

7. 不展示任何内部评分、排序权重、营养分或难度分。

8. 不编造数据库中没有的食材、步骤或菜谱。

9. 不要重复输出模型识别到的完整食材列表；该列表会由网页单独展示。

10. 每部分最多展示三道菜。
"""

    messages = [
        {
            "role": "user",
            "content": [{"type": "text", "text": prompt}],
        }
    ]

    chat_text = processor.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    inputs = processor(
        text=[chat_text],
        padding=True,
        return_tensors="pt",
    )

    inputs = {
        key: value.to("npu:0") if hasattr(value, "to") else value
        for key, value in inputs.items()
    }

    with torch.no_grad():
        generated = model.generate(
            **inputs,
            max_new_tokens=1000,
            do_sample=False,
        )

    trimmed = [
        output[len(input_ids):]
        for input_ids, output in zip(inputs["input_ids"], generated)
    ]

    return processor.batch_decode(
        trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )[0]


def infer_one_model(
    model_path: Path,
    image: Image.Image,
) -> tuple[list[str], str, dict[str, Any]]:
    model = None
    processor = None

    try:
        model, processor = load_model(model_path)
        ingredients, raw_text = run_image_inference(
            model=model,
            processor=processor,
            image=image,
        )
        recipe_result = recommend_for_ingredients(ingredients)

        return ingredients, raw_text, recipe_result
    finally:
        del model
        del processor
        clear_npu()


def run_demo(image_input, progress=gr.Progress()):
    if image_input is None:
        raise gr.Error("请先上传一张冰箱或食材图片。")

    image = Image.open(image_input).convert("RGB")

    # 1. Base 识别完成后立即显示
    progress(0.05, desc="正在加载 Base 模型")
    base_ingredients, base_raw, base_recipes = infer_one_model(
        BASE_MODEL,
        image,
    )

    base_display = format_recognized_ingredients(
        base_ingredients,
        "Base 模型",
    )

    yield (
        base_display,
        "正在等待中文菜谱整理……",
        "正在识别 Finetuned 模型……",
        "",
    )

    # 2. Finetuned 识别完成后立即显示
    progress(0.38, desc="正在加载 Finetuned 模型")
    tuned_ingredients, tuned_raw, tuned_recipes = infer_one_model(
        TUNED_MODEL,
        image,
    )

    tuned_display = format_recognized_ingredients(
        tuned_ingredients,
        "Finetuned 模型",
    )

    yield (
        base_display,
        "正在生成中文菜谱……",
        tuned_display,
        "正在生成中文菜谱……",
    )

    # 3. 保留原来的 Base 大模型翻译逻辑
    progress(0.70, desc="正在生成中文菜谱展示")
    translator_model = None
    translator_processor = None

    try:
        translator_model, translator_processor = load_model(BASE_MODEL)

        base_ingredients_zh = translate_ingredient_names(
            translator_model,
            translator_processor,
            base_ingredients,
        )

        tuned_ingredients_zh = translate_ingredient_names(
            translator_model,
            translator_processor,
            tuned_ingredients,
        )

        base_display = format_recognized_ingredients(
            base_ingredients_zh,
            "Base 模型",
        )
        tuned_display = format_recognized_ingredients(
            tuned_ingredients_zh,
            "Finetuned 模型",
        )

        base_zh = translate_recipes(
            translator_model,
            translator_processor,
            base_recipes,
            "Base 模型",
        )

        # Base 菜谱完成后先更新一次
        yield (
            base_display,
            base_zh,
            tuned_display,
            "正在生成中文菜谱……",
        )

        tuned_zh = translate_recipes(
            translator_model,
            translator_processor,
            tuned_recipes,
            "Finetuned 模型",
        )
    finally:
        del translator_model
        del translator_processor
        clear_npu()

    progress(1.0, desc="完成")

    yield (
        base_display,
        base_zh,
        tuned_display,
        tuned_zh,
    )


CSS = """
.gradio-container {
    max-width: 1400px !important;
    margin: 0 auto !important;
}

#upload-box {
    max-width: 460px;
    margin: 0 auto;
}

#intro-box {
    padding: 8px 18px;
}

#run-button {
    margin-top: 16px;
}

.result-column {
    border: 1px solid #e5e7eb;
    border-radius: 12px;
    padding: 16px;
    min-height: 180px;
}
"""
CSS = """
.gradio-container {
    max-width: 1400px !important;
}

#top-row {
    align-items: stretch;
}

#image-box {
    height: 260px !important;
}

#intro {
    padding: 15px;
    border: 1px solid #ddd;
    border-radius: 12px;
}

#result-box {
    min-height: 500px;
}
"""


with gr.Blocks(
    title="Fridge2Recipe 双模型 Demo",
    css=CSS,
) as demo:

    gr.Markdown(
        """
# 🧊 Fridge2Recipe

上传冰箱图片，比较 **Base Qwen3-VL**
与 **1050-step Finetuned Qwen3-VL**
的食材识别与菜谱推荐效果。
"""
    )


    # =====================
    # 第一行：图片 + 项目介绍
    # =====================

    with gr.Row(elem_id="top-row"):

        with gr.Column(scale=1):

            image_input = gr.Image(
                type="filepath",
                label="上传冰箱图片",
                height=260,
            )


        with gr.Column(scale=1):

            gr.Markdown(
                """
<div id="intro">

## 项目介绍
Fridge2Recipe 是一个基于 Qwen3-VL 的冰箱食材识别与菜谱推荐系统。
流程：
1. 多模态模型识别冰箱食材
2. SQLite 菜谱数据库检索
特点：
- 基础模型与微调模型对比
- 支持“现在就能做”和“补买一种食材即可”

</div>
"""
            )

            run_button = gr.Button(
                "开始双模型识别与菜谱推荐",
                variant="primary",
            )


    # =====================
    # 第二行：两个模型左右
    # =====================

    with gr.Row():

        with gr.Column(scale=1):

            gr.Markdown(
                "## Base Qwen3-VL"
            )

            base_ingredients = gr.Markdown()

            base_recipes = gr.Markdown()



        with gr.Column(scale=1):

            gr.Markdown(
                "## Finetuned Qwen3-VL"
            )

            tuned_ingredients = gr.Markdown()

            tuned_recipes = gr.Markdown()



    run_button.click(
        fn=run_demo,
        inputs=[
            image_input
        ],
        outputs=[
            base_ingredients,
            base_recipes,
            tuned_ingredients,
            tuned_recipes,
        ],
    )
if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1)
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
    )
