# Check Subscriber Subscriptions (ReCharge)

Checks a list of subscriber emails against the ReCharge API and reports subscription details.

## Setup

```bash
pip install -r requirements.txt
```

## Usage

1. Export your Google Sheet as a CSV file (File → Download → CSV)
2. Make sure the CSV has a column named `email` (or `Email`, `e-mail`, etc.)
3. Run the script:

```bash
python check_subscriptions.py subscribers.csv --api-token YOUR_RECHARGE_API_TOKEN
```

Or set the token as an environment variable:

```bash
export RECHARGE_API_TOKEN=your_token_here
python check_subscriptions.py subscribers.csv
```

The output CSV will be saved as `subscribers_results.csv` by default. Use `-o` to specify a different path:

```bash
python check_subscriptions.py subscribers.csv -o output.csv
```

## Output Columns

The output CSV contains all original columns plus:

| Column | Description |
|---|---|
| `total_subscriptions` | Total number of subscriptions for that customer |
| `active_subscriptions` | How many of those are currently active |
| `cancellation_dates` | Semicolon-separated cancellation dates for cancelled subscriptions (e.g. `2025-06-15; 2025-09-01`) |
