"""Runs each query in sql/03_questions.sql and writes report/answers.md (M3)."""
import re
from pathlib import Path
import duckdb

con = duckdb.connect("zippto.duckdb", read_only=True)
text = Path("sql/03_questions.sql").read_text(encoding="utf-8")

# Split on lines like "-- Q1: title" -> [intro, "1", title, sql, "2", title, sql, ...]
parts = re.split(r"^-- Q(\d+): (.+)$", text, flags=re.M)
blocks = list(zip(parts[1::3], parts[2::3], parts[3::3]))
assert [int(n) for n, _, _ in blocks] == list(range(1, 13)), "Expected questions 1 to 12"

doc = ["# The 12 questions: answers and queries", "",
       "Night = 00:00 to 04:00 IST. Since launch = on or after 28 September 2026, 00:00 IST.", ""]
for number, title, sql in blocks:
    sql = sql.strip()
    result = con.execute(sql)
    names = [column[0] for column in result.description]
    rows = result.fetchall()

    print(f"\nQ{number}. {title}")
    for row in rows:
        print("   ", ", ".join(f"{k} = {v:,}" if isinstance(v, (int, float)) else f"{k} = {v}"
                               for k, v in zip(names, row)))

    doc += [f"## Q{number}. {title}", "",
            "| " + " | ".join(names) + " |", "|" + "---|" * len(names)]
    doc += ["| " + " | ".join(f"{v:,}" if isinstance(v, (int, float)) else str(v) for v in row) + " |"
            for row in rows]
    doc += ["", "```sql", sql, "```", ""]

Path("report").mkdir(exist_ok=True)
Path("report/answers.md").write_text("\n".join(doc), encoding="utf-8")
print("\nSaved report/answers.md")
con.close()
