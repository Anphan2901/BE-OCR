import re
import json
import ollama
from collections import Counter
from typing import Dict, Optional

# --- HELPER ---
def extract_json_safe(text):
    if not text: return {}
    text = text.strip()
    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        try: return json.loads(match.group(0))
        except: pass
    if '```json' in text: text = text.split('```json')[1].split('```')[0].strip()
    elif '```' in text: text = text.split('```')[1].split('```')[0].strip()
    try: return json.loads(text)
    except: return {}

# ==============================================================================
# 1. LOGIC METADATA (TỪ PIPELINE.PY - DÙNG LLM TRỰC TIẾP)
# ==============================================================================

def extract_with_llama(text: str, missing_fields: list) -> Dict[str, Optional[str]]:
    result = {}
    if not missing_fields: return result
    
    fields_str = ", ".join(missing_fields)
    
    # Prompt Gốc từ metadata_extractor.py
    prompt = f"""
    You are an intelligent document parser capable of handling various invoice formats.
    Your task is to extract specific metadata from the provided OCR text.

    ### TARGET FIELDS TO EXTRACT:
    {fields_str}

    ### EXTRACTION STRATEGY (Read carefully):

    1. **company_name** (The Vendor/Supplier):
       - Look for keywords like "Vendor:", "Supplier:", "From:". 
       - If not found, analyze the header. The Vendor is usually the logo/name at the top.
       - Distinguish between "Ship To" (Buyer) and Vendor.

    2. **po_number** (Purchase Order Number):
       - Look for "PO#", "P.O. No", "Order No". 
       - Value is typically alphanumeric.

    3. **date**:
       - Look for "DATE:", "Date", "DATED". Format YYYY-MM-DD.

    4. **ship_to** (Delivery Destination):
       - PRIORITY RULE: Look specifically for **"SHIP TO"**, "DELIVER TO".
       - Ignore "TO" if "SHIP TO" exists.
       - Extract the FULL BLOCK (Name + Address).

    5. **total_amount**:
       - Look for the final grand total.

    ### INPUT TEXT:
    {text[:2500]}...

    ### OUTPUT FORMAT:
    Return ONLY a valid JSON object. {{ "field": "value" or null }}.
    """
    
    try:
        response = ollama.chat(model='llama2', messages=[{'role': 'user', 'content': prompt}], format='json', options={'temperature': 0})
        extracted = extract_json_safe(response['message']['content'])
        for f in missing_fields:
            if f in extracted and extracted[f]: result[f] = extracted[f]
    except Exception as e:
        print(f"      ⚠️ Llama2 failed: {e}")
        
    return result

# ==============================================================================
# 2. LOGIC TÍNH TOTAL & CURRENCY (TỪ PIPELINE.PY)
# ==============================================================================

def extract_total_from_bottom(text):
    """Logic lấy Total từ text toàn trang (Tách từ pipeline.py)"""
    prompt = f"""
    You are a document analysis AI. Extract the total amount from this invoice text.
    Look for the final total, grand total, or net amount.
    Return ONLY the number in format like 123,456.78 or 123456.78, nothing else.
    If no total found, return "none".

    Text: {text[:4000]}
    """
    try:
        response = ollama.chat(model='llama2', messages=[{'role': 'user', 'content': prompt}])
        answer = response['message']['content'].strip()
        if 'none' in answer.lower(): return None
        
        amounts = re.findall(r'\d{1,3}(?:,\d{3})*\.?\d*', answer)
        if amounts:
            val = float(amounts[0].replace(',', ''))
            return f"{val:,.2f}"
    except: pass
    return None

def find_amount_column_with_llama(headers, rows):
    import json
    sample = rows[:3]
    prompt = f"""
    You are a professional document extraction AI.
    Analyze the table headers and sample rows below.
    Identify which column contains the monetary amounts or totals (money values).
    Return ONLY the exact column name from the headers list, with no additional text or explanation.

    Headers: {headers}
    Sample rows: {json.dumps(sample, ensure_ascii=False)}

    Column name:
    """
    try:
        resp = ollama.chat(model='llama2', messages=[{'role': 'user', 'content': prompt}])
        col = resp['message']['content'].strip().replace('"', '').replace("'", "").replace("Column name:", "").strip()
        if col in headers: return col
    except: pass
    return None

def calculate_total_from_table(table_data):
    """Tính TOTAL từ dữ liệu bảng (Logic Heuristic + Regex phức tạp)"""
    import re
    def _parse_number_token(tok):
        if not tok or not any(ch.isdigit() for ch in tok): return None
        s = tok.replace(' ', '').replace('USDI', 'USD').replace('USD', '')
        if ',' in s and '.' in s: return float(s.replace(',', '')) # 1,234.56
        if '.' in s and ',' not in s: return float(s) # 1234.56
        try: return float(s.replace(',', '')) # 1,234
        except: return None

    total = 0.0
    found_amounts = []
    
    try:
        for table in table_data:
            rows = table.get('rows', [])
            if not rows: continue
            headers = list(rows[0].keys())
            
            # 1. Tìm cột tiền
            amount_col = find_amount_column_with_llama(headers, rows)
            
            # Fallback heuristic
            if not amount_col:
                potential_cols = []
                for h in headers:
                    has_amounts = False
                    for row in rows:
                        val = str(row.get(h, ''))
                        if re.search(r'\d', val) and ('$' in val or 'USD' in val or '.' in val):
                            has_amounts = True; break
                    if has_amounts: potential_cols.append(h)
                
                if potential_cols: amount_col = potential_cols[-1]

            if not amount_col: continue

            # 2. Cộng dồn
            print(f"      Amount column: {amount_col}")
            for row in rows:
                col_value = row.get(amount_col, '')
                if not isinstance(col_value, str): continue
                
                text = col_value.replace(' ', '').replace('USD', '').replace('USDI', '')
                tokens = re.findall(r'[\d\.,]+', text)
                
                for tok in tokens:
                    parsed = _parse_number_token(tok)
                    if parsed is not None:
                        total += parsed
                        found_amounts.append(parsed)
                        break # Chỉ lấy số đầu tiên

        if found_amounts:
            return f"{total:,.2f}"
            
    except Exception as e:
        print(f"      ⚠️ Lỗi tính TOTAL: {str(e)}")
    return None

# ==============================================================================
# 3. LOGIC LỌC BẢNG (TỪ METADATA_EXTRACTOR.PY)
# ==============================================================================

def clean_table_with_llama(headers, rows):
    if not rows: return None
    if len(rows) > 0: effective_headers = list(rows[0].keys())
    else: return rows

    row_counts = []
    for r in rows:
        filled = sum(1 for h in effective_headers if str(r.get(h, '')).strip().lower() not in ['nan', 'none', 'null', 'nil', ''])
        row_counts.append(filled)

    if not row_counts: return rows
    common = Counter(row_counts).most_common(1)
    target_col = common[0][0] if common else 0
    max_col = max(row_counts)
    if target_col <= 1 and max_col > 1: target_col = max_col
    if target_col <= 1: return rows

    start_index = -1
    threshold = max(1, target_col - 1)
    for i in range(len(rows) - 1):
        if row_counts[i] >= threshold and row_counts[i+1] >= threshold:
            start_index = i; break
            
    if start_index > 0: return rows[start_index:]
    elif start_index == 0: return rows
    else:
        for i in range(len(rows)):
            if row_counts[i] >= threshold: return rows[i:]
        return rows

# ==============================================================================
# 3. LOGIC FIX MERGED CELLS (Detect & Fix dữ liệu bị lẫn trong ô)
# ==============================================================================

def fix_merged_cells_with_llm(rows, headers):
    """
    Detect và fix các cell bị lẫn dữ liệu (ví dụ: 'US$3,656.00| 4 durm/pallet')
    
    Logic:
    1. Scan toàn bộ rows để tìm cell có dấu '|'
    2. Split dữ liệu bằng '|' và assign đúng columns
    3. Merge rows trống vào row trước đó (dữ liệu tiếp tục)
    4. Gọi LLM để semantic analyze và fix column assignments
    
    Args:
        rows (list): Danh sách rows (dicts)
        headers (list): Danh sách headers
    
    Returns:
        list: Rows đã được fix
    """
    import json
    
    fixed_rows = []
    
    for row_idx, row in enumerate(rows):
        row_copy = row.copy()
        cells_with_pipe = {}
        
        # 1. Detect cells có '|' (dữ liệu bị lẫn)
        for col, value in row_copy.items():
            value_str = str(value).strip()
            if '|' in value_str:
                cells_with_pipe[col] = value_str
        
        # 2. Nếu có cell với '|', gọi LLM để fix semantic
        if cells_with_pipe:
            prompt = f"""
            You are a data extraction expert. A table row has data merged in one cell with '|' separator.
            
            [TABLE HEADERS]: {json.dumps(headers, ensure_ascii=False)}
            [CURRENT ROW]: {json.dumps(row_copy, ensure_ascii=False)}
            [MERGED CELLS]: {json.dumps(cells_with_pipe, ensure_ascii=False)}
            
            For each merged cell (with |), split by '|' and assign parts to correct columns.
            Return JSON with corrected values ONLY for columns that changed.
            
            Example: if TOTAL has "US$3,656.00| 4 drums/pallet", return {{"TOTAL": "US$3,656.00", "MEMO": "4 drums/pallet"}}
            
            Return ONLY valid JSON: {{"column": "value"}}
            """
            
            try:
                response = ollama.chat(
                    model='llama2',
                    messages=[{'role': 'user', 'content': prompt}],
                    format='json',
                    options={'temperature': 0}
                )
                
                fixed_data = extract_json_safe(response['message']['content'])
                
                if fixed_data:
                    row_copy.update(fixed_data)
                
            except Exception as e:
                # Fallback: Simple split by |
                for col, value in cells_with_pipe.items():
                    parts = value.split('|')
                    row_copy[col] = parts[0].strip()
                    # Try assign 2nd part to MEMO if exists
                    if len(parts) > 1 and 'MEMO' in headers:
                        row_copy['MEMO'] = parts[1].strip()
        
        # 3. Bỏ qua row hoàn toàn trống
        # Check xem row có dữ liệu gì không (ít nhất 1 cell có dữ liệu)
        has_data = any(str(v).strip() for v in row_copy.values())
        if not has_data:
            continue
        
        fixed_rows.append(row_copy)
    
    return fixed_rows
    
# ==============================================================================
# 4. LOGIC AI SEMANTIC MAPPING (FIXED)
# ==============================================================================

def map_headers_to_schema(headers):
    if not headers: return {}
    
    valid_keys = ["item_code", "description", "quantity", "unit_price", "extended_price", "uom"]
    
    prompt = f"""
    Map Invoice Headers to Target Keys.
    
    [TARGET KEYS]: {json.dumps(valid_keys)}
    [INPUT HEADERS]: {json.dumps(headers)}
    
    RULES:
    1. "ITEM", "No.", "Part No" -> MUST map to "item_code".
    2. "DESC", "DESCRIPTION", "Details" -> MUST map to "description".
    3. "Rate", "Price" -> "unit_price".
    4. "Amt", "Total" -> "extended_price".
    5. Return JSON: {{ "Input Header": "Target Key" }}
    6. Ignore irrelevant headers.
    """
    
    try:
        response = ollama.chat(model='llama2', messages=[{'role': 'user', 'content': prompt}], format='json', options={'temperature': 0})
        mapping = extract_json_safe(response['message']['content'])
        return {k: v for k, v in mapping.items() if v in valid_keys}
    except:
        return {}