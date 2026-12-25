# Zippto Night Owl

Does midnight-to-4 AM delivery burn cash or build a habit? India AI Open, Round 2, Data Analyst (Build).

**Answer:** Nights lost ₹21.52 per order. Charge everyone the ₹25 fee, keep Bengaluru, put Mumbai on trial, and stop nights in Gurugram and Hyderabad. Free delivery's lift faded from 37% to about 0% in 8 weeks.

- **Report:** [report/Zippto_Night_Owl_Report.pdf](report/Zippto_Night_Owl_Report.pdf) (page 1 is the CFO memo)
- **Dashboard:** https://zipptonightowlapp.streamlit.app/

## Run it

```bash
pip install -r requirements.txt
python run_pipeline.py          # clean, margins, 12 answers
python analysis/experiment.py   # experiment, novelty, habit tests, scenarios
python analysis/forecast.py     # 4-week night forecast
python analysis/verify.py       # recalculates the 12 answers in pandas
python analysis/test_app.py     # checks the dashboard against the answers
streamlit run app.py
python report/build_report.py   # rebuilds the PDFs, needs Chrome
```

## What is where

| Path | Contents |
|---|---|
| `sql/01_clean.sql` | Time zones, cities, duplicates, test orders, refunds |
| `sql/02_unit_economics.sql` | Margin per order and the store-night grid |
| `sql/03_questions.sql` | One query for each of the 12 questions |
| `outputs/answers.json` | Every answer with the query that produced it |
| `analysis/` | Experiment, forecast and checks |
| `app.py`, `ask.py` | Dashboard and its question box |
| `data/raw/` | The supplied dataset, with `orders.csv` gzipped |

## Choices that change the numbers

- Night and day come from the order's IST time. Refunds take theirs from the original order, because refund rows are stamped 6 hours later.
- Night store cost is ₹2,300 for all 16 night-enabled stores on all 56 nights.
- Contribution margin follows the cost sheet, which has no refund cost. The report shows the effect of adding one.
