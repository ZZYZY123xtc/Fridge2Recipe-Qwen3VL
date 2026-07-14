
import argparse
import json
import re
from pathlib import Path

import torch
import torch_npu
from PIL import Image
from transformers import Qwen3VLForConditionalGeneration, AutoProcessor

PROMPT = """Carefully inspect every region of the image and list all food ingredients you can confidently identify. Check small, partially occluded, and edge objects. Do not guess and do not repeat ingredients. Output strict JSON only, in this format:
{"ingredients":["ingredient1","ingredient2"]}"""

def extract_json_block(text: str):
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass

    match = re.search(r'\{.*\}', text, flags=re.S)
    if match:
        block = match.group(0)
        try:
            return json.loads(block)
        except Exception:
            return {"raw_text": text, "json_block": block}
    return {"raw_text": text}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-path", required=True, help="HF model directory")
    parser.add_argument("--image", required=True, help="image path")
    parser.add_argument("--max-new-tokens", type=int, default=256)
    args = parser.parse_args()

    model_path = Path(args.model_path)
    image_path = Path(args.image)

    if not model_path.exists():
        raise FileNotFoundError(f"模型目录不存在: {model_path}")
    if not image_path.exists():
        raise FileNotFoundError(f"图片不存在: {image_path}")

    print(f"Loading model from: {model_path}")
    processor = AutoProcessor.from_pretrained(model_path, trust_remote_code=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        model_path,
        torch_dtype=torch.bfloat16,
        trust_remote_code=True,
    )
    model = model.to("npu:0")
    model.eval()

    image = Image.open(image_path).convert("RGB")

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image", "image": image},
                {"type": "text", "text": PROMPT},
            ],
        }
    ]

    text = processor.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    inputs = processor(
        text=[text],
        images=[image],
        padding=True,
        return_tensors="pt",
    )

    for k, v in inputs.items():
        if hasattr(v, "to"):
            inputs[k] = v.to("npu:0")

    with torch.no_grad():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=args.max_new_tokens,
            do_sample=False,
        )

    generated_ids_trimmed = [
        out_ids[len(in_ids):] for in_ids, out_ids in zip(inputs["input_ids"], generated_ids)
    ]
    output_text = processor.batch_decode(
        generated_ids_trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )[0]

    parsed = extract_json_block(output_text)

    print("\n===== RAW OUTPUT =====")
    print(output_text)

    print("\n===== PARSED OUTPUT =====")
    print(json.dumps(parsed, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
