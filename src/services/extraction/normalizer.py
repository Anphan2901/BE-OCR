import re
import dateparser
from datetime import datetime

class DataNormalizer:
    @staticmethod
    def to_float(value):
        """
        Chuyển đổi chuỗi tiền tệ bất kỳ thành float.
        VD: "312,570.37" -> 312570.37
            "$ 1,200.00" -> 1200.0
            "Tax: 0" -> 0.0
        """
        if isinstance(value, (int, float)):
            return float(value)
        
        if not value or not isinstance(value, str):
            return 0.0
        
        # 1. Xử lý sơ bộ: Xóa ký tự tiền tệ, khoảng trắng thừa
        # Giữ lại: số (0-9), dấu chấm (.), dấu trừ (-)
        # Loại bỏ: dấu phẩy (,) vì trong chuẩn US nó là dấu ngắt hàng nghìn
        clean_str = value.replace(',', '').replace(' ', '').replace('$', '').replace('USD', '')
        
        # 2. Dùng Regex để bắt con số hợp lệ cuối cùng trong chuỗi
        # (Phòng trường hợp chuỗi là "Total: 500.00")
        match = re.search(r'[-+]?\d*\.?\d+', clean_str)
        if match:
            try:
                return float(match.group())
            except:
                return 0.0
        return 0.0

    @staticmethod
    def to_iso_date(date_str):
        """
        Chuyển đổi ngày tháng tạp nham về chuẩn ISO 8601 (YYYY-MM-DD).
        VD: "Sep 22, 2025" -> "2025-09-22"
            "22/09/2025" -> "2025-09-22"
        """
        if not date_str or not isinstance(date_str, str):
            return None
        
        # Loại bỏ các từ rác phổ biến trong OCR ngày tháng
        clean_str = date_str.replace('Date:', '').replace('Dated:', '').strip()
        
        try:
            # dateparser tự động nhận diện format
            dt = dateparser.parse(clean_str, settings={'DATE_ORDER': 'MDY', 'STRICT_PARSING': False})
            if dt:
                return dt.strftime('%Y-%m-%d')
        except:
            pass
        
        # Nếu không parse được thì trả về None hoặc chuỗi gốc (tùy nhu cầu, ở đây để None cho sạch DB)
        return None

    @staticmethod
    def normalize_data(data):
        """
        Hàm chính: Nhận vào JSON thô -> Trả về JSON sạch.
        """
        if not data: return {}
        
        # --- 1. Chuẩn hóa Metadata ---
        metadata = data.get('metadata', {})
        if metadata:
            # Chuẩn hóa Date
            if 'date' in metadata:
                metadata['date_normalized'] = DataNormalizer.to_iso_date(metadata['date'])
            
            # Chuẩn hóa Total Amount (Tạo field mới có hậu tố _value để lưu số)
            if 'total_amount' in metadata:
                metadata['total_amount_value'] = DataNormalizer.to_float(metadata['total_amount'])

        # --- 2. Chuẩn hóa Tables ---
        tables = data.get('tables', [])
        for table in tables:
            rows = table.get('rows', [])
            normalized_rows = []
            
            # Tự động phát hiện các cột cần ép kiểu số
            # Dựa vào tên header (headers)
            headers = table.get('headers', [])
            numeric_fields = []
            for h in headers:
                h_lower = h.lower()
                if any(x in h_lower for x in ['qty', 'quantity', 'price', 'amount', 'total', 'tax', 'cost', 'rate']):
                    numeric_fields.append(h)

            for row in rows:
                new_row = row.copy()
                for k, v in row.items():
                    # Nếu cột nằm trong danh sách số -> ép kiểu
                    if k in numeric_fields:
                        new_row[f"{k}_value"] = DataNormalizer.to_float(v) # Tạo field mới _value
                        # Hoặc ghi đè luôn nếu bạn muốn: new_row[k] = DataNormalizer.to_float(v)
                
                normalized_rows.append(new_row)
            
            table['rows'] = normalized_rows

        return data

normalizer = DataNormalizer()