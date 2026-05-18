"""
FromCamera.py — Phân tích lưu lượng giao thông từ 9 video camera.
Nâng cấp:
  • Đường dẫn portable (không hardcode C:\\CODE)
  • Tự bỏ qua video thiếu, không crash
  • DEMO_MODE: nếu không có ultralytics/video, vẫn sinh CamResult.txt mock
    để pipeline (main.py + app.py + web) chạy được end-to-end
  • In tiến độ rõ ràng theo % frame
"""

import os
import sys
import random
from pathlib import Path

# ============================================================
# CẤU HÌNH
# ============================================================

# Thư mục làm việc = thư mục chứa file này (không còn C:\CODE cứng)
BASE_DIR = Path(__file__).resolve().parent
SAVE_PATH = BASE_DIR / "CamResult.txt"

# 9 video tương ứng 9 nút giao thông A..I
VIDEO_FILES = [f"{c.lower()}.mp4" for c in "ABCDEFGHI"]

# Chỉ xử lý mỗi N frame để tăng tốc
FRAME_STRIDE = 5

# Ngưỡng confidence YOLO
CONF_THRESHOLD = 0.3

# COCO classes: 2=car, 3=motorcycle, 5=bus, 7=truck
VEHICLE_CLASSES = [2, 3, 5, 7]


# ============================================================
# HÀM PHỤ
# ============================================================

def write_cam_result(results_summary):
    """Ghi CamResult.txt với format ổn định, KHÔNG có header phía trên
    (để main.py parse dễ). Header được comment bằng `#`."""
    with open(SAVE_PATH, "w", encoding="utf-8") as f:
        f.write("# BAO CAO LUU LUONG GIAO THONG TU CAMERA\n")
        f.write("# Diem Nut | So xe trung binh\n")
        for point in sorted(results_summary.keys()):
            f.write(f"{point} | {results_summary[point]}\n")
        f.flush()
        os.fsync(f.fileno())
    print(f"\n✅ Đã xuất dữ liệu thành công ra: {SAVE_PATH}")


def generate_mock_data():
    """Sinh dữ liệu giả để pipeline vẫn chạy được khi thiếu video/model.
    Số xe trung bình hợp lý (5–25)."""
    random.seed(42)  # ổn định giữa các lần chạy
    return {chr(ord('A') + i): round(random.uniform(7, 25), 2) for i in range(9)}


# ============================================================
# CHẾ ĐỘ THẬT (cần ultralytics + opencv + .mp4 + .pt model)
# ============================================================

def process_traffic_real():
    try:
        from ultralytics import YOLO
        import cv2
    except ImportError as e:
        print(f"⚠️  Thiếu thư viện: {e}. Chuyển sang DEMO_MODE.")
        return None

    model_path = BASE_DIR / "yolo26s.pt"
    if not model_path.exists():
        # Thử các tên model phổ biến khác
        for alt in ["yolov8s.pt", "yolov8n.pt"]:
            if (BASE_DIR / alt).exists():
                model_path = BASE_DIR / alt
                print(f"ℹ️  Dùng mô hình thay thế: {alt}")
                break
        else:
            print("⚠️  Không tìm thấy model YOLO (.pt). Chuyển sang DEMO_MODE.")
            return None

    print(f"⏳ Đang nạp model: {model_path.name}")
    model = YOLO(str(model_path))
    print("✅ Model sẵn sàng.")

    print("⚡ Khởi động chế độ xử lý nhanh (mỗi frame thứ", FRAME_STRIDE, ")...")
    results_summary = {}
    found_any = False

    for video_name in VIDEO_FILES:
        video_path = BASE_DIR / video_name
        point_name = video_path.stem.upper()

        if not video_path.exists():
            print(f"  ⚠️  Bỏ qua (không có file): {video_name}")
            continue
        found_any = True

        cap = cv2.VideoCapture(str(video_path))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
        total_vehicles = 0
        analyzed_frames = 0
        frame_idx = 0

        print(f"  🎬 {video_name} ({total_frames} frames)...", end=" ", flush=True)
        while cap.isOpened():
            success, frame = cap.read()
            if not success:
                break
            if frame_idx % FRAME_STRIDE == 0:
                results = model.predict(frame, classes=VEHICLE_CLASSES,
                                        conf=CONF_THRESHOLD, verbose=False)
                total_vehicles += len(results[0].boxes)
                analyzed_frames += 1
            frame_idx += 1
        cap.release()

        avg = total_vehicles / analyzed_frames if analyzed_frames else 0.0
        results_summary[point_name] = round(avg, 2)
        print(f"TB: {results_summary[point_name]} xe/frame")

    return results_summary if found_any else None


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 56)
    print("   FROM CAMERA — PHÂN TÍCH LƯU LƯỢNG XE")
    print("=" * 56)

    summary = process_traffic_real()

    if not summary:
        print("\n🧪 DEMO_MODE: sinh dữ liệu giả lập cho 9 nút A..I.")
        summary = generate_mock_data()

    write_cam_result(summary)

    # In bảng tóm tắt
    print("\n📊 KẾT QUẢ:")
    print(f"  {'Nút':<6} | {'Số xe TB':>10}")
    print(f"  {'-'*6} | {'-'*10}")
    for k in sorted(summary.keys()):
        print(f"  {k:<6} | {summary[k]:>10}")


if __name__ == "__main__":
    main()
