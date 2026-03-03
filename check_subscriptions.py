#!/usr/bin/env python3
"""
Check ReCharge subscriptions for a list of subscriber emails.

Reads a CSV with an email column, queries the ReCharge API for each email,
and outputs a CSV with subscription details appended.
"""

import argparse
import csv
import os
import sys
import time

import requests
from tqdm import tqdm

API_BASE = "https://api.rechargeapps.com"
API_VERSION = "2021-11"
MAX_RETRIES = 5
BASE_DELAY = 1.5  # seconds between requests to stay under rate limits

EMAIL_COLUMN_VARIANTS = {"email", "e-mail", "email_address", "emailaddress", "subscriber_email"}


def find_email_column(headers):
    """Find the email column in the CSV headers (case-insensitive)."""
    for header in headers:
        if header.strip().lower().replace(" ", "_").replace("-", "_") in EMAIL_COLUMN_VARIANTS:
            return header
    return None


def api_get(session, endpoint, params=None):
    """Make a GET request to the ReCharge API with retry on 429."""
    url = f"{API_BASE}{endpoint}"
    for attempt in range(MAX_RETRIES):
        resp = session.get(url, params=params)
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", 2 ** (attempt + 1)))
            time.sleep(retry_after)
            continue
        resp.raise_for_status()
        return resp.json()
    resp.raise_for_status()
    return resp.json()


def get_customer_by_email(session, email):
    """Look up a ReCharge customer by email. Returns customer dict or None."""
    data = api_get(session, "/customers", params={"email": email})
    customers = data.get("customers", [])
    if customers:
        return customers[0]
    return None


def get_all_subscriptions(session, customer_id):
    """Fetch all subscriptions for a customer, handling pagination."""
    subscriptions = []
    cursor = None
    while True:
        params = {"customer_id": customer_id, "limit": 250}
        if cursor:
            params["cursor"] = cursor
        data = api_get(session, "/subscriptions", params=params)
        subscriptions.extend(data.get("subscriptions", []))
        # Check for next page
        next_cursor = data.get("next_cursor")
        if not next_cursor:
            break
        cursor = next_cursor
    return subscriptions


def check_email(session, email):
    """
    Check subscriptions for a single email.
    Returns (total_subscriptions, active_subscriptions, cancellation_dates_str).
    """
    customer = get_customer_by_email(session, email)
    if not customer:
        return (0, 0, "")

    customer_id = customer["id"]
    subscriptions = get_all_subscriptions(session, customer_id)

    total = len(subscriptions)
    active = sum(1 for s in subscriptions if s.get("status", "").upper() == "ACTIVE")

    cancellation_dates = []
    for s in subscriptions:
        if s.get("status", "").upper() == "CANCELLED" and s.get("cancelled_at"):
            # Extract just the date portion
            cancelled_at = s["cancelled_at"]
            if "T" in cancelled_at:
                cancelled_at = cancelled_at.split("T")[0]
            cancellation_dates.append(cancelled_at)

    cancellation_dates.sort()
    return (total, active, "; ".join(cancellation_dates))


def main():
    parser = argparse.ArgumentParser(
        description="Check ReCharge subscriptions for subscriber emails from a CSV."
    )
    parser.add_argument("input_csv", help="Path to the input CSV file (must have an email column)")
    parser.add_argument(
        "--api-token",
        default=os.environ.get("RECHARGE_API_TOKEN"),
        help="ReCharge API token (or set RECHARGE_API_TOKEN env var)",
    )
    parser.add_argument(
        "-o", "--output",
        default=None,
        help="Output CSV path (default: input filename with _results suffix)",
    )
    args = parser.parse_args()

    if not args.api_token:
        print("Error: ReCharge API token is required.", file=sys.stderr)
        print("Pass it via --api-token or set the RECHARGE_API_TOKEN env var.", file=sys.stderr)
        sys.exit(1)

    # Default output filename
    if args.output is None:
        base, ext = os.path.splitext(args.input_csv)
        args.output = f"{base}_results{ext}"

    # Set up HTTP session
    session = requests.Session()
    session.headers.update({
        "X-Recharge-Access-Token": args.api_token,
        "X-Recharge-Version": API_VERSION,
        "Accept": "application/json",
    })

    # Read input CSV
    with open(args.input_csv, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames
        if not headers:
            print("Error: CSV file appears to be empty.", file=sys.stderr)
            sys.exit(1)

        email_col = find_email_column(headers)
        if not email_col:
            print(f"Error: Could not find an email column in: {headers}", file=sys.stderr)
            print(f"Expected one of: {sorted(EMAIL_COLUMN_VARIANTS)}", file=sys.stderr)
            sys.exit(1)

        rows = list(reader)

    print(f"Found {len(rows)} rows, email column: '{email_col}'")
    print(f"Output will be written to: {args.output}")

    # Cache results to avoid duplicate lookups
    cache = {}
    results = []

    for row in tqdm(rows, desc="Checking subscriptions"):
        email = row[email_col].strip().lower()

        if email in cache:
            total, active, cancel_dates = cache[email]
        else:
            try:
                total, active, cancel_dates = check_email(session, email)
                cache[email] = (total, active, cancel_dates)
            except requests.exceptions.HTTPError as e:
                print(f"\nAPI error for {email}: {e}", file=sys.stderr)
                total, active, cancel_dates = ("ERROR", "ERROR", "ERROR")
            time.sleep(BASE_DELAY)

        row["total_subscriptions"] = total
        row["active_subscriptions"] = active
        row["cancellation_dates"] = cancel_dates
        results.append(row)

    # Write output CSV
    output_headers = list(headers) + ["total_subscriptions", "active_subscriptions", "cancellation_dates"]
    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=output_headers)
        writer.writeheader()
        writer.writerows(results)

    # Summary
    cached_emails = {e for e, v in cache.items() if v != ("ERROR", "ERROR", "ERROR")}
    found = sum(1 for e in cached_emails if cache[e][0] > 0)
    with_active = sum(1 for e in cached_emails if cache[e][1] > 0)
    print(f"\nDone! Results written to {args.output}")
    print(f"  Unique emails checked: {len(cache)}")
    print(f"  Found in ReCharge:     {found}")
    print(f"  With active subs:      {with_active}")


if __name__ == "__main__":
    main()
