"""Runs sql/01_clean.sql, prints the quality log, then checks the result."""
from pathlib import Path
import duckdb

Path("data/clean").mkdir(parents=True, exist_ok=True)
con = duckdb.connect("zippto.duckdb")
con.execute(Path("sql/01_clean.sql").read_text(encoding="utf-8"))
print(con.sql("SELECT * FROM quality_log ORDER BY step").df().to_string(index=False))


def one(sql):
    return con.execute(sql).fetchone()[0]


final_n = one("SELECT count(*) FROM clean_orders")
checks = {
    "Every city was recognised": one("SELECT count(*) FROM std_orders WHERE city IS NULL") == 0,
    "City matches the store's city": one("""
        SELECT count(*) FROM clean_orders o
        JOIN read_csv('data/raw/stores.csv') s USING (store_id)
        WHERE o.city <> s.city""") == 0,
    "One row per order": one("SELECT count(DISTINCT order_id) FROM clean_orders") == final_n,
    "Duplicate copies agree on time and GMV": one("""
        SELECT count(*) FROM (SELECT order_id FROM std_orders GROUP BY order_id
        HAVING count(DISTINCT order_ts) > 1 OR count(DISTINCT gmv) > 1)""") == 0,
    "Every refund found its order": one("SELECT count(*) FROM refunds")
        == one("SELECT count(*) FROM clean_orders WHERE refund_amount > 0"),
    "No night orders before launch": one(
        "SELECT count(*) FROM clean_orders WHERE is_night AND NOT since_launch") == 0,
    "Log ends at the final row count": one(
        "SELECT rows_after FROM quality_log WHERE step = 6") == final_n,
}
print()
for name, ok in checks.items():
    print("PASS" if ok else "FAIL", "-", name)
print(f"\nClean delivered orders: {final_n:,}")
con.close()
if not all(checks.values()):
    raise SystemExit("A check failed. Fix it before moving on.")