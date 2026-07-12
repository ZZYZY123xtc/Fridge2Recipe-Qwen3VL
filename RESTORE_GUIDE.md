# Fridge2Recipe 恢复说明

## 项目路径

/home/ma-user/work/Fridge2Recipe

## Demo 必需资源

1. GitHub 代码；
2. Base Qwen3-VL-8B-Instruct；
3. Finetuned HuggingFace 模型；
4. SQLite 菜谱数据库；
5. 测试图片；
6. 静态 Demo 输出。

## OBS 路径

Base 模型：
obs://fridge2recipe-zzy-20260711/Fridge2Recipe/base_models/Qwen3-VL-8B-Instruct/

Finetuned 模型：
obs://fridge2recipe-zzy-20260711/Fridge2Recipe/fridge2recipe-qwen3vl-8b-hf/

DCP checkpoint：
obs://fridge2recipe-zzy-20260711/Fridge2Recipe/qwen3vl_fridge_sft_200/

SQLite 数据库：
obs://fridge2recipe-zzy-20260711/Fridge2Recipe/recipe_dataset/5k-recipes.db

## Gradio

启动：

export GRADIO_SERVER_NAME=0.0.0.0
export GRADIO_SERVER_PORT=7860
python app/fridge2recipe_gradio_llm_demo.py

访问：

当前 Notebook 地址前缀 + /proxy/7860/

例如：

https://authoring-modelarts.cn-southwest-2.huaweicloud.com/<notebook-id>/proxy/7860/
