"""view_db.py — In thống kê hành vi người dùng từ traffic_data.db."""
import os
import sqlite3
from datetime import datetime

DB_PATH = "traffic_data.db"


def main():
    if not os.path.exists(DB_PATH):
        print(f"⚠️  Không tìm thấy {DB_PATH}. Hãy chạy app.py & gửi vài tin nhắn trước.")
        return

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("PRAGMA table_info(user_history)")
    cols = [r[1] for r in c.fetchall()]
    has_msg = "user_message" in cols

    c.execute("SELECT COUNT(*) FROM user_history")
    total = c.fetchone()[0]

    print("=" * 80)
    print(f"📊 TRAFFIC DB — {DB_PATH} ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})")
    print("=" * 80)
    print(f"Tổng số bản ghi: {total}\n")

    if total == 0:
        print("Database trống. Hãy gửi vài tin nhắn qua giao diện chat trước.")
        conn.close()
        return

    # Top 5 tuyến đường được hỏi nhiều nhất
    c.execute("""SELECT start_point, end_point, COUNT(*) cnt
                 FROM user_history
                 WHERE start_point NOT IN ('Unknown','ERROR')
                 GROUP BY start_point, end_point
                 ORDER BY cnt DESC LIMIT 5""")
    top = c.fetchall()
    if top:
        print("🔥 TOP 5 TUYẾN ĐƯỜNG ĐƯỢC HỎI NHIỀU NHẤT")
        print(f"  {'#':<3} {'Từ':<22} → {'Đến':<22}  Lượt")
        print(f"  {'-'*3} {'-'*22}   {'-'*22}  {'-'*5}")
        for i, (s, e, n) in enumerate(top, 1):
            print(f"  {i:<3} {(s or '')[:22]:<22} → {(e or '')[:22]:<22}  {n}")
        print()

    # 20 bản ghi mới nhất
    c.execute("SELECT * FROM user_history ORDER BY id DESC LIMIT 20")
    rows = c.fetchall()

    print("🕒 20 BẢN GHI GẦN NHẤT")
    print(f"  {'ID':<5}{'User':<12}{'Câu hỏi':<35}{'Từ':<20}{'Đến':<20}{'Thời gian'}")
    print("  " + "-" * 120)
    for row in rows:
        if has_msg:
            id_, uid, umsg, s, e, _path, ts = row
        else:
            id_, uid, s, e, _path, ts = row
            umsg = "(no col)"
        umsg = (umsg or "")[:33]
        s = (s or "")[:18]; e = (e or "")[:18]
        ts = (ts or "")[:19]
        print(f"  {id_:<5}{uid[:10]:<12}{umsg:<35}{s:<20}{e:<20}{ts}")

    conn.close()
    print()


if __name__ == "__main__":
    main()
