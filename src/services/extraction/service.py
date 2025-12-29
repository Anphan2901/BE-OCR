import os
import cv2
import numpy as np
import fitz  # PyMuPDF
from PIL import Image
from src.engines.extraction.engine import extraction_engine
from src.services.extraction.utils import run_ocr
from src.services.extraction.tsr_mapper import map_ocr_to_tsr
import json
# Import các hàm logic từ handler
from src.services.extraction.llm_handler import (
    clean_table_with_llama, 
    extract_with_llama, 
    extract_total_from_bottom,
    calculate_total_from_table,
    fix_merged_cells_with_llm,
    map_headers_to_schema
)
# Import Normalizer & Repo
from src.services.extraction.normalizer import normalizer
from src.database.repositories.ocr.invoice_repository import invoice_repo

class ExtractionService:
    def process_pdf(self, pdf_path):
        extraction_engine.initialize()
        
        # 1. PDF -> Image (Zoom 300 DPI)
        print("🔄 Converting PDF to Image (300 DPI)...")
        pdf_doc = fitz.open(pdf_path)
        images = []
        zoom = 300 / 72.0
        mat = fitz.Matrix(zoom, zoom)
        
        for page in pdf_doc:
            pix = page.get_pixmap(matrix=mat, alpha=False)
            images.append(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
        pdf_doc.close()

        if not images: return {"error": "PDF conversion failed"}
        
        if len(images) > 1:
            print(f"⚠️ PDF có {len(images)} trang, chỉ trích xuất trang 1")

        final_result = {}

        # 2. Xử lý CHỈ TRANG ĐẦU TIÊN
        for i, img_pil in enumerate(images[:1]): 
            page_key = f"page_{i+1}"
            print(f"📄 Processing {page_key}...")
            
            w_img, h_img = img_pil.size
            
            # --- A. FULL PAGE OCR ---
            print("      🔍 Running Full Page OCR...")
            full_ocr = run_ocr(img_pil)
            full_text = " ".join(full_ocr['text'])
            
            # Metadata
            normal_fields = ['company_name', 'po_number', 'date', 'ship_to', 'currency']
            print("      🤖 Trích xuất metadata bằng Ollama/Llama2...")
            metadata = extract_with_llama(full_text, normal_fields)
            
            # Fallback Total
            bottom_total = extract_total_from_bottom(full_text)
            if bottom_total:
                metadata['total_amount'] = bottom_total
                print(f"      ✅ Total from bottom OCR: {bottom_total}")

            # --- B. TABLE DETECTION ---
            tables_data = []
            yolo = extraction_engine.table_model
            
            if yolo:
                print("      🔍 Detecting Tables...")
                img_arr = np.array(img_pil)
                results = yolo(img_arr, conf=0.5, verbose=False)
                
                table_boxes = []
                for r in results:
                    for box, conf in zip(r.boxes.xyxy, r.boxes.conf):
                        table_boxes.append(list(map(int, box)))
                table_boxes.sort(key=lambda b: b[1])

                for idx, (x1, y1, x2, y2) in enumerate(table_boxes):
                    pad_x = 50; pad_top = 50; pad_bottom = 50
                    x1_p = max(0, x1 - pad_x); y1_p = max(0, y1 - pad_top)
                    x2_p = min(w_img, x2 + pad_x); y2_p = min(h_img, y2 + pad_bottom)
                    
                    table_crop = img_pil.crop((x1_p, y1_p, x2_p, y2_p))
                    crop_ocr = run_ocr(table_crop)
                    
                    # TSR Map
                    raw_rows = map_ocr_to_tsr(
                        table_crop, crop_ocr,
                        extraction_engine.tsr_processor,
                        extraction_engine.tsr_model
                    )

                    # Clean Table
                    cleaned_rows = clean_table_with_llama([], raw_rows)
                    headers = list(cleaned_rows[0].keys()) if cleaned_rows else []

                    # Fix Merged Cells
                    if cleaned_rows and headers:
                        cleaned_rows = fix_merged_cells_with_llm(cleaned_rows, headers)

                    tables_data.append({
                        "bbox": [x1, y1, x2, y2],
                        "headers": headers,
                        "rows": cleaned_rows
                    })

            # --- C. SELECT MAIN TABLE ---
            if tables_data:
                print("      🔍 Selecting main table from all detected tables...")
                main_table = max(tables_data, key=lambda t: (t['bbox'][2] - t['bbox'][0]) * (t['bbox'][3] - t['bbox'][1]))
                tables_data = [main_table]

            # [MỚI] --- AI SEMANTIC MAPPING (CLEAN VERSION) ---
                print("      🧠 AI Mapping Headers (Auto-Detect Columns)...")
                for table in tables_data:
                    headers = table.get('headers', [])
                    
                    # 1. Hỏi AI: "Cột này nghĩa là gì?"
                    mapping_dict = map_headers_to_schema(headers)
                    print(f"      🗺️ AI Mapped: {mapping_dict}")
                    
                    new_rows = []
                    new_headers = set()

                    for row in table['rows']:
                        clean_row = row.copy()
                        
                        # --- QUAN TRỌNG: Lưu dữ liệu gốc vào biến ẩn ĐỂ KHÔNG MẤT DỮ LIỆU ---
                        # Repository sẽ dùng biến này để lưu vào cột raw_data trong DB
                        clean_row['_original_data'] = json.dumps(row, ensure_ascii=False)

                        for original_header, standard_key in mapping_dict.items():
                            if original_header in clean_row:
                                # A. Chuyển sang key chuẩn (VD: 'QTY.' -> 'quantity')
                                clean_row[standard_key] = clean_row[original_header]
                                
                                # B. XÓA KEY CŨ ĐỂ KHÔNG BỊ DOUBLE
                                if original_header != standard_key:
                                    del clean_row[original_header]
                        
                        new_rows.append(clean_row)
                        
                        # Chỉ lấy các key hiển thị (bỏ qua _original_data)
                        new_headers.update([k for k in clean_row.keys() if not k.startswith('_')])
                    
                    table['rows'] = new_rows
                    table['headers'] = list(new_headers)

            # --- D. RE-CALCULATE TOTAL FROM TABLE ---
            if not metadata.get('total_amount') and tables_data:
                calc_total = calculate_total_from_table(tables_data)
                if calc_total:
                    metadata['total_amount'] = calc_total

            # --- E. NORMALIZATION (TRANSFORM) ---
            print("      🧹 Normalizing data types (Transform)...")
            raw_result = {"metadata": metadata, "tables": tables_data}
            
            # Normalizer giờ sẽ thấy các key chuẩn như 'quantity', 'unit_price'
            # và tự động tạo ra 'quantity_value', 'unit_price_value' (dạng số float)
            normalized_data = normalizer.normalize_data(raw_result)

            # --- F. SAVE TO DATABASE (LOAD) ---
            print("      💾 Saving to MySQL (flask_db)...")
            
            # Bây giờ biến normalized_data ĐÃ TỒN TẠI để dùng ở đây
            saved_id = invoice_repo.create_invoice(normalized_data)
            
            if saved_id:
                normalized_data['database_id'] = saved_id
                normalized_data['status'] = 'saved'
                print(f"      ✅ Success! Data committed with ID: {saved_id}")
            else:
                normalized_data['status'] = 'processed_only'
                print("      ⚠️ Warning: Data processed but NOT saved to DB.")

            for table in normalized_data.get('tables', []):
                for row in table.get('rows', []):
                    if '_original_data' in row:
                        del row['_original_data']
            
            # Gán kết quả cuối cùng
            final_result[page_key] = normalized_data

        return final_result

extraction_service = ExtractionService()