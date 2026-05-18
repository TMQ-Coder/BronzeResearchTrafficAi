"""
main.py — Bộ điều phối lộ trình giao thông
Đọc CamResult.txt + GpsResult.txt + location.txt → tính lộ trình tối ưu
giữa MỌI cặp tuyến đường, lưu vào Answer.txt (cho LLM) và routes.json (cho web).
"""

import os
import json
import networkx as nx

# ============================================================
# CẤU HÌNH
# ============================================================

ALPHA_CAM = 0.6   # trọng số mật độ camera
BETA_GPS  = 0.4   # trọng số tốc độ GPS

# Bản đồ mã -> tên đường, dùng làm fallback nếu thiếu file location.txt
DEFAULT_LOCATION_MAP = {
    "A": "Trần Duy Hưng",
    "B": "Nguyễn Chí Thanh",
    "C": "Đường Láng",
    "D": "Lê Văn Lương",
    "E": "Khuất Duy Tiến",
    "F": "Phạm Hùng",
    "G": "Cầu Giấy",
    "H": "Xuân Thủy",
    "I": "Hoàng Quốc Việt",
}

# Sơ đồ mạng lưới (đồ thị vô hướng) — phản ánh giao thông thực tế
EDGES = [
    ("A", "B"),  # Trần Duy Hưng – Nguyễn Chí Thanh
    ("A", "E"),  # Trần Duy Hưng – Khuất Duy Tiến (Vành đai 3)
    ("A", "F"),  # Trần Duy Hưng – Phạm Hùng
    ("B", "C"),  # Nguyễn Chí Thanh – Đường Láng
    ("B", "G"),  # Nguyễn Chí Thanh – Cầu Giấy
    ("C", "D"),  # Đường Láng – Lê Văn Lương (Ngã Tư Sở)
    ("D", "E"),  # Lê Văn Lương – Khuất Duy Tiến
    ("E", "F"),  # Khuất Duy Tiến – Phạm Hùng (Vành đai 3)
    ("F", "H"),  # Phạm Hùng – Xuân Thủy (Mai Dịch)
    ("G", "H"),  # Cầu Giấy – Xuân Thủy
    ("G", "I"),  # Cầu Giấy – Hoàng Quốc Việt
    ("H", "I"),  # Xuân Thủy – Hoàng Quốc Việt
]

ANSWER_TXT  = "Answer.txt"
ROUTES_JSON = "routes.json"
CAM_FILE    = "CamResult.txt"
GPS_FILE    = "GpsResult.txt"
LOC_FILE    = "location.txt"


def read_kv_file(path):
    """Đọc file KEY | VALUE; tự nhận biết number/string. Bỏ qua header text."""
    data = {}
    if not os.path.exists(path):
        return data
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or "|" not in line:
                continue
            key, val = line.split("|", 1)
            key = key.strip().upper()
            val = val.strip()
            # Bỏ qua dòng có header chữ
            if not key or len(key) > 20:
                continue
            try:
                data[key] = float(val)
            except ValueError:
                data[key] = val
    return data


def congestion_label(cost):
    if cost < 25:  return "Thông thoáng"
    if cost < 45:  return "Vừa phải"
    if cost < 65:  return "Đông"
    return "Tắc nặng"


def solve_traffic_system():
    cam = read_kv_file(CAM_FILE)
    gps = read_kv_file(GPS_FILE)
    loc_map_raw = read_kv_file(LOC_FILE)

    # Chỉ giữ string trong location, number trong cam/gps
    loc_map = {k: v for k, v in loc_map_raw.items() if isinstance(v, str)}
    if not loc_map:
        loc_map = DEFAULT_LOCATION_MAP
    cam = {k: float(v) for k, v in cam.items() if isinstance(v, (int, float))}
    gps = {k: float(v) for k, v in gps.items() if isinstance(v, (int, float))}

    if not cam or not gps:
        print("⚠️  Thiếu CamResult.txt hoặc GpsResult.txt. Hãy chạy FromCamera.py trước.")
        return False

    expected = sorted(DEFAULT_LOCATION_MAP.keys())
    missing = [n for n in expected if n not in cam or n not in gps]
    if missing:
        print(f"⚠️  Cảnh báo: thiếu node {missing} trong dữ liệu cam/gps; cạnh liên quan sẽ có trọng số 999.")

    G = nx.Graph()
    for u, v in EDGES:
        if u in cam and v in cam and u in gps and v in gps:
            weight = ALPHA_CAM * (cam[u] + cam[v]) / 2 + BETA_GPS * (gps[u] + gps[v]) / 2
        else:
            weight = 999.0
        G.add_edge(u, v, weight=round(weight, 2))

    nodes = sorted(G.nodes())
    all_routes = {}

    with open(ANSWER_TXT, "w", encoding="utf-8") as f:
        f.write("=== BẢN ĐỒ ĐIỀU PHỐI GIAO THÔNG TOÀN DIỆN — KHU VỰC CẦU GIẤY, HÀ NỘI ===\n")
        f.write(f"{'XUẤT PHÁT':<22} | {'ĐÍCH ĐẾN':<22} | "
                f"{'LỘ TRÌNH TỐI ƯU':<70} | {'ĐỘ TẮC':>8} | TÌNH TRẠNG\n")
        f.write("-" * 145 + "\n")

        for s in nodes:
            for e in nodes:
                if s == e:
                    continue
                try:
                    path = nx.shortest_path(G, s, e, weight="weight")
                    cost = nx.shortest_path_length(G, s, e, weight="weight")
                except nx.NetworkXNoPath:
                    continue

                s_name = loc_map.get(s, s)
                e_name = loc_map.get(e, e)
                route_str = " → ".join(loc_map.get(n, n) for n in path)
                status = congestion_label(cost)

                f.write(f"{s_name:<22} | {e_name:<22} | {route_str:<70} | "
                        f"{cost:>8.2f} | {status}\n")

                all_routes[f"{s}->{e}"] = {
                    "from_code": s, "to_code": e,
                    "from_name": s_name, "to_name": e_name,
                    "path_codes": path,
                    "path_names": [loc_map.get(n, n) for n in path],
                    "cost": round(cost, 2),
                    "status": status,
                }
            f.write("-" * 145 + "\n")

    payload = {
        "region": "Cầu Giấy, Hà Nội",
        "alpha_cam": ALPHA_CAM,
        "beta_gps": BETA_GPS,
        "nodes": [{"code": n, "name": loc_map.get(n, n),
                   "cam": cam.get(n), "gps": gps.get(n)} for n in nodes],
        "edges": [{"u": u, "v": v, "weight": G[u][v]["weight"]}
                  for u, v in G.edges()],
        "routes": all_routes,
    }
    with open(ROUTES_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"✅ Đã ghi: {ANSWER_TXT}  ({len(all_routes)} cặp lộ trình)")
    print(f"✅ Đã ghi: {ROUTES_JSON} (dùng cho web dashboard)")
    return True


if __name__ == "__main__":
    solve_traffic_system()
