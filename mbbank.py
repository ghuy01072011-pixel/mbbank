import json
import sys
import argparse
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from curl_cffi import requests

# CẤU HÌNH THÔNG TIN HARDCODE (Từ file log cung cấp)
MB_AUTHORIZATION = "Basic RU1CUkVUQUlMV0VCOlNEMjM0ZGZnMzQlI0BGR0AzNHNmc2RmNDU4NDNm"
MB_ACCOUNT_NO = "101072011"
MB_SESSION_ID = "9064a6ac-6b45-4506-b43a-ff9b33d0bf49"
MB_DEVICE_ID = "i5flbdjg-mbib-0000-0000-2026121118005167"
MB_USER_ID = "0933817010"
MB_DATA_ENC = "rpjD6rw1CSoUUKIRXphUEmt0wqew3rD8QjVQQFFO+zv8uB8tdlIx+HlCxhBYQycnlclG9rFAgrCObVjgAEAAU/KGyxWTAOTooNlqAzzjj3YZISq1sB108uA+TE4DMrz7nZmIGjU5tJxt2TUw0JKupJHG34s5jbAjYTIZf8SDxx66bmVNroHdUDBNte5wAFLI3rpTyjcxw3mLxY4Ed4hN8JT6WcEcim8TM298XFi5zHtotCWdw6x8V6yxdWKIdthD1u/y7KGg4//0r3qrlCFc3YDWAJbVlIQsSFdoDDm8z+6/82lH+OEOE+8A0xRJs1NZwKrO7XIfaD1x/vi8EDajQLQkxKvzINSe5LtPX5jN/Qn78bKiNk5AEeRI+CrXxgR7w8q/vFjtpl8xkpLWqmMixUy5giqi21YwKYHFfZ4b3SbAVEvJ7LqigDt0PepBWThN"

API_URL = 'https://online.mbbank.com.vn/api/retail-transactionms/transactionms/get-account-transaction-history'

def generate_ref_no() -> str:
    """Tạo RefNo theo format của MB Bank: userId-timestamp-random"""
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    random_num = random.randint(10000, 99999)
    return f"{MB_USER_ID}-{timestamp}-{random_num}"

def get_transactions(limit: int = 3) -> dict:
    # 1. Xử lý thời gian (Múi giờ Asia/Ho_Chi_Minh)
    tz = ZoneInfo("Asia/Ho_Chi_Minh")
    now = datetime.now(tz)
    yesterday = now - timedelta(days=1)
    
    to_date = now.strftime("%d/%m/%Y")
    from_date = yesterday.strftime("%d/%m/%Y")

    # 2. Chuẩn bị Payload và Headers
    ref_no = generate_ref_no()
    
    headers = {
        "Authorization": MB_AUTHORIZATION,
        "app": "MB_WEB",
        "RefNo": ref_no,
        "Content-Type": "application/json; charset=utf-8",
        "deviceId": MB_DEVICE_ID,
        "X-Request-Id": ref_no,
        "Accept": "application/json, text/plain, */*",
        # Thêm User-Agent, Origin, Referer để vượt WAF
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Origin": "https://online.mbbank.com.vn",
        "Referer": "https://online.mbbank.com.vn/"
    }

    payload = {
        "accountNo": MB_ACCOUNT_NO,
        "fromDate": from_date,
        "toDate": to_date,
        "sessionId": MB_SESSION_ID,
        "refNo": ref_no,
        "deviceIdCommon": MB_DEVICE_ID
    }

    try:
        # 3. Gọi API (Sử dụng curl_cffi để giả lập TLS Fingerprint của Chrome)
        # impersonate="chrome110" giúp vượt qua Akamai WAF của MB Bank
        response = requests.post(
            API_URL, 
            headers=headers, 
            json=payload, 
            impersonate="chrome110", 
            timeout=30
        )
        
        response.raise_for_status() # Bắt lỗi HTTP (4xx, 5xx)
        api_response = response.json()

    except Exception as e:
        return {
            "success": False,
            "message": f"Lỗi kết nối API: {str(e)}"
        }

    # 4. Kiểm tra kết quả từ MB Bank
    if not api_response.get("result", {}).get("ok"):
        msg = api_response.get("result", {}).get("message", "Unknown error")
        code = api_response.get("result", {}).get("responseCode", "N/A")
        return {
            "success": False,
            "message": f"MB Bank API Error: [{code}] {msg}. (Có thể Session ID đã hết hạn)"
        }

    transactions = api_response.get("transactionHistoryList", [])

    # 5. Sắp xếp giao dịch mới nhất lên đầu
    def parse_date(date_str):
        try:
            return datetime.strptime(date_str, "%d/%m/%Y %H:%M:%S")
        except:
            return datetime.min

    transactions.sort(key=lambda x: parse_date(x.get("transactionDate", "")), reverse=True)

    # 6. Giới hạn số lượng (limit)
    transactions = transactions[:limit]

    # 7. Map lại dữ liệu theo cấu trúc yêu cầu
    formatted_transactions = []
    for tx in transactions:
        formatted_transactions.append({
            "transactionDate": tx.get("transactionDate", ""),
            "postingDate": tx.get("postingDate", ""),
            "creditAmount": tx.get("creditAmount", "0"),
            "debitAmount": tx.get("debitAmount", "0"),
            "description": tx.get("description", ""),
            "addDescription": tx.get("addDescription", ""),
            "availableBalance": tx.get("availableBalance", "0"),
            "refNo": tx.get("refNo", ""),
            "benAccountName": tx.get("benAccountName", ""),
            "benAccountNo": tx.get("benAccountNo", ""),
            "bankName": tx.get("bankName", ""),
            "transactionType": tx.get("transactionType", "")
        })

    # 8. Trả về kết quả (Bao gồm cả thông tin đăng nhập theo yêu cầu)
    return {
        "success": True,
        "account": MB_ACCOUNT_NO,
        "count": len(formatted_transactions),
        "transactions": formatted_transactions,
        
        # WARNING: Lưu thông tin xác thực vào response theo yêu cầu của bạn
        "auth_debug_info": {
            "authorization": MB_AUTHORIZATION,
            "session_id": MB_SESSION_ID,
            "device_id": MB_DEVICE_ID,
            "user_id": MB_USER_ID
        }
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lấy lịch sử giao dịch MB Bank")
    parser.add_argument("--action", type=str, default="transactions", help="Hành động (mặc định: transactions)")
    parser.add_argument("--limit", type=int, default=3, help="Số lượng giao dịch muốn lấy (mặc định: 3)")
    
    args = parser.parse_args()

    if args.action != "transactions":
        print(json.dumps({"success": False, "message": "Action không hợp lệ. Sử dụng --action transactions"}, ensure_ascii=False, indent=4))
        sys.exit(1)

    if args.limit <= 0:
        args.limit = 3

    # Chạy và in kết quả ra màn hình dưới dạng JSON
    result = get_transactions(limit=args.limit)
    print(json.dumps(result, ensure_ascii=False, indent=4))