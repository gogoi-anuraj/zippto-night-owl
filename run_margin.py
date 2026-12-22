"""Runs sql/02_margin.sql, prints the margin tables, then checks them."""
from pathlib import Path
import duckdb

con = duckdb.connect("zippto.duckdb")
con.execute(Path("sql/02_margin.sql").read_text(encoding="utf-8"))


def show(title, sql):
    print(f"\n{title}")
    print(con.sql(sql).df().round(2).to_string(index=False))


def one(sql):
    return con.execute(sql).fetchone()[0]


PER_ORDER = """
    sum(orders)::INT AS orders,
    sum(gmv) / sum(orders) AS gmv,
    sum(net_revenue) / sum(orders) AS net_revenue,
    sum(rider) / sum(orders) AS rider,
    sum(packaging) / sum(orders) AS packaging,
    sum(store_cost) / sum(orders) AS store_cost,
    sum(contribution) / sum(orders) AS margin"""
NIGHT = "hour_band = '00-04 Night'"

show("Per order: night vs day (Q6)", f"""
    SELECT CASE WHEN {NIGHT} THEN 'Night' ELSE 'Day' END AS period, {PER_ORDER}
    FROM margin_city_band GROUP BY 1 ORDER BY 1 DESC""")
show("Per order: by hour band", f"""
    SELECT hour_band, {PER_ORDER} FROM margin_city_band GROUP BY 1 ORDER BY 1""")
show("Per order: night by city (Q7)", f"""
    SELECT city, {PER_ORDER} FROM margin_city_band WHERE {NIGHT}
    GROUP BY 1 ORDER BY margin""")
show("Margin per order: city x hour band", """
    PIVOT (SELECT hour_band, city, contribution / orders AS m FROM margin_city_band)
    ON city USING first(m) ORDER BY hour_band""")
show("Orders per store-night: actual vs needed to break even", """
    SELECT city, avg(orders) AS actual,
           any_value(store_night_cost) / (sum(margin_before_store) / sum(orders)) AS needed
    FROM store_nights GROUP BY 1 ORDER BY actual DESC""")
show("If we also lose our 22% margin on refunded goods", f"""
    SELECT CASE WHEN {NIGHT} THEN 'Night' ELSE 'Day' END AS period,
           (sum(contribution) - 0.22 * sum(refunds)) / sum(orders) AS margin
    FROM margin_city_band GROUP BY 1 ORDER BY 1 DESC""")

checks = {
    "No order lost or doubled in the joins": one("SELECT count(*) FROM order_margin")
        == one("SELECT count(*) FROM clean_orders WHERE since_launch"),
    "Store-nights = 16 stores x 56 nights": one("SELECT count(*) FROM store_nights") == 16 * 56,
    "Every night order belongs to a store-night": one("SELECT sum(orders) FROM store_nights")
        == one("SELECT count(*) FROM order_margin WHERE is_night"),
    "City table adds up to the order table": abs(
        one("SELECT sum(contribution) FROM margin_city_band")
        - one("SELECT sum(margin_before_store) FROM order_margin")
        + one("SELECT sum(store_night_cost) FROM store_nights")) < 1,
}
print()
for name, ok in checks.items():
    print("PASS" if ok else "FAIL", "-", name)
print("Store-nights with no orders:", one("SELECT count(*) FROM store_nights WHERE orders = 0"))
con.close()
if not all(checks.values()):
    raise SystemExit("A check failed. Fix it before moving on.")