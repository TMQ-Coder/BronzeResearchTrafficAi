"""
app.py — Backend Flask cho Trợ lý Giao thông AI.
Điểm cải tiến so với phiên bản trước:
  • API key đọc từ biến môi trường GROQ_API_KEY (vẫn fallback sang giá trị hardcoded
    nếu chưa cấu hình, để dev nhanh)
  • Endpoint /routes  — trả routes.json cho front-end
  • Endpoint /stats   — trả thống kê tổng hợp từ DB (top tuyến đường được hỏi)
  • Endpoint /history — xem 20 bản ghi gần nhất
  • Endpoint /health  — kiểm tra alive
  • Lưu DB ổn định, parse LLM chống lỗi (regex linh hoạt + fallback theo user_msg)
"""

import os
import re
import json
import sqlite3
import unicodedata
from datetime import datetime

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from groq import Groq

# ============================================================
# KHỞI TẠO
# ============================================================

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY environment variable is required")
client = Groq(api_key=GROQ_API_KEY)
GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.1-8b-instant")

DB_PATH      = os.environ.get("DB_PATH", "traffic_data.db")
ANSWER_FILE  = "Answer.txt"
ROUTES_FILE  = "routes.json"


KNOWN_LOCATIONS = [
    "Trần Duy Hưng", "Nguyễn Chí Thanh", "Đường Láng", "Lê Văn Lương",
    "Khuất Duy Tiến", "Phạm Hùng", "Cầu Giấy", "Xuân Thủy", "Hoàng Quốc Việt",
]


# ============================================================
# DATABASE
# ============================================================

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS user_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT,
        user_message TEXT,
        start_point TEXT,
        end_point TEXT,
        suggested_path TEXT,
        timestamp DATETIME
    )""")
    c.execute("PRAGMA table_info(user_history)")
    cols = [r[1] for r in c.fetchall()]
    if "user_message" not in cols:
        try:
            c.execute("ALTER TABLE user_history ADD COLUMN user_message TEXT")
        except Exception:
            pass
    conn.commit()
    conn.close()
    print(f"✅ Database sẵn sàng: {os.path.abspath(DB_PATH)}")


def save_history(user_id, user_msg, start, end, path):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""INSERT INTO user_history
            (user_id, user_message, start_point, end_point, suggested_path, timestamp)
            VALUES (?,?,?,?,?,?)""",
                  (user_id, user_msg, start, end, path, datetime.now()))
        conn.commit()
        last_id = c.lastrowid
        conn.close()
        print(f"  💾 DB id={last_id}: '{(user_msg or '')[:40]}' | {start} → {end}")
        return True
    except Exception as e:
        print(f"  ❌ DB error: {e}")
        return False


init_db()


# ============================================================
# ĐỌC NGỮ CẢNH GIAO THÔNG
# ============================================================

def get_traffic_context():
    """Ưu tiên đọc Answer.txt; nếu không có thì sinh từ routes.json."""
    if os.path.exists(ANSWER_FILE):
        try:
            with open(ANSWER_FILE, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            return f"Lỗi đọc dữ liệu: {e}"
    if os.path.exists(ROUTES_FILE):
        try:
            with open(ROUTES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            lines = ["=== BẢN ĐỒ ĐIỀU PHỐI (từ routes.json) ==="]
            for r in data.get("routes", {}).values():
                lines.append(
                    f"{r['from_name']} → {r['to_name']} | "
                    f"{' → '.join(r['path_names'])} | cost={r['cost']} ({r['status']})"
                )
            return "\n".join(lines)
        except Exception as e:
            return f"Lỗi đọc routes.json: {e}"
    return "Không có dữ liệu giao thông."


# ============================================================
# PARSE ĐẦU RA LLM (CHỐNG LỖI)
# ============================================================

def normalize(text):
    text = unicodedata.normalize("NFD", text or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text.lower().strip()


def extract_locations_from_text(text):
    if not text:
        return None, None
    norm = normalize(text)
    found = []
    for loc in KNOWN_LOCATIONS:
        for cand in (loc, loc.replace("Đường ", "")):
            idx = norm.find(normalize(cand))
            if idx != -1:
                found.append((idx, loc))
                break
    seen, ordered = set(), []
    for _, loc in sorted(found):
        if loc not in seen:
            seen.add(loc)
            ordered.append(loc)
    if len(ordered) >= 2:
        return ordered[0], ordered[1]
    if len(ordered) == 1:
        return ordered[0], None
    return None, None


def parse_ai_response(full_response, user_msg):
    start_pt = end_pt = None
    final_reply = ""

    s = re.search(r"\**\s*START\s*\**\s*[:\-]\s*(.+)", full_response, re.IGNORECASE)
    e = re.search(r"\**\s*END\s*\**\s*[:\-]\s*(.+)",   full_response, re.IGNORECASE)
    r = re.search(r"\**\s*REPLY\s*\**\s*[:\-]\s*([\s\S]+)", full_response, re.IGNORECASE)
    if s: start_pt   = s.group(1).split("\n")[0].strip().strip("*").strip()
    if e: end_pt     = e.group(1).split("\n")[0].strip().strip("*").strip()
    if r: final_reply = r.group(1).strip().strip("*").strip()

    # Fallback: trích từ câu của user
    if (not start_pt or start_pt.lower() in ("unknown", "")
            or not end_pt or end_pt.lower() in ("unknown", "")):
        fb_s, fb_e = extract_locations_from_text(user_msg)
        if not start_pt or start_pt.lower() in ("unknown", ""):
            start_pt = fb_s or "Unknown"
        if not end_pt or end_pt.lower() in ("unknown", ""):
            end_pt = fb_e or "Unknown"

    if not final_reply:
        cleaned = []
        for line in full_response.split("\n"):
            if re.match(r"\**\s*(START|END)\s*\**\s*[:\-]", line, re.IGNORECASE):
                continue
            cleaned.append(line)
        final_reply = "\n".join(cleaned).strip()

    return start_pt, end_pt, final_reply


# ============================================================
# ROUTES
# ============================================================

@app.route("/")
def index():
    """Phục vụ index.html nếu mở localhost:5000 trực tiếp."""
    if os.path.exists("index.html"):
        return send_from_directory(".", "index.html")
    return jsonify({"status": "ok", "message": "Backend running. Open index.html."})


@app.route("/health")
def health():
    return jsonify({"status": "ok", "model": GROQ_MODEL,
                    "db": os.path.abspath(DB_PATH)})


@app.route("/routes")
def routes_json():
    """Trả dữ liệu lộ trình cho front-end vẽ bản đồ."""
    if os.path.exists(ROUTES_FILE):
        with open(ROUTES_FILE, "r", encoding="utf-8") as f:
            return jsonify(json.load(f))
    return jsonify({"error": "routes.json chưa tồn tại. Hãy chạy main.py trước."}), 404


@app.route("/stats")
def stats():
    """Thống kê tổng hợp: top tuyến hỏi, tổng truy vấn, theo ngày."""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM user_history")
        total = c.fetchone()[0]
        c.execute("""SELECT start_point, end_point, COUNT(*) AS cnt
                     FROM user_history
                     WHERE start_point != 'Unknown' AND start_point != 'ERROR'
                     GROUP BY start_point, end_point
                     ORDER BY cnt DESC LIMIT 5""")
        top = [{"from": r[0], "to": r[1], "count": r[2]} for r in c.fetchall()]
        c.execute("""SELECT DATE(timestamp) d, COUNT(*) c
                     FROM user_history GROUP BY d ORDER BY d DESC LIMIT 7""")
        by_day = [{"date": r[0], "count": r[1]} for r in c.fetchall()]
        conn.close()
        return jsonify({"total": total, "top_routes": top, "by_day": by_day})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/history")
def history():
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""SELECT id,user_id,user_message,start_point,end_point,
                            suggested_path,timestamp
                     FROM user_history ORDER BY id DESC LIMIT 20""")
        rows = c.fetchall()
        conn.close()
        return jsonify([{
            "id": r[0], "user_id": r[1], "user_message": r[2],
            "start": r[3], "end": r[4],
            "suggested_path": r[5], "timestamp": r[6],
        } for r in rows])
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/chat", methods=["POST"])
def chat():
    user_msg, user_id = "", "guest_user"
    try:
        data = request.json or {}
        user_msg = data.get("message", "")
        user_id  = data.get("user_id", "guest_user")

        traffic_context = get_traffic_context()

        prompt = f"""Bạn là Trợ lý Giao thông AI cho khu vực Cầu Giấy, Hà Nội.
Dưới đây là bảng lộ trình tối ưu đã được tính sẵn giữa mọi cặp tuyến đường:

{traffic_context}

Yêu cầu người dùng: "{user_msg}"

NHIỆM VỤ:
1. Xác định ĐIỂM ĐẦU và ĐIỂM CUỐI người dùng muốn đi (chỉ chọn trong: {', '.join(KNOWN_LOCATIONS)}).
2. Tra bảng tìm dòng tương ứng và trích lộ trình + cost (độ tắc).
3. Tư vấn ngắn gọn, thân thiện bằng tiếng Việt; nhắc tình trạng tắc/thông thoáng.

ĐỊNH DẠNG (BẮT BUỘC, không thêm dấu **):
START: <Tên đường điểm đi>
END: <Tên đường điểm đến>
REPLY: <Nội dung tư vấn>"""

        completion = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model=GROQ_MODEL,
            temperature=0.5,
        )
        full_response = completion.choices[0].message.content or ""
        start_pt, end_pt, final_reply = parse_ai_response(full_response, user_msg)

        save_history(user_id, user_msg, start_pt, end_pt, final_reply[:300])

        if not final_reply:
            final_reply = full_response.strip() or \
                "Mình chưa hiểu rõ điểm đi/đến, bạn nói rõ hơn giúp mình nhé!"

        return jsonify({
            "reply": final_reply,
            "start": start_pt,
            "end": end_pt,
        })

    except Exception as e:
        print(f"❌ /chat error: {e}")
        try:
            save_history(user_id, user_msg, "ERROR", "ERROR", f"Exception: {str(e)[:200]}")
        except Exception:
            pass
        return jsonify({"reply": "⚠️ Hệ thống đang bận, vui lòng thử lại sau!"}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
