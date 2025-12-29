from transformers import AutoTokenizer, AutoModel

print("Loading tokenizer...")
tokenizer = AutoTokenizer.from_pretrained("vinai/phobert-base")

print("Loading model...")
model = AutoModel.from_pretrained("vinai/phobert-base")

text = "SỨC KHỎE CÔNG ĐỘNG"
inputs = tokenizer(text, return_tensors="pt")
outputs = model(**inputs)

print("✅ PhoBERT load thành công!")
