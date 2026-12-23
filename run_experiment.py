"""Experiment readout (M4): free night delivery vs control."""
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd
from scipy import stats

con = duckdb.connect("zippto.duckdb")
con.execute(Path("sql/04_experiment.sql").read_text(encoding="utf-8"))
users = con.sql("SELECT * FROM experiment_users ORDER BY customer_id").df()
weeks = con.sql("SELECT * FROM user_weeks").df()
free = users[users.experiment_group == "free_delivery"]
ctrl = users[users.experiment_group == "control"]
Z = 1.96  # 95% confidence


def mean_se(top, bottom=None):
    """Mean per user, or a ratio such as GMV / orders, with its standard error.
    The user is the unit, because one user's orders are not independent."""
    top = np.asarray(top, float)
    if bottom is None:
        return top.mean(), top.std(ddof=1) / np.sqrt(len(top))
    bottom = np.asarray(bottom, float)
    ratio = top.sum() / bottom.sum()
    return ratio, (top - ratio * bottom).std(ddof=1) / np.sqrt(len(top)) / bottom.mean()


def compare(name, f, c):
    (mf, sf), (mc, sc) = f, c
    diff, se = mf - mc, np.hypot(sf, sc)
    return {"metric": name, "free": mf, "control": mc, "diff": diff,
            "ci_low": diff - Z * se, "ci_high": diff + Z * se,
            "lift_%": 100 * diff / mc, "p_value": 2 * stats.norm.sf(abs(diff / se))}


def show(title, rows):
    table = pd.DataFrame(rows)
    print(f"\n{title}\n{table.round(4).to_string(index=False)}")
    return table


# 1. Is the randomisation sound?
print("1. RANDOMISATION")
print(f"Users: free {len(free):,}, control {len(ctrl):,}, "
      f"50/50 split p = {stats.binomtest(len(free), len(users)).pvalue:.3f}")
city_p = stats.chi2_contingency(pd.crosstab(users.city, users.experiment_group))[1]
print(f"City mix p = {city_p:.3f}")
show("Before launch the groups should look the same", [
    compare(m, mean_se(free[m]), mean_se(ctrl[m]))
    for m in ["pre_orders", "pre_gmv", "days_since_signup"]])
print("\nNight delivery fee actually charged")
print(con.sql("""SELECT experiment_group, min(delivery_fee) AS min_fee, max(delivery_fee) AS max_fee
    FROM order_margin JOIN experiment_users USING (customer_id)
    WHERE is_night GROUP BY 1 ORDER BY 1""").df().to_string(index=False))

# 2. What did free delivery change?
print("\n2. EFFECTS")
effects = show("Free delivery vs control since launch", [
    compare("Conversion (any night order)", mean_se(free.converted), mean_se(ctrl.converted)),
    compare("Night orders per user", mean_se(free.night_orders), mean_se(ctrl.night_orders)),
    compare("Night AOV", mean_se(free.night_gmv, free.night_orders),
            mean_se(ctrl.night_gmv, ctrl.night_orders)),
    compare("Margin per night order*", mean_se(free.night_margin, free.night_orders),
            mean_se(ctrl.night_margin, ctrl.night_orders)),
    compare("Night margin per user*", mean_se(free.night_margin), mean_se(ctrl.night_margin)),
    compare("Day orders per user", mean_se(free.day_orders), mean_se(ctrl.day_orders))])
print("* before the store cost, which is the same for both groups")

# Sign-up dates differ slightly between groups, so re-estimate the effect holding
# sign-up age, past orders and city constant. A similar number means it didn't matter.
X = np.column_stack([np.ones(len(users)), users.experiment_group == "free_delivery",
                     users.days_since_signup, users.pre_orders,
                     pd.get_dummies(users.city, drop_first=True)]).astype(float)
y = users.night_orders.to_numpy(float)
XtX_inv = np.linalg.inv(X.T @ X)
beta = XtX_inv @ X.T @ y
resid = y - X @ beta
robust_se = np.sqrt((XtX_inv @ (X.T * resid ** 2) @ X @ XtX_inv)[1, 1])
print(f"\nOrders effect after adjustment: {beta[1]:.4f} "
      f"(95% CI {beta[1] - Z * robust_se:.4f} to {beta[1] + Z * robust_se:.4f})")

# 3. Does the effect last?
print("\n3. NOVELTY")
grid = (weeks.pivot(index="customer_id", columns="week", values="night_orders")
        .reindex(users.customer_id).fillna(0))
is_free = (users.experiment_group == "free_delivery").to_numpy()
weekly = show("Night orders per user, by week", [
    compare(f"Week {w}", mean_se(grid[w][is_free]), mean_se(grid[w][~is_free])) for w in grid])
# Each user's own weekly slope. If the gap is shrinking, the free group's slope is lower.
centred = np.arange(1, 9) - 4.5
slope = grid.to_numpy() @ centred / (centred ** 2).sum()
trend = compare("slope", mean_se(slope[is_free]), mean_se(slope[~is_free]))
print(f"\nGap changes by {trend['diff']:.4f} orders per user each week "
      f"(95% CI {trend['ci_low']:.4f} to {trend['ci_high']:.4f}, p = {trend['p_value']:.1g})")

# 4. What if everyone paid the fee? Scale control users up to all users in each city.
print("\n4. NIGHT PROFIT IF EVERYONE PAID THE FEE (56 nights, after store cost)")
store_cost = con.sql("SELECT city, sum(store_night_cost) AS cost, count(*) AS nights, "
                     "sum(margin_before_store) AS margin FROM store_nights GROUP BY 1").df().set_index("city")
rows = []
for city, cost in store_cost.iterrows():
    n_all, c = (users.city == city).sum(), ctrl[ctrl.city == city]
    m, se = mean_se(c.night_margin)
    rows.append({"city": city, "actual_profit": cost.margin - cost.cost,
                 "fee_profit": n_all * m - cost.cost,
                 "ci_low": n_all * (m - Z * se) - cost.cost, "ci_high": n_all * (m + Z * se) - cost.cost,
                 "orders_per_store_night": n_all * c.night_orders.mean() / cost.nights})
scenario = pd.DataFrame(rows).sort_values("fee_profit", ascending=False)
print(scenario.round(1).to_string(index=False))

effects.to_csv("data/clean/experiment_effects.csv", index=False)
weekly.to_csv("data/clean/experiment_weekly.csv", index=False)
scenario.to_csv("data/clean/fee_scenario.csv", index=False)

checks = {
    "All 42,000 assigned users are included once": len(users) == 42000 and users.customer_id.is_unique,
    "Night orders match the order table": users.night_orders.sum()
        == con.execute("SELECT count(*) FROM order_margin WHERE is_night").fetchone()[0],
    "Weekly orders add up to the total": grid.to_numpy().sum() == users.night_orders.sum(),
    "Lift matches Q12 (14.85%)": round(effects.loc[1, "lift_%"], 2) == 14.85,
}
print()
for name, ok in checks.items():
    print("PASS" if ok else "FAIL", "-", name)
con.close()
if not all(checks.values()):
    raise SystemExit("A check failed. Fix it before moving on.")