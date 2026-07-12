# Fridge2Recipe Qwen3-VL fine-tuning summary

Dataset:
FOOD-INGREDIENTS dataset converted to MindSpeed-MM MLLM format.

Model:
Qwen/Qwen3-VL-8B-Instruct

Framework:
MindSpeed-MM 26.0.0 on Ascend NPU

Training:
The model was fine-tuned for 200 iterations on 4 Ascend NPUs.

Final checkpoint:
ckpt/qwen3vl_fridge_sft_200

Performance:
Elapsed Time Per iteration: 2423.2 ms
Average Samples per Second: 3.301
Consumed Tokens per Second: 75.923
