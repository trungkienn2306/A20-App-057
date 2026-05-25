from __future__ import annotations

import sys
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

try:
    from transformers import BitsAndBytesConfig
except Exception:
    BitsAndBytesConfig = None


BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "qwen2_5_1_5b_student_chatbot_merged"
SYSTEM_PROMPT = (
    "Bạn là trợ lý hỏi đáp nội quy, quy định và thủ tục của trường đại học. "
    "Chỉ trả lời dựa trên căn cứ được cung cấp. Nếu không đủ căn cứ, hãy nói rõ không đủ căn cứ. "
    "Nếu câu hỏi mơ hồ, hãy hỏi lại để làm rõ. Luôn giữ giọng điệu trang trọng, ngắn gọn và phù hợp môi trường đại học."
)
DEMO_QUESTION = "Em muốn xin giấy xác nhận sinh viên thì làm thế nào?"
DEMO_CONTEXT = (
    "[Các thủ tục hành chính và mẫu biểu dành cho sinh viên - Mục 1] "
    "Sinh viên đăng nhập Studenthub, vào Thủ tục hành chính, tạo yêu cầu và chọn loại giấy xác nhận phù hợp; "
    "nhận kết quả sau 01 ngày làm việc tại Phòng Công tác sinh viên, Phòng 107-G2."
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def load_model():
    has_cuda = torch.cuda.is_available()
    if has_cuda and BitsAndBytesConfig is not None:
        compute_dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        model_kwargs = {
            "trust_remote_code": True,
            "device_map": "auto",
            "quantization_config": BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,
                bnb_4bit_compute_dtype=compute_dtype,
            ),
        }
    else:
        model_kwargs = {
            "trust_remote_code": True,
            "dtype": torch.float32 if not has_cuda else torch.float16,
        }
        if has_cuda:
            model_kwargs["device_map"] = "auto"

    tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(MODEL_PATH, **model_kwargs)
    model.config.use_cache = True
    return tokenizer, model


def build_prompt(question: str, context: str) -> list[dict[str, str]]:
    user_content = question.strip()
    if context.strip():
        user_content += f"\n\nNguồn tài liệu:\n{context.strip()}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def ask_model(tokenizer, model, question: str, context: str) -> str:
    messages = build_prompt(question, context)
    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    device = next(model.parameters()).device
    inputs = tokenizer(prompt, return_tensors="pt").to(device)

    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=320,
            do_sample=False,
            pad_token_id=tokenizer.pad_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )

    generated_ids = outputs[0][inputs["input_ids"].shape[-1] :]
    return tokenizer.decode(generated_ids, skip_special_tokens=True).strip()


def main() -> int:
    print("Loading merged model from:", MODEL_PATH)
    tokenizer, model = load_model()
    print("Model loaded.")
    print("\nCâu hỏi demo:\n")
    print(DEMO_QUESTION)
    print("\nNguồn demo:\n")
    print(DEMO_CONTEXT)

    answer = ask_model(tokenizer, model, DEMO_QUESTION, DEMO_CONTEXT)
    print("\nTrả lời:\n")
    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
