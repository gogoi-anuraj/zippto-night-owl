"""Bonus: do night users order more by day too? Plus a 4-week night demand forecast.
Run after run_experiment.py."""
import duckdb
import numpy as np
import pandas as pd
from scipy import stats

con = duckdb.connect("zippto.duckdb", read_only=True)
users = con.sql("SELECT * FROM experiment_users ORDER BY customer_id").df()

# ---------- 1. Night users' daytime orders ----------
# Night delivery did not exist in weeks 1-8, so all orders before launch are day orders.
# Compare each user's change (8 weeks after minus 8 weeks before).
users["change"] = users.day_orders - users.pre_orders
night, other = users[users.converted == 1], users[users.converted == 0]


def difference(name, a, b):
    d, se = a.mean() - b.mean(), np.sqrt(a.var() / len(a) + b.var() / len(b))
    return {"comparison": name, "night_users": a.mean(), "others": b.mean(), "diff": d,
            "ci_low": d - 1.96 * se, "ci_high": d + 1.96 * se,
            "p_value": 2 * stats.norm.sf(abs(d / se))}


day = pd.DataFrame([
    difference("Day orders, 8 weeks before launch", night.pre_orders, other.pre_orders),
    difference("Day orders, 8 weeks after launch", night.day_orders, other.day_orders),
    difference("Change (difference-in-differences)", night.change, other.change)])
print("1. DO NIGHT USERS ORDER MORE BY DAY?")
print(day.round(4).to_string(index=False))

# ---------- 2. Forecast: next 4 weeks if everyone pays the fee ----------
# Control users already pay the fee, so their weekly rate is scaled up to all users.
weekly = con.sql("""
    SELECT city, week, sum(user_weeks.night_orders) AS orders
    FROM user_weeks JOIN experiment_users USING (customer_id)
    WHERE experiment_group = 'control' GROUP BY ALL""").df()
table = weekly.pivot(index="week", columns="city", values="orders").astype(float)
size = users.groupby("city").customer_id.count()
control_size = users[users.experiment_group == "control"].groupby("city").customer_id.count()
table = table * size / control_size
table["All cities"] = table.sum(axis=1)


def forecast(history):
    """Weekly average with a 95% prediction interval for a single future week."""
    n, sd = len(history), history.std(ddof=1)
    margin = stats.t.ppf(0.975, n - 1) * sd * np.sqrt(1 + 1 / n)
    return history.mean(), history.mean() - margin, history.mean() + margin


print("\n2. FORECAST IF EVERYONE PAYS THE FEE (weeks 9 to 12 after launch)")
slope = stats.linregress(table.index, table["All cities"])
print(f"Trend: {slope.slope:+.1f} orders per week (p = {slope.pvalue:.2f})")
early, late = table.loc[1:4], table.loc[5:8]
error = (late["All cities"] / early["All cities"].mean() - 1).abs().mean() * 100
print(f"Backtest: weeks 1-4 average predicts weeks 5-8 with {error:.1f}% mean error")

m = con.sql("""SELECT u.city, sum(u.night_margin) / sum(u.night_orders) AS margin
    FROM experiment_users u WHERE experiment_group = 'control' GROUP BY 1""").df().set_index("city").margin
rows = []
for name in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad", "All cities"]:
    mid, low, high = forecast(table[name])
    row = {"city": name, "orders_per_week": mid, "low": low, "high": high, "4_week_total": 4 * mid}
    if name in m:
        row["per_store_night"] = mid / (4 * 7)
        row["break_even"] = 2300 / m[name]
    rows.append(row)
result = pd.DataFrame(rows)
print(result.round(1).to_string(index=False))

day.to_csv("data/clean/bonus_day_orders.csv", index=False)
result.to_csv("data/clean/bonus_forecast.csv", index=False)
con.close()