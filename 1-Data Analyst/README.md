# Place Laurier — Due-diligence EDA for Marché Nordique Capital

**420-977-VA · AI Development Project · Sprint 1 (Data Analyst) · Vanier College**
Student: Ka Ho Chan · Individual work (no pair, so no contribution table)

I audited the raw export of Place Laurier, a Québec online marketplace (75 000 orders, 2024–2025), built an order
fact table, explored the data and answered the investment committee's 20 questions with a test and an effect size
for each comparison. The synthesis and the executive summary tell the committee what to fix first.

## Deliverables

| Deliverable | File |
|---|---|
| Notebook, fully executed (audit + cleaning log, fact table, EDA, Q1–Q20, synthesis, appendix) | `notebooks/eda_place_laurier.ipynb` |
| Executive summary (1 page, English with a French key-figures table) | `report/Executive_Summary_Place_Laurier.pdf` (editable: `.docx`) |
| SQL queries used in the EDA (5) | `sql/eda_queries.sql` |
| Assignment brief | `docs/Sprint1_Brief_Place_LaurierV1.pdf` |

## Reproduce from a fresh clone

Windows (PowerShell):

```powershell
git clone https://github.com/jc2025-ai-stack/AI_Development_Project.git
cd "AI_Development_Project\1-Data Analyst"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env        # optional, see below
python -m jupyter lab notebooks/eda_place_laurier.ipynb
```

macOS / Linux: same steps, but activate with `source .venv/bin/activate` and copy with `cp .env.example .env`.

Then, in Jupyter (or VS Code with the `.venv` interpreter): **Kernel → Restart & Run All**. The full run takes about
two minutes. Tested with Python 3.13.

### `.env` (optional)

`src/data_access.py` loads the seven tables from Neon PostgreSQL when `DATABASE_URL` is set in `.env`, and from the CSV
files in `data/raw/` otherwise. Both sources give the same tables, so the notebook runs without `.env`.
To use Neon, copy `.env.example` to `.env` and paste the connection string from the instructor.
`.env` holds a password: it is listed in `.gitignore` and must never be committed or shared.

### Run order

Everything is in one notebook. Run it top to bottom, never one cell on its own:

1. §1 Load the raw tables (`load_tables()`)
2. §2 Data-quality audit → `cleaning_log` (16 defects, each with a decision and a reason)
3. §3 Order fact table `F` (one row per order; totals reconcile with the raw tables)
4. §4 Exploratory analysis
5. §5 Q1–Q20 (some questions reuse earlier results: Q7–Q8 use `cust` from Q5, Q10 uses `cat_lines` from Q9,
   Q11 uses `seller_gmv` from Q10, Q13–Q16 use `d` from Q12, Q18 uses `paid` from Q17)
6. §6 Synthesis, then the Appendix (cleaning log, SQL, test cheat sheet)

### Tests (optional)

```powershell
python -m pip install pytest
python -m pytest -q        # sanity checks on the raw files; the ground-truth tests are skipped (instructor only)
```

## Law 25 — personal data

- **What personal data I handled:** the `customers` table (customer ID, city, region, postal FSA, language,
  signup date) and the free-text review comments.
- **How I handled it:** every result is aggregated (by region, category, cohort, month or group of customers)
  before it is shown or charted. No customer-level rows, customer IDs or individual comments appear in the notebook
  outputs, the charts or the executive summary. The postal FSA is not used in the analysis.
- The data stays on my computer and on the course's read-only Neon database; nothing is exported elsewhere.
- Credentials (`.env`) are excluded from the repository.

## AI use

Code and first drafts of the written answers were prepared with Claude (Anthropic) and then reviewed against the
notebook outputs. This is stated in the notebook (§5); I can explain every line.

## Project structure

```
1-Data Analyst/
├── README.md
├── requirements.txt
├── .env.example            ← copy to .env (optional, never commit .env)
├── data/raw/               ← the 7 raw CSV files
├── docs/                   ← brief and deployment guide
├── notebooks/eda_place_laurier.ipynb
├── report/                 ← executive summary (PDF + DOCX)
├── sql/                    ← eda_queries.sql (my 5 queries), schema and instructor examples
├── src/data_access.py      ← load_tables() / sql(): same tables from CSV or Postgres
├── app/dashboard.py        ← Streamlit starter (stretch goal, not done)
└── tests/test_data_quality.py
```
