import torch
import numpy as np
import ollama
import json
import re
import cv2
import os
from PIL import Image
from src.core.config import Config

# --- HELPER: VẼ BOUNDING BOX TSR TỪNG HÀNG (DEBUG) ---
def draw_tsr_rows_debug(table_image, rows_bboxes, cols_bboxes, grid, header_idx, output_path=None):
    """
    Vẽ bounding box của từng hàng + cột TSR lên ảnh table_crop để debug.
    
    Args:
        table_image (PIL.Image): Ảnh bảng crop (sau khi cắt từ ảnh gốc)
        rows_bboxes (list): List bbox hàng từ TSR [[x1,y1,x2,y2], ...]
        cols_bboxes (list): List bbox cột từ TSR [[x1,y1,x2,y2], ...]
        grid (list): 2D grid chứa text từ OCR
        header_idx (int): Index của hàng header (-1 nếu không tìm thấy)
        output_path (str): Đường dẫn lưu ảnh. Mặc định là extraction_bucket
    
    Returns:
        str: Đường dẫn ảnh đã lưu
    """
    import time
    
    # Convert PIL to numpy array (BGR format cho cv2)
    img_arr = np.array(table_image)
    if len(img_arr.shape) == 3 and img_arr.shape[2] == 3:
        img_arr = cv2.cvtColor(img_arr, cv2.COLOR_RGB2BGR)
    
    img_draw = img_arr.copy().astype(np.uint8)
    h, w = img_draw.shape[:2]
    
    # VẼ CÁC BBOX HÀNG (mỗi hàng một màu khác)
    colors_rows = [
        (255, 0, 0),      # Blue
        (0, 255, 0),      # Green
        (0, 0, 255),      # Red
        (255, 255, 0),    # Cyan
        (255, 0, 255),    # Magenta
        (0, 255, 255),    # Yellow
        (128, 0, 255),    # Orange
        (255, 128, 0),    # Sky Blue
    ]
    
    # Vẽ từng bbox hàng với số thứ tự rõ ràng
    for i, bbox in enumerate(rows_bboxes):
        x1, y1, x2, y2 = int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])
        
        # Clamp bbox vào ảnh
        x1 = max(0, x1)
        y1 = max(0, y1)
        x2 = min(w, x2)
        y2 = min(h, y2)
        
        color = colors_rows[i % len(colors_rows)]
        thickness = 3 if i == header_idx else 2
        
        # Vẽ hình chữ nhật
        cv2.rectangle(img_draw, (x1, y1), (x2, y2), color, thickness)
        
        # Vẽ label rõ ràng
        label = f"ROW_{i}"
        if i == header_idx:
            label = f"⭐ HEADER[{i}]"
        
        # Background cho text
        text_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0]
        cv2.rectangle(img_draw, (x1, y1 - text_size[1] - 10), 
                     (x1 + text_size[0] + 10, y1), color, -1)
        
        # Text
        cv2.putText(img_draw, label, (x1 + 5, y1 - 5), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Hiển thị nội dung hàng (grid content)
        if i < len(grid):
            row_text = " | ".join([cell[:20].strip() for cell in grid[i] if cell.strip()])
            if row_text:
                # In nội dung ở giữa hàng
                cv2.putText(img_draw, row_text[:80], (x1 + 5, (y1 + y2) // 2), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
    
    # VẼ CÁC BBOX CỘT (dòng dọc, màu xám)
    col_color = (128, 128, 128)
    for j, bbox in enumerate(cols_bboxes):
        x1, y1, x2, y2 = int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])
        x1 = max(0, x1)
        x2 = min(w, x2)
        
        cv2.line(img_draw, (x1, 0), (x1, h), col_color, 1)
    
    # Lưu ảnh
    if output_path is None:
        timestamp = int(time.time() * 1000) % 100000
        output_path = os.path.join(Config.EXTRACTION_BUCKET, f"tsr_debug_{timestamp}.png")
    else:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # Lưu bằng cv2 (đảm bảo BGR -> file)
    cv2.imwrite(output_path, img_draw)
    return output_path

# --- HELPER: Gọi AI tìm Header (Logic bạn cần) ---
def find_header_index_with_logic(grid_rows):
    """
    Phát hiện Header bằng cách gọi Ollama để xác định semantic keywords.
    
    Logic:
    1. Chỉ kiểm tra 5 dòng đầu tiên của grid
    2. **Ưu tiên dòng KHÔNG có số** (pure text headers)
    3. Nếu không có dòng pure text, kiểm tra dòng có < 3 giá trị số
    4. Gọi Ollama để đếm từ đồng nghĩa trong các dòng còn lại
    5. Lấy dòng có SỐ TỪ ĐỒNG NGHĨA LỚN NHẤT làm header
    """
    import json
    import re
    
    # Chỉ check 5 dòng đầu
    max_check_rows = 5
    sample_rows = []
    sample_rows_with_numbers = []  # Fallback: dòng có < 3 số
    
    for i, row in enumerate(grid_rows[:max_check_rows]):
        if not row: continue
        row_text = " ".join([str(cell).strip() for cell in row if str(cell).strip()])
        
        # Đếm số lượng patterns như "123,456.78", "0.885", "14,040", "P2590167", "114-09-19", etc.
        # Pattern: bất kỳ số nào (kể cả số đơn lẻ như "2", "3", "5" hoặc số ghép như "P2590167")
        numeric_values = re.findall(r'\d+', row_text)
        
        # **NEW LOGIC**: Phân tách 2 loại
        if len(numeric_values) == 0:
            # Dòng KHÔNG có số → ưu tiên (pure text header)
            sample_rows.append({"index": i, "text": row_text})
        elif len(numeric_values) < 3:
            # Dòng có 1-2 số → dự phòng (fallback)
            sample_rows_with_numbers.append({"index": i, "text": row_text})
        else:
            # Dòng có >= 3 số → bỏ qua (đó là dòng dữ liệu)
            pass
    
    # Nếu không có pure text header, dùng fallback
    if not sample_rows and sample_rows_with_numbers:
        sample_rows = sample_rows_with_numbers
    
    if not sample_rows:
        return -1
    
    prompt = f"""
    You are analyzing rows from a table to identify the HEADER row.
    
    For each row below, count how many words/phrases match the semantic meaning of:
    - Product identifier/item number (like "item", "part", "code", "sku", "no", "id")
    - Product description (like "description", "desc", "name", "product", "details")
    - Quantity (like "qty", "quantity", "quant", "volume", "amount ordered")
    - Unit price (like "price", "unit price", "cost", "rate", "unit cost", "price per unit")
    - Extended price/total (like "total", "extended", "amount", "subtotal", "line total")
    
    IMPORTANT: Count synonyms, case variations (uppercase/lowercase), and minor spelling variations.
    For example: "QTY", "Qty", "QUANT", "quantity" all count as the same semantic keyword.
    
    Return JSON with "keyword_count" for each row (0, 1, 2, 3, 4, or 5+).
    
    Rows to analyze:
    {json.dumps(sample_rows, ensure_ascii=False)}
    
    Return format: {{"results": [{{"index": 0, "keyword_count": X}}, ...]}}
    """
    
    try:
        response = ollama.chat(
            model='llama2',
            messages=[{'role': 'user', 'content': prompt}],
            format='json',
            options={'temperature': 0}
        )
        content = response['message']['content']
        
        data = json.loads(content)
        results = data.get('results', [])
        
        # Lấy dòng có keyword_count LỚN NHẤT làm header
        if results:
            best_row = max(results, key=lambda x: x.get('keyword_count', 0))
            header_idx = best_row.get('index')
            keyword_count = best_row.get('keyword_count', 0)
            
            if keyword_count > 0:
                return header_idx
        
        return -1
        
    except Exception as e:
        return -1

def find_header_index_with_ollama(grid_rows):
    """
    Dùng Ollama để xác định dòng nào là Header dựa trên ngữ nghĩa.
    Giúp xử lý trường hợp OCR lỗi hoặc từ khóa lạ.
    """
    # Chỉ lấy tối đa 5 dòng đầu để check
    sample_rows = []
    for i, row in enumerate(grid_rows[:5]):
        # Nối các ô lại thành chuỗi text
        row_text = " | ".join([cell.strip() for cell in row if cell.strip()])
        sample_rows.append(f"ROW_{i}: {row_text}")
    
    text_block = "\n".join(sample_rows)
    
    prompt = f"""
    Analyze these first few rows of a scanned table.
    Identify the Row Index that acts as the **TABLE HEADER**.

    [CRITERIA]:
    1. The Header row defines the columns (e.g., 'Item', 'Desc', 'Qty', 'Price', 'Amount', 'Total').
    2. It usually contains text/labels, NOT specific numbers or dates.
    3. Ignore titles like "Purchase Order" or "Invoice".
    4. If keywords are misspelled (OCR error), use context to guess (e.g., 'Qtv' -> 'Qty').
    5. **KEY RULE**: Header row contains ONLY TEXT/LABELS (no numbers). Data rows contain numbers/quantities/amounts.

    [INPUT ROWS]:
    {text_block}

    [OUTPUT]:
    Return JSON format: {{ "header_index": <integer> }}
    If no header is found, return {{ "header_index": -1 }}
    """

    try:
        response = ollama.chat(
            model='llama2', 
            messages=[{'role': 'user', 'content': prompt}],
            format='json',
            options={'temperature': 0}
        )
        content = response['message']['content']
        
        # Parse JSON
        match = re.search(r'\{\s*"header_index"\s*:\s*(-?\d+)\s*\}', content)
        if match:
            header_idx = int(match.group(1))
            return header_idx
        
        # Fallback parse thường
        data = json.loads(content)
        return data.get("header_index", -1)
        
    except Exception as e:
        print(f"      ⚠️ Header AI check failed: {e}")
        return -1

def map_ocr_to_tsr(table_image, ocr_data, processor, model):
    """
    Map OCR text vào Grid của TSR.
    Kết hợp AI để tìm Header chính xác.
    """
    # 1. Inference TSR (Detect cấu trúc hàng/cột)
    inputs = processor(images=table_image, return_tensors="pt")
    if model.device.type == 'cuda': inputs = inputs.to('cuda')
    
    with torch.no_grad(): outputs = model(**inputs)
    
    target_sizes = torch.tensor([table_image.size[::-1]])
    if model.device.type == 'cuda': target_sizes = target_sizes.to('cuda')
    
    # Threshold thấp (0.6) để bắt được cả các dòng mờ nhạt (như dòng Total)
    results = processor.post_process_object_detection(outputs, threshold=0.6, target_sizes=target_sizes)[0]

    # 2. Tách Rows/Cols
    rows_bboxes = []
    cols_bboxes = []
    id2label = model.config.id2label
    
    for label, box in zip(results['labels'], results['boxes']):
        lbl = id2label[label.item()]
        if lbl == 'table row': rows_bboxes.append(box.tolist())
        elif lbl == 'table column': cols_bboxes.append(box.tolist())
    
    # Sort
    rows_bboxes.sort(key=lambda x: x[1]) # Top -> Bottom
    cols_bboxes.sort(key=lambda x: x[0]) # Left -> Right
    
    # [DEBUG] In ra TSR bbox
    print(f"      [DEBUG] TSR rows_bboxes (sorted):")
    for i, bbox in enumerate(rows_bboxes):
        print(f"        Row_{i}: y_range=[{bbox[1]:.1f}, {bbox[3]:.1f}] (height={bbox[3]-bbox[1]:.1f})")
    
    if not rows_bboxes or not cols_bboxes: 
        print("      ⚠️ TSR failed to detect structure.")
        return []

    # 3. Build Grid (Mapping OCR -> Grid)
    # Tạo ma trận rỗng
    grid = [["" for _ in cols_bboxes] for _ in rows_bboxes]
    
    # Chuẩn bị OCR items với tâm (centroid)
    ocr_items = []
    for i, text in enumerate(ocr_data['text']):
        l, t, w, h = ocr_data['left'][i], ocr_data['top'][i], ocr_data['width'][i], ocr_data['height'][i]
        ocr_items.append({'text': text, 'cx': l + w/2, 'cy': t + h/2})

    # Mapping
    for item in ocr_items:
        # Tìm hàng (Mở rộng biên để bắt chữ nằm sát dòng kẻ, kiểm tra một hàng phía trên nữa)
        r_idx = -1
        for i, r in enumerate(rows_bboxes):
            # Kiểm tra hàng hiện tại và một hàng phía trên
            if r[1] - 5 <= item['cy'] <= r[3] + 5:
                r_idx = i
                break
            # Nếu text nằm giữa hàng i-1 và hàng i, gán vào hàng i
            elif i > 0:
                prev_row = rows_bboxes[i-1]
                if prev_row[3] < item['cy'] < r[1]:
                    # Nằm giữa hai hàng, ưu tiên hàng trên
                    r_idx = i - 1
                    break
        
        # Tìm cột
        c_idx = -1
        for j, c in enumerate(cols_bboxes):
            if c[0] - 5 <= item['cx'] <= c[2] + 5:
                c_idx = j; break
        
        # DEBUG: Log mapping chi tiết
        log_text = item['text'][:50] if len(item['text']) > 50 else item['text']
        if r_idx != -1 and c_idx != -1:
            grid[r_idx][c_idx] += " " + item['text']
        else:
            pass

    # 4. TÌM HEADER (DÙNG LOGIC ĐƠN GIẢN TRƯỚC)
    header_idx = find_header_index_with_logic(grid)
    
    # Fallback: Nếu logic không tìm được, gọi Ollama
    if header_idx == -1:
        print("      ℹ️ Logic không tìm được header, gọi Ollama...")
        header_idx = find_header_index_with_ollama(grid)
    
    # [MỚI] VẼ DEBUG BBOX TỪNG HÀNG
    try:
        draw_tsr_rows_debug(table_image, rows_bboxes, cols_bboxes, grid, header_idx)
    except Exception as e:
        pass
    
    if header_idx != -1 and header_idx < len(grid):
        raw_headers = grid[header_idx]
        # Clean header text (loại bỏ ký tự lạ)
        headers = [h.strip() if h.strip() else f"COL_{i}" for i, h in enumerate(raw_headers)]
        start_row = header_idx + 1
    else:
        # Fallback: Dùng dòng đầu tiên làm header tạm
        headers = [f"COL_{i}" for i in range(len(cols_bboxes))]
        start_row = 0

    # 5. Build Final Rows (Lấy toàn bộ dữ liệu bên dưới)
    final_rows = []
    for i in range(start_row, len(grid)):
        row_vals = grid[i]
        
        # Bỏ qua dòng hoàn toàn trống
        if not any(c.strip() for c in row_vals): continue
        
        row_dict = {}
        for j, val in enumerate(row_vals):
            # Nếu cột này có header thì gán, không thì bỏ qua
            if j < len(headers):
                # Clean text: xoá khoảng trắng thừa
                clean_val = " ".join(val.split())
                row_dict[headers[j]] = clean_val
        
        final_rows.append(row_dict)
            
    return final_rows