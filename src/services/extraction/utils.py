import fitz  # PyMuPDF
import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

# Singleton reader để tránh load lại model nhiều lần gây chậm
_rapid_ocr = None

def _get_rapidocr_reader():
    """
    Khởi tạo và trả về instance RapidOCR (Singleton).
    Config: det_limit_side_len=3000 (để đọc ảnh lớn), use_gpu=True (nếu có).
    """
    global _rapid_ocr
    if _rapid_ocr is None:
        # Cấu hình chuẩn từ code cũ của bạn
        _rapid_ocr = RapidOCR(det_limit_side_len=3000, use_gpu=True)
    return _rapid_ocr

def _convert_rapidocr_to_easyocr_format(rapid_results):
    """
    Chuyển đổi kết quả RapidOCR sang format list đơn giản: [(box, text, conf), ...]
    """
    if not rapid_results: 
        return []
    
    # RapidOCR trả về tuple (result, elapse) hoặc list result
    real_results = rapid_results[0] if isinstance(rapid_results, tuple) else rapid_results
    
    if not real_results: 
        return []

    easy_results = []
    for item in real_results:
        # Item format: [box_points, text, confidence]
        if len(item) >= 3:
            box, text, conf = item[0], item[1], float(item[2])
            easy_results.append((box, text, conf))
            
    return easy_results

def pdf_to_images(pdf_path):
    """
    Chuyển PDF sang danh sách ảnh PIL (Mặc định 300 DPI cho OCR tốt nhất).
    """
    try:
        doc = fitz.open(pdf_path)
        images = []
        # Zoom 300 DPI (72 * 4.166 = 300)
        zoom = 300 / 72
        mat = fitz.Matrix(zoom, zoom)
        
        for page in doc:
            pix = page.get_pixmap(matrix=mat, alpha=False)
            # Convert từ Pixmap sang PIL Image
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            images.append(img)
            
        doc.close()
        return images
    except Exception as e:
        print(f"❌ Error converting PDF to images: {e}")
        return []

def run_ocr(image):
    """
    Hàm wrapper OCR cấp cao, trả về định dạng giống Tesseract Dict.
    Output: {'text': [], 'left': [], 'top': [], 'width': [], 'height': [], 'conf': []}
    """
    reader = _get_rapidocr_reader()
    img_np = np.array(image)
    
    # Chạy OCR
    result, _ = reader(img_np)
    
    output = {'text': [], 'left': [], 'top': [], 'width': [], 'height': [], 'conf': []}
    
    if not result: 
        return output

    for item in result:
        # item: [box, text, conf]
        box, text, conf = item[0], item[1], item[2]
        
        # Tính toán bounding box (x, y, w, h) từ 4 điểm
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        x_min = int(min(xs))
        y_min = int(min(ys))
        width = int(max(xs) - x_min)
        height = int(max(ys) - y_min)

        output['text'].append(text)
        output['left'].append(x_min)
        output['top'].append(y_min)
        output['width'].append(width)
        output['height'].append(height)
        output['conf'].append(int(float(conf) * 100))
        
    return output