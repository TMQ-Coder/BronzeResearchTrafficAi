"""
SingleCam.py — Phân tích giao thông từ một camera với:
  • Tracking ID từng xe (ByteTrack)
  • Đo tốc độ từng xe (km/h)
  • Đếm xe đi qua virtual line (chống đếm trùng)
  • Phân loại theo loại phương tiện
  • Cảnh báo quá tốc độ
  • Ghi log CSV từng xe
  • HUD trạng thái + lưu video output

Tác giả: Trợ lý AI điều phối giao thông
"""

from ultralytics import YOLO
import cv2
import csv
import time
import os
from collections import defaultdict, deque
from datetime import datetime

# ============================================================
# 1. CẤU HÌNH
# ============================================================

VIDEO_SOURCE = "h.mp4"          # Có thể đổi thành 0 (webcam) hoặc URL RTSP
MODEL_PATH   = "yolo26s.pt"
OUTPUT_VIDEO = "output_h.mp4"   # Đặt None nếu không muốn ghi video
CSV_LOG      = "vehicle_log.csv"

# COCO class IDs cho phương tiện
VEHICLE_CLASSES = {
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}

# --- HIỆU CHUẨN TỐC ĐỘ (QUAN TRỌNG) ---
# Bạn cần đo trên video: chọn 1 đoạn có chiều dài thực tế đã biết
# (ví dụ vạch kẻ đường liền dài 3m, hoặc khoảng cách 2 cột đèn 10m),
# rồi xem nó tương ứng bao nhiêu pixel trên video.
#
# Công thức: METERS_PER_PIXEL = chiều_dài_thực_tế(m) / chiều_dài_pixel_đo_được
#
# Ví dụ: vạch kẻ 3m hiển thị 60 pixel  ->  3/60 = 0.05
METERS_PER_PIXEL = 0.05         # Mặc định, hãy hiệu chuẩn lại cho video của bạn

SPEED_LIMIT_KMH  = 50           # Tốc độ giới hạn để cảnh báo
SMOOTH_WINDOW    = 10           # Số frame dùng để làm mượt tốc độ (tránh nhảy số)

# --- VIRTUAL LINE (đếm xe đi qua) ---
# Tỉ lệ vị trí line theo chiều cao frame (0.0 = trên cùng, 1.0 = dưới cùng)
LINE_RATIO       = 0.55

# --- HIỂN THỊ ---
SHOW_WINDOW      = True
WINDOW_NAME      = "Traffic Analyzer - SingleCam Pro"


# ============================================================
# 2. KHỞI TẠO
# ============================================================

print("⏳ Đang tải mô hình YOLO...")
model = YOLO(MODEL_PATH)
print("✅ Mô hình sẵn sàng.")

cap = cv2.VideoCapture(VIDEO_SOURCE)
if not cap.isOpened():
    raise RuntimeError(f"❌ Không mở được nguồn video: {VIDEO_SOURCE}")

frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
fps_in  = cap.get(cv2.CAP_PROP_FPS) or 30.0
line_y  = int(frame_h * LINE_RATIO)

# Video writer (tuỳ chọn)
writer = None
if OUTPUT_VIDEO:
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    writer = cv2.VideoWriter(OUTPUT_VIDEO, fourcc, fps_in, (frame_w, frame_h))

# CSV log
csv_file = open(CSV_LOG, "w", newline="", encoding="utf-8")
csv_writer = csv.writer(csv_file)
csv_writer.writerow(["track_id", "vehicle_type", "speed_kmh",
                     "crossed_line_at_frame", "timestamp"])

# ============================================================
# 3. CẤU TRÚC THEO DÕI
# ============================================================

# Lưu vị trí (cx, cy) gần nhất của từng track_id
track_history = defaultdict(lambda: deque(maxlen=SMOOTH_WINDOW + 1))
# Lưu tốc độ gần nhất (km/h) cho HUD và highlight
track_speed   = {}
# Lưu loại xe
track_class   = {}
# Tập các ID đã được đếm khi qua line (chống đếm trùng)
counted_ids   = set()
# Đếm theo loại
type_counter  = defaultdict(int)
# Tổng số xe quá tốc
overspeed_count = 0


def compute_speed_kmh(positions, fps):
    """Tính tốc độ trung bình từ chuỗi vị trí pixel (cx, cy).
    positions: deque các tuple (x, y) theo thứ tự thời gian.
    fps: số frame/giây của video.
    """
    if len(positions) < 2:
        return 0.0
    # Tổng quãng đường pixel qua các bước
    dist_px = 0.0
    pts = list(positions)
    for i in range(1, len(pts)):
        dx = pts[i][0] - pts[i-1][0]
        dy = pts[i][1] - pts[i-1][1]
        dist_px += (dx * dx + dy * dy) ** 0.5
    # Tổng thời gian giữa các bước
    dt_sec = (len(pts) - 1) / fps
    if dt_sec <= 0:
        return 0.0
    speed_mps = (dist_px * METERS_PER_PIXEL) / dt_sec
    return speed_mps * 3.6  # m/s -> km/h


def congestion_level(num_vehicles):
    """Trả về (label, color BGR) theo số xe trong frame."""
    if num_vehicles < 5:
        return "Thong thoang", (0, 200, 0)
    if num_vehicles <= 15:
        return "Mat do vua", (0, 220, 220)
    return "UN TAC", (0, 0, 255)


# ============================================================
# 4. VÒNG LẶP CHÍNH
# ============================================================

frame_idx = 0
t0 = time.time()
paused = False

print("▶️  Đang chạy. Phím tắt: q=thoát, p=pause, s=screenshot")

while cap.isOpened():
    if not paused:
        success, frame = cap.read()
        if not success:
            break
        frame_idx += 1

        # YOLO + ByteTrack: persist=True để giữ ID xuyên frame
        results = model.track(
            frame,
            classes=list(VEHICLE_CLASSES.keys()),
            conf=0.3,
            persist=True,
            tracker="bytetrack.yaml",
            verbose=False,
        )

        annotated = frame.copy()
        boxes = results[0].boxes

        # Vẽ virtual line trước (để box đè lên)
        cv2.line(annotated, (0, line_y), (frame_w, line_y), (255, 255, 0), 2)
        cv2.putText(annotated, "COUNT LINE", (10, line_y - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)

        current_count = 0

        if boxes is not None and boxes.id is not None:
            ids   = boxes.id.int().cpu().tolist()
            xyxy  = boxes.xyxy.cpu().numpy()
            clss  = boxes.cls.int().cpu().tolist()
            current_count = len(ids)

            for tid, (x1, y1, x2, y2), cls_id in zip(ids, xyxy, clss):
                cx = int((x1 + x2) / 2)
                cy = int((y1 + y2) / 2)

                # Cập nhật lịch sử vị trí
                history = track_history[tid]
                prev_cy = history[-1][1] if history else None
                history.append((cx, cy))

                # Tính tốc độ làm mượt
                speed_kmh = compute_speed_kmh(history, fps_in)
                track_speed[tid] = speed_kmh
                vtype = VEHICLE_CLASSES.get(cls_id, "vehicle")
                track_class[tid] = vtype

                # Đếm khi tâm xe vượt qua line (mỗi ID chỉ đếm 1 lần)
                if (prev_cy is not None
                        and tid not in counted_ids
                        and ((prev_cy < line_y <= cy) or (prev_cy > line_y >= cy))):
                    counted_ids.add(tid)
                    type_counter[vtype] += 1
                    is_over = speed_kmh > SPEED_LIMIT_KMH
                    if is_over:
                        # cờ này chỉ để log; biến đếm tổng làm dưới
                        pass
                    csv_writer.writerow([
                        tid, vtype, f"{speed_kmh:.1f}",
                        frame_idx,
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ])
                    csv_file.flush()

                # Quyết định màu vẽ
                over = speed_kmh > SPEED_LIMIT_KMH
                color = (0, 0, 255) if over else (0, 255, 0)
                if over:
                    overspeed_count += 0  # không tăng theo frame, sẽ tính lại bên dưới

                # Vẽ box + nhãn
                cv2.rectangle(annotated, (int(x1), int(y1)),
                              (int(x2), int(y2)), color, 2)
                label = f"#{tid} {vtype} {speed_kmh:.0f}km/h"
                (lw, lh), _ = cv2.getTextSize(
                    label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                cv2.rectangle(annotated, (int(x1), int(y1) - lh - 6),
                              (int(x1) + lw + 4, int(y1)), color, -1)
                cv2.putText(annotated, label, (int(x1) + 2, int(y1) - 4),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

                # Vẽ vệt đường đi (trail)
                pts = list(history)
                for i in range(1, len(pts)):
                    cv2.line(annotated, pts[i-1], pts[i], color, 2)

        # Tính lại số xe quá tốc đang HIỆN có trong frame
        overspeed_now = sum(1 for tid, sp in track_speed.items() if sp > SPEED_LIMIT_KMH)

        # ===== HUD =====
        congestion_label, congestion_color = congestion_level(current_count)
        elapsed = time.time() - t0
        fps_proc = frame_idx / elapsed if elapsed > 0 else 0.0
        total_passed = len(counted_ids)
        avg_speed = (sum(track_speed.values()) / len(track_speed)) if track_speed else 0.0

        # Panel nền
        cv2.rectangle(annotated, (0, 0), (430, 175), (0, 0, 0), -1)
        cv2.rectangle(annotated, (0, 0), (430, 175), congestion_color, 2)

        cv2.putText(annotated, f"FPS xu ly: {fps_proc:.1f}",
                    (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        cv2.putText(annotated, f"Trong khung hinh: {current_count}",
                    (10, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        cv2.putText(annotated, f"Da qua line: {total_passed}",
                    (10, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        cv2.putText(annotated, f"Toc do TB: {avg_speed:.1f} km/h",
                    (10, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        cv2.putText(annotated, f"Qua toc do: {overspeed_now}",
                    (10, 125), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (0, 0, 255) if overspeed_now else (255, 255, 255), 1)
        cv2.putText(annotated, f"Trang thai: {congestion_label}",
                    (10, 155), cv2.FONT_HERSHEY_SIMPLEX, 0.7, congestion_color, 2)

        # Panel thống kê theo loại (góc phải)
        x0 = frame_w - 220
        cv2.rectangle(annotated, (x0, 0), (frame_w, 140), (0, 0, 0), -1)
        cv2.putText(annotated, "Thong ke (qua line)", (x0 + 8, 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)
        for i, vtype in enumerate(VEHICLE_CLASSES.values()):
            cv2.putText(annotated,
                        f"{vtype:<11}: {type_counter[vtype]}",
                        (x0 + 8, 50 + i * 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)

        # Ghi video
        if writer is not None:
            writer.write(annotated)

    # Hiển thị
    if SHOW_WINDOW:
        cv2.imshow(WINDOW_NAME, annotated)
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('p'):
            paused = not paused
            print("⏸️  Pause" if paused else "▶️  Resume")
        elif key == ord('s'):
            shot_path = f"screenshot_{frame_idx}.jpg"
            cv2.imwrite(shot_path, annotated)
            print(f"📸 Saved: {shot_path}")

# ============================================================
# 5. DỌN DẸP & TỔNG KẾT
# ============================================================

cap.release()
if writer is not None:
    writer.release()
csv_file.close()
cv2.destroyAllWindows()

print("\n" + "=" * 50)
print("📊 TỔNG KẾT PHIÊN PHÂN TÍCH")
print("=" * 50)
print(f"Tổng số xe đã qua line : {len(counted_ids)}")
for vtype, n in type_counter.items():
    print(f"  - {vtype:<11}: {n}")
print(f"Số xe vượt tốc đã ghi nhận: "
      f"{sum(1 for tid in counted_ids if track_speed.get(tid, 0) > SPEED_LIMIT_KMH)}")
print(f"Log chi tiết            : {os.path.abspath(CSV_LOG)}")
if OUTPUT_VIDEO:
    print(f"Video output            : {os.path.abspath(OUTPUT_VIDEO)}")
print("=" * 50)