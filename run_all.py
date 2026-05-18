"""run_all.py — Chạy toàn bộ pipeline: FromCamera → main → mở Answer.txt."""

import os
import sys
import platform
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def run(script):
    path = BASE_DIR / script
    if not path.exists():
        print(f"❌ Không tìm thấy {script}")
        return False
    print(f"\n▶️  Chạy: {script}")
    print("-" * 60)
    rc = subprocess.run([sys.executable, str(path)]).returncode
    return rc == 0


def open_file(path):
    """Mở file bằng app mặc định, cross-platform."""
    p = str(path)
    try:
        if platform.system() == "Windows":
            os.startfile(p)
        elif platform.system() == "Darwin":
            subprocess.run(["open", p])
        else:
            subprocess.run(["xdg-open", p])
    except Exception as e:
        print(f"  (không tự mở được: {e})")


def main():
    print("=" * 60)
    print("   PIPELINE ĐIỀU PHỐI GIAO THÔNG")
    print("=" * 60)

    # Bước 1: phân tích camera
    print("\n🚀 BƯỚC 1/2: Phân tích lưu lượng từ camera...")
    if not run("FromCamera.py"):
        print("❌ FromCamera.py thất bại."); return

    # Bước 2: tính lộ trình
    print("\n🚀 BƯỚC 2/2: Tổng hợp đa nguồn & tối ưu lộ trình...")
    if not run("main.py"):
        print("❌ main.py thất bại."); return

    answer = BASE_DIR / "Answer.txt"
    if answer.exists():
        print("\n" + "=" * 60)
        print("🏁 HOÀN TẤT")
        print(f"📄 Kết quả: {answer}")
        print(f"📄 JSON  :  {BASE_DIR / 'routes.json'}")
        print("💡 Mẹo: chạy `python app.py` rồi mở index.html để dùng web UI.")
        print("=" * 60)
        open_file(answer)
    else:
        print("\n❌ Không tạo được Answer.txt")


if __name__ == "__main__":
    main()
