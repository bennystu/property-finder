# Property Finder — London

Find undervalued London properties with renovation potential. Scrapes estate agent listings, scores them on price, EPC rating, and renovation keywords, and displays results in a Streamlit dashboard.

Currently configured for **Lambeth** via **Reeds Rains** estate agent.

## How it works

1. **Scrapes** Reeds Rains property listings using JSON-LD structured data
2. **Scores** each property on three signals (0-100):
   - Price vs postcode median (are you getting a deal?)
   - EPC rating (lower = more renovation upside)
   - Renovation keywords in the description
3. **Displays** a ranked dashboard with filters, detail cards, map, and CSV export

## Setup

```bash
# Clone the repo
git clone https://github.com/bennystu/property-finder.git
cd property-finder

# Install dependencies (Python 3.9+)
pip install -r requirements.txt

# Run the app
streamlit run app.py
```

Open http://localhost:8501 in your browser.

## Usage

1. Click **Search** to load all listings
2. Use sidebar filters to narrow by price, bedrooms, or EPC rating
3. Expand any property card for score rationale and details
4. Click **View on Reeds Rains** to see the full listing
5. Download results as CSV

## Files

| File | Purpose |
|------|---------|
| `app.py` | Streamlit frontend — filters, results table, map |
| `sources.py` | Data fetching — Reeds Rains scraper, Land Registry SPARQL |
| `scorer.py` | Scoring engine — price, EPC, keyword signals |

## Extending

- **Add more agents:** Write a new `fetch_*` function in `sources.py` that returns a DataFrame with the same columns
- **Add Land Registry comparables:** The SPARQL query is ready in `sources.py` — just needs the endpoint to be available
- **Adjust scoring:** Edit weights and keywords in `scorer.py`

## Built with

- Python, Streamlit, BeautifulSoup, pandas
- Built in a single session using [Claude Code](https://claude.ai/code)
