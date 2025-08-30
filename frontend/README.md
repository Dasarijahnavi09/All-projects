# MyGov Service Navigator (GovHack MVP)

## Run locally
1. Install Python 3.11+ and pip.
2. `pip install streamlit pandas`
3. Put your CSV files into `data/`:
   - `stoshops.csv`  (Service Tasmania shops / service centres)
   - `mbs-group-2016-july.csv`  (Medicare stats) — optional for demo
   - `immigration.csv` — optional for demo
4. Start: `streamlit run app.py`

## Folders
- `content/` — small markdown guides with steps and official links
- `data/` — CSV datasets downloaded from data.gov.au

## Notes
- This is a minimal demo without external APIs. Replace or expand the markdown guides and CSV schemas as needed.
