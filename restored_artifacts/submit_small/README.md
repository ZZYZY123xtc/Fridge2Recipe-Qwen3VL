# Fridge2Recipe 前期准备文件

项目名：**Fridge2Recipe：基于 Qwen3-VL 轻量微调的食材识别与智能菜谱推荐系统**

本准备包采用 Plan B：

```text
内部英文处理：图片 → 英文食材 JSON → 英文 SQLite 菜谱检索 → 英文推荐结果
最终中文展示：把英文推荐结果交给大语言模型翻译成中文
```

这样可以避免复杂的中英文双向映射，先把课程项目的最小闭环跑通。

---

## 1. 文件结构

```text
Fridge2Recipe_prepare/
├── README.md
├── scripts/
│   ├── prepare_food_mllm.py
│   ├── build_recipe_index.py
│   ├── recommend_recipes.py
│   └── translate_recipe_prompt.txt
├── data/
│   └── processed/
│       └── ingredient_alias.csv
└── configs/
    └── finetune_qwen3vl_fridge_notes.md
```

---

## 2. 每个文件的作用

| 文件 | 作用 |
|---|---|
| `prepare_food_mllm.py` | 把 FOOD-INGREDIENTS 的 COCO 标注转成多模态 SFT JSON |
| `build_recipe_index.py` | 读取 `5k-recipes.db`，根据英文 alias 建菜谱食材索引 |
| `recommend_recipes.py` | 输入英文食材列表，输出 Top 2-3 个英文菜谱推荐 |
| `translate_recipe_prompt.txt` | 把英文推荐结果翻译成中文展示时使用的提示词 |
| `ingredient_alias.csv` | 英文食材标准名 + 英文别名 + 类别，用于英文菜谱匹配 |
| `finetune_qwen3vl_fridge_notes.md` | 进入 4 卡 Notebook 后修改 Qwen3-VL 微调脚本的备忘录 |

---

## 3. 进入 4 卡 Notebook 后创建目录

```bash
cd /home/ma-user/work
mkdir -p Fridge2Recipe
cd Fridge2Recipe

mkdir -p scripts data/food_ingredients data/recipe_dataset data/processed configs output logs ckpt submit
```

把准备包里的文件上传到对应位置：

```text
scripts/prepare_food_mllm.py
scripts/build_recipe_index.py
scripts/recommend_recipes.py
scripts/translate_recipe_prompt.txt
data/processed/ingredient_alias.csv
configs/finetune_qwen3vl_fridge_notes.md
README.md
```

---

## 4. 下载 FOOD-INGREDIENTS dataset

从 Roboflow Universe 下载 FOOD-INGREDIENTS dataset，格式选择 **COCO JSON**。

解压后整理为：

```text
/home/ma-user/work/Fridge2Recipe/data/food_ingredients/
├── train/_annotations.coco.json
├── valid/_annotations.coco.json
└── test/_annotations.coco.json
```

如果目录名多了一层，例如 `FOOD-INGREDIENTS-DATASET-4/`，可以复制：

```bash
cp -r FOOD-INGREDIENTS-DATASET-4/train /home/ma-user/work/Fridge2Recipe/data/food_ingredients/
cp -r FOOD-INGREDIENTS-DATASET-4/valid /home/ma-user/work/Fridge2Recipe/data/food_ingredients/
cp -r FOOD-INGREDIENTS-DATASET-4/test  /home/ma-user/work/Fridge2Recipe/data/food_ingredients/
```

---

## 5. 下载 recipe-dataset

```bash
cd /home/ma-user/work/Fridge2Recipe/data/recipe_dataset
git clone https://github.com/josephrmartinez/recipe-dataset.git
cd recipe-dataset
ls
```

检查 SQLite：

```bash
sqlite3 5k-recipes.db ".tables"
sqlite3 5k-recipes.db ".schema recipes"
sqlite3 5k-recipes.db "SELECT Title, Ingredients, Instructions FROM recipes LIMIT 3;"
```

---

## 6. 转换 FOOD-INGREDIENTS 为多模态 SFT 数据

```bash
cd /home/ma-user/work/Fridge2Recipe

python scripts/prepare_food_mllm.py \
  --data-root /home/ma-user/work/Fridge2Recipe/data/food_ingredients \
  --output-dir /home/ma-user/work/Fridge2Recipe/data/processed \
  --alias /home/ma-user/work/Fridge2Recipe/data/processed/ingredient_alias.csv \
  --max-train 1000 \
  --max-valid 200 \
  --max-test 200
```

输出：

```text
data/processed/food_ingredients_mllm_train.json
data/processed/food_ingredients_mllm_valid.json
data/processed/food_ingredients_mllm_test.json
data/processed/unmapped_categories_train.txt
data/processed/prepare_food_mllm_summary.json
```

如果想保留 alias 表里没有的食材类别，可以加：

```bash
--keep-unmapped
```

但第一版建议先不加，只训练常见食材，减少噪声。

---

## 7. 建立菜谱食材索引

```bash
cd /home/ma-user/work/Fridge2Recipe

python scripts/build_recipe_index.py \
  --db /home/ma-user/work/Fridge2Recipe/data/recipe_dataset/recipe-dataset/5k-recipes.db \
  --alias /home/ma-user/work/Fridge2Recipe/data/processed/ingredient_alias.csv
```

它会在原 SQLite 里新建：

```text
recipe_ingredient_index
```

这个表用于后续推荐。它不会重写原始菜谱内容。

---

## 8. 测试菜谱推荐

```bash
cd /home/ma-user/work/Fridge2Recipe

python scripts/recommend_recipes.py \
  --db /home/ma-user/work/Fridge2Recipe/data/recipe_dataset/recipe-dataset/5k-recipes.db \
  --alias /home/ma-user/work/Fridge2Recipe/data/processed/ingredient_alias.csv \
  --ingredients "tomato,egg,rice,onion,chicken" \
  --top-k 3 \
  --output-json output/recipe_results.json \
  --output-txt output/recipe_results_en.txt \
  --translation-prompt scripts/translate_recipe_prompt.txt \
  --translation-prompt-out output/recipe_translation_prompt.txt
```

输出结果是英文推荐。最后把 `output/recipe_translation_prompt.txt` 交给大语言模型，即可生成中文展示版。

---

## 9. MindSpeed-MM / Qwen3-VL 微调

先看：

```text
configs/finetune_qwen3vl_fridge_notes.md
```

大致流程：

```bash
cd /home/ma-user/work/Fridge2Recipe
source /usr/local/Ascend/ascend-toolkit/set_env.sh
source /usr/local/Ascend/nnal/atb/set_env.sh

git clone --branch 26.0.0 https://gitcode.com/Ascend/MindSpeed-MM.git
cd MindSpeed-MM

bash scripts/install.sh --megatron --msid 96bc0a3bf3398bf45ac26e0bded95ee174ac449b
pip install -r examples/qwen3vl/requirements.txt
```

然后根据课程指导下载/转换 Qwen3-VL 权重，并复制修改训练脚本：

```bash
cp examples/qwen3vl/finetune_qwen3vl_8B.sh \
   examples/qwen3vl/finetune_qwen3vl_8B_fridge.sh
```

重点改：

```text
DATASET_PATH=/home/ma-user/work/Fridge2Recipe/data/processed/food_ingredients_mllm_train.json
SAVE_PATH=/home/ma-user/work/Fridge2Recipe/ckpt/qwen3vl_fridge_lora
```

建议第一轮：

```text
train_iters=100-300
micro_batch_size=1
global_batch_size=8
seq_length=1024
lr=1e-5
LoRA rank=8
```

启动训练：

```bash
bash examples/qwen3vl/finetune_qwen3vl_8B_fridge.sh
```

---

## 10. 打包提交成果

训练和测试结束后：

```bash
cd /home/ma-user/work/Fridge2Recipe
mkdir -p submit

cp -r scripts submit/
cp -r configs submit/
cp -r data/processed submit/
cp -r output submit/ || true
cp -r logs submit/ || true
cp data/recipe_dataset/recipe-dataset/5k-recipes.db submit/ || true
cp -r ckpt/qwen3vl_fridge_lora submit/ckpt || true

zip -r Fridge2Recipe_submit.zip submit
```

下载 `Fridge2Recipe_submit.zip` 后再关闭 4 卡 Notebook。

---

## 11. 课堂展示建议

展示时强调：

1. 模型负责识别食材并输出结构化 JSON；
2. 菜谱推荐来自 SQLite 数据库，不是模型凭空编菜谱；
3. 英文检索保证和英文菜谱库匹配稳定；
4. 最后一层中文翻译只负责展示，不改变检索结果；
5. 项目完成了多模态微调、数据库检索、推荐排序和中文展示的闭环。

推荐准备材料：

```text
predictions_before.json
predictions_after.json
recipe_results.json
recipe_results_en.txt
recipe_results_zh.txt
训练日志截图
Gradio 或命令行 Demo 截图
1 分钟录屏
```
