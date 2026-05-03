from __future__ import annotations

from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.data.ingestion import fetch_financials
from app.reports.render_json import render_json


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ticker", nargs="?", default="SAMPLE")
    parser.add_argument("--provider", default="sample")
    args = parser.parse_args()
    print(render_json(fetch_financials(args.ticker, args.provider)))

