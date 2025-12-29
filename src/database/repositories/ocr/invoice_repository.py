import mysql.connector
import json
from src.core.config import Config

class InvoiceRepository:
    def __init__(self):
        # Dùng Config chuẩn từ src/core/config.py
        self.db_config = {
            'host': Config.DB_HOST,
            'user': Config.DB_USER,
            'password': Config.DB_PASS,
            'database': Config.DB_NAME,
            'port': int(Config.DB_PORT) if Config.DB_PORT else 3306,
            'raise_on_warnings': True
        }

    def get_connection(self):
        return mysql.connector.connect(**self.db_config)

    def create_invoice(self, normalized_data):
        if not normalized_data: return None

        metadata = normalized_data.get('metadata', {})
        tables = normalized_data.get('tables', [])
        
        conn = None
        cursor = None
        invoice_id = None

        try:
            conn = self.get_connection()
            if conn.is_connected():
                cursor = conn.cursor()
                
                # 1. INSERT INVOICES
                sql_invoice = """
                    INSERT INTO invoices (po_number, company_name, invoice_date, total_amount, currency)
                    VALUES (%s, %s, %s, %s, %s)
                """
                val_invoice = (
                    metadata.get('po_number'),
                    metadata.get('company_name'),
                    metadata.get('date_normalized'),
                    metadata.get('total_amount_value', 0),
                    metadata.get('currency', 'USD')
                )
                cursor.execute(sql_invoice, val_invoice)
                invoice_id = cursor.lastrowid

                # 2. INSERT ITEMS (Thông minh hơn nhờ AI Mapping)
                # Cần đảm bảo bảng invoice_items của bạn đã có cột raw_data (JSON/TEXT)
                sql_item = """
                    INSERT INTO invoice_items 
                    (invoice_id, item_code, description, uom, quantity, unit_price, extended_price, raw_data)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """
                
                items_to_insert = []
                for table in tables:
                    rows = table.get('rows', [])
                    for row in rows:
                        # === LẤY DỮ LIỆU ĐÃ ĐƯỢC AI CHUẨN HÓA ===
                        
                        # Vì bước 2 đã map về key chuẩn (vd: item_code, description...)
                        # Và Normalizer đã tạo ra _value cho các số
                        # Ta chỉ cần lấy đúng tên chuẩn là xong!
                        
                        item_code = row.get('item_code') or row.get('ITEM') or row.get('NO.') or ''
                        
                        desc = row.get('description') or row.get('DESCRIPTION') or row.get('DESC') or ''
                        
                        uom = row.get('uom') or row.get('UOM') or ''
                        
                        # Lấy số float từ Normalizer (key chuẩn + _value)
                        qty = row.get('quantity_value') or row.get('QTY_value') or 0
                        
                        price = row.get('unit_price_value') or row.get('UNIT PRICE_value') or 0
                        
                        total = row.get('extended_price_value') or row.get('AMOUNT_value') or 0
                        
                        # [SỬA] Ưu tiên lấy dữ liệu gốc chưa bị xóa key (từ service)
                        if '_original_data' in row:
                            raw_data_json = row['_original_data']
                        else:
                            # Fallback nếu không tìm thấy biến ẩn
                            raw_data_json = json.dumps(row, ensure_ascii=False)

                        # Lọc dòng rác (Header lặp lại hoặc Total)
                        is_junk = str(desc).lower() in ['total', 'subtotal', 'tax', 'vat']
                        has_data = any(str(v).strip() for v in row.values())

                        if has_data and not is_junk:
                            items_to_insert.append((
                                invoice_id, item_code, desc, uom, qty, price, total, raw_data_json
                            ))

                if items_to_insert:
                    cursor.executemany(sql_item, items_to_insert)
                    print(f"      📦 [DB] Saved {len(items_to_insert)} items.")

                conn.commit()
                return invoice_id

        except Exception as e:
            print(f"      ❌ [DB Error] {str(e)}")
            if conn: conn.rollback()
            return None
        finally:
            if cursor: cursor.close()
            if conn: conn.close()

invoice_repo = InvoiceRepository()