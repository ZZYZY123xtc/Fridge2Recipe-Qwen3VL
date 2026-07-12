import argparse
import json
import re
import time
from pathlib import Path

import torch
import torch_npu
from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
from qwen_vl_utils import process_vision_info


PROMPT = """You are a food ingredient recognition assistant for a fridge-to-recipe system.

Identify the visible food ingredients in the image.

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
- Focus only on visible food ingredients.
- Do not include bowls, plates, packages, utensils, fridge shelves, hands, or background objects.
- Do not include common seasonings unless they are clearly visible as food ingredients.
- If you are unsure, put the item name in uncertain_items.
- Keep ingredient names simple, for example: tomato, egg, chicken, onion, rice, milk, cheese, cucumber.
"""


def extract_json(text: str):
    text = text.strip()

    # Remove possible markdown fences.
    text = re.sub(r"^```json\s*", "", text)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    # Try direct parse first.
    try:
        return json.loads(text)
    except Exception:
        pass

    # Try to extract the first JSON object.
    m = re.search(r"\{.*\}", text, flags=re.S)
    if m:
        return json.loads(m.group(0))

    raise ValueError("No valid JSON object found in model output.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model",
        default="/home/ma-user/work/Fridge2Recipe/models/fridge2recipe-qwen3vl-8b-hf",
    )
    parser.add_argument("--image", required=True)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--output-json", default="output/ingredients_finetuned.json")
    parser.add_argument("--output-raw", default="output/ingredients_finetuned_raw.txt")
    args = parser.parse_args()

    model_path = Path(args.model)
    image_path = Path(args.image)

    if not model_path.exists():
        raise FileNotFoundError(f"Model path not found: {model_path}")
    if not image_path.exists():
        raise FileNotFoundError(f"Image path not found: {image_path}")

    device = "npu:0"

    print("[INFO] model:", model_path)
    print("[INFO] image:", image_path)
    print("[INFO] device:", device)

    t0 = time.time()

    processor = AutoProcessor.from_pretrained(
        str(model_path),
        trust_remote_code=True,
    )

    model = Qwen3VLForConditionalGeneration.from_pretrained(
        str(model_path),
        torch_dtype=torch.bfloat16,
        trust_remote_code=True,
        low_cpu_mem_usage=True,
    )

    model = model.to(device)
    model.eval()

    print(f"[INFO] model loaded in {time.time() - t0:.2f} sec")

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image", "image": str(image_path)},
                {"type": "text", "text": PROMPT},
            ],
        }
    ]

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
    )

    inputs = inputs.to(device)

    print("[INFO] start generation...")
    t1 = time.time()

    with torch.inference_mode():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=args.max_new_tokens,
            do_sample=False,
        )

    generated_ids_trimmed = generated_ids[:, inputs.input_ids.shape[1]:]

    output_text = processor.batch_decode(
        generated_ids_trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )[0]

    infer_time = time.time() - t1
    print(f"[INFO] inference time: {infer_time:.2f} sec")

    Path(args.output_raw).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_raw).write_text(output_text, encoding="utf-8")

    print("\n===== RAW MODEL OUTPUT =====")
    print(output_text)

    try:
        parsed = extract_json(output_text)
    except Exception as e:
        parsed = {
            "parse_error": str(e),
            "raw_output": output_text,
        }

    Path(args.output_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_json).write_text(
        json.dumps(parsed, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n===== PARSED JSON =====")
    print(json.dumps(parsed, ensure_ascii=False, indent=2))
    print(f"\n[OK] raw saved to: {args.output_raw}")
    print(f"[OK] json saved to: {args.output_json}")


if __name__ == "__main__":
    main()
