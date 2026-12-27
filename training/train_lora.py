"""Fine-tune a small coding model on the RWIDE dataset. Needs an NVIDIA GPU (a free Colab T4 works).

pip install unsloth
python training/make_dataset.py
python training/train_lora.py
ollama create rwide-coder -f training/out/Modelfile
"""
from pathlib import Path

from datasets import load_dataset
from trl import SFTConfig, SFTTrainer
from unsloth import FastLanguageModel

HERE = Path(__file__).parent
OUT = HERE / "out"
BASE = "unsloth/Qwen2.5-Coder-1.5B-Instruct"

model, tokenizer = FastLanguageModel.from_pretrained(BASE, max_seq_length=4096, load_in_4bit=True)
model = FastLanguageModel.get_peft_model(
    model, r=16, lora_alpha=16,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])

data = load_dataset("json", data_files=str(HERE / "rwide_dataset.jsonl"), split="train")
data = data.map(lambda row: {"text": tokenizer.apply_chat_template(row["messages"], tokenize=False)})

SFTTrainer(
    model=model, processing_class=tokenizer, train_dataset=data,
    args=SFTConfig(dataset_text_field="text", max_seq_length=4096, per_device_train_batch_size=4,
                   num_train_epochs=2, learning_rate=2e-4, logging_steps=10, output_dir=str(OUT / "checkpoints"),
                   report_to="none"),
).train()

model.save_pretrained_gguf(str(OUT / "gguf"), tokenizer, quantization_method="q4_k_m")
gguf = next(p for p in OUT.rglob("*.gguf"))
(OUT / "Modelfile").write_text(f"FROM {gguf.resolve()}\nPARAMETER temperature 0.2\n", encoding="utf-8")
print("Done. Next: ollama create rwide-coder -f", OUT / "Modelfile")
