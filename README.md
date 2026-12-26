# Zippto Night Owl: are late-night orders making or losing money?

**Answer:** night orders lose ₹21.52 each after all costs, while day orders make ₹97.17.
End free delivery, keep nights in Bengaluru, trial paid delivery in Mumbai, and pause Gurugram and Hyderabad.

- **Live dashboard:** https://zippto-night-owl-arg.streamlit.app
- **Full report:** [report/report.pdf](report/report.pdf)
- **CFO memo (1 page):** [report/cfo_memo.pdf](report/cfo_memo.pdf)
- **The 12 answers with queries:** [report/answers.md](report/answers.md)

## Where each requirement is

| Requirement | Where |
|---|---|
| M1 Data quality | `sql/01_clean.sql`, report section 1 |
| M2 Unit economics | `sql/02_margin.sql`, report section 2 |
| M3 The 12 questions | `sql/03_questions.sql`, `report/answers.md` |
| M4 Experiment | `sql/04_experiment.sql`, `run_experiment.py`, report section 4 |
| M5 Dashboard | `app/zippto_app.py` |
| M6 CFO memo | `report/cfo_memo.pdf` |
| M7 AI judgment | Report section 7 |
| Bonus | `run_bonus.py`, report section 6 |

## Run it yourself

```
pip install -r requirements.txt
python run_clean.py
python run_margin.py
python run_questions.py
python run_experiment.py
python run_bonus.py
streamlit run app/zippto_app.py
```

Run the scripts in this order, because each one uses the tables made before it.
The cleaning, margin and experiment scripts stop if one of their checks fails.

## Definitions

- **Night:** orders placed from 00:00 to 04:00 IST.
- **Since launch:** on or after 28 September 2026, 00:00 IST.
- **Net revenue:** 22% of (GMV − discount) + delivery fee.
- **Contribution margin:** net revenue − rider − packaging − night store cost (₹2,300 per store per night).

## Tools

DuckDB (SQL), Python (pandas, SciPy), Streamlit and Plotly.
