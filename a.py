import sqlite3, csv

conn = sqlite3.connect("traffic_data.db")
c = conn.cursor()
c.execute("SELECT * FROM user_history")

with open("export.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow([desc[0] for desc in c.description])  # header
    writer.writerows(c.fetchall())

conn.close()
