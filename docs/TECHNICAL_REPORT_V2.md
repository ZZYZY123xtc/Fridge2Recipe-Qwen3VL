# Fridge2Recipe-Qwen3VL V2 技术报告

## 1. 项目目标

本项目基于 Qwen3-VL-8B-Instruct，完成：

- 冰箱食材图像识别
- Base 与 Finetuned 模型对比
- 英文结构化食材 JSON 输出
- SQLite 菜谱数据库检索
- “现在就能做”与“补买一种食材即可”两级推荐
- 中文食材与中文菜谱展示
- Gradio 网页 Demo

## 2. 数据集

项目合并三套 COCO 食材数据集。

最终数据规模：

| Split | 图片数 | 标注数 | 类别数 |
|---|---:|---:|---:|
| Train | 12,598 | 53,585 | 174 |
| Valid | 1,402 | 6,719 | 162 |
| Test | 1,122 | 6,896 | 149 |

数据处理包括：

- 类别名称小写化
- 下划线和连字符统一
- 简单单复数归一
- 去除重复食材
- 排除无标注图片
- 转换为多模态 SFT JSON

## 3. 训练环境

- 平台：华为云 ModelArts
- NPU：4 × Ascend 910B 系列
- Python：3.11
- PyTorch：2.7.1
- torch_npu：2.7.1
- CANN：8.3.RC1
- MindSpeed-MM：26.0.0
- 模型：Qwen3-VL-8B-Instruct
- 分布式训练：FSDP2
- Checkpoint：Torch DCP

## 4. 核心训练参数

```yaml
micro_batch_size: 1
global_batch_size: 8
lr: 1.0e-5
lr_decay_style: cosine
lr_warmup_fraction: 0.1
seq_length: 1024
train_iters: 1575
save_interval: 525
eval_interval: 525

实际最终使用：

iteration 1050

约为：

1050 × 8 / 12598 ≈ 0.67 epoch
5. 参数选择原因
micro_batch_size = 1

多模态图像会产生大量视觉 token，Qwen3-VL-8B 显存占用高，因此单卡微批次设为 1。

global_batch_size = 8

四卡下：

1 × 2 次梯度累积 × 4 卡 = 8
lr = 1e-5

属于大模型全参数 SFT 的保守学习率，避免大幅破坏预训练能力。

warmup = 0.1

前 10% 步数进行预热，降低训练初期梯度冲击。

train_iters = 1575
12598 / 8 ≈ 1575

约等于完整训练 1 epoch。

save_interval = 525

对应约 1/3、2/3 和 1 epoch 三个阶段，避免保存过多大 checkpoint。

6. 冻结策略
vision_encoder:
  freeze: true

vision_projector:
  freeze: false

text_decoder:
  freeze: false

设计目标：

保留 Vision Encoder 原有视觉能力
训练视觉投影层以适配食材任务
训练 Text Decoder 学习 JSON 输出格式

实验表明，Text Decoder 全参数更新可能导致复杂场景通用能力下降。

7. 两卡与四卡

两卡可以完成模型加载、前向和反向，但在第一次 Adam 优化器状态初始化时发生 OOM。

因此正式训练改为四卡 FSDP2，以分片：

参数
梯度
优化器状态
8. 权重转换

训练前：

mm-convert Qwen3VLConverter hf_to_dcp \
  --hf_dir BASE_MODEL \
  --dcp_dir DCP_MODEL

训练后：

mm-convert Qwen3VLConverter dcp_to_hf \
  --load_dir iter_0001050 \
  --save_dir fridge2recipe-recall-1050-hf \
  --model_assets_dir BASE_MODEL
9. 一卡推理

一卡不能同时常驻 Base 与 Finetuned 两套 8B 模型，因此采用：

Base 加载 → 推理 → 释放
Finetuned 加载 → 推理 → 释放
Base 再次加载 → 中文整理 → 释放

推理参数：

dtype=torch.bfloat16
do_sample=False
max_new_tokens=256
10. 菜谱检索

菜谱数据库使用 SQLite：

recipes
recipe_ingredient_index

推荐分层：

缺失 0 个核心食材：现在就能做
缺失 1 个核心食材：补买一种食材即可
缺失 2 个及以上：默认不展示

内部排序综合考虑：

食材匹配度
营养倾向
制作难度
缺失食材数量

页面不会展示内部评分和权重。

11. 实验结果

复杂冰箱图上：

Base 模型识别约 8 类食材。

Finetuned 1050-step 模型只识别约 2 类食材。

说明：

微调模型成功学习 JSON 格式
但复杂冰箱场景召回率下降

主要原因可能包括：

训练集多数为单食材或少食材图片
COCO 标注不一定覆盖全部可见食材
保守提示词强化 Precision、抑制 Recall
Text Decoder 全参数更新导致任务过拟合
训练场景与实际复杂冰箱场景不一致
12. 结论

V2 完成了：

多模态识别
+ 双模型对比
+ SQLite 检索
+ 分层推荐
+ 中文整理
+ Gradio 展示

本项目最重要的技术结论是：

高召回多模态微调的关键，不是简单增加训练步数，而是保证标签完整、训练场景一致，并合理控制可训练参数范围。
