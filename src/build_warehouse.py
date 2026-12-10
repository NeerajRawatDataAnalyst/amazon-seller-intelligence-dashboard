"""Load raw report files into SQLite, build the star schema and KPI marts.

    python src/build_warehouse.py

Creates warehouse/amazon_seller.db and exports BI-ready marts to
data/marts/<client_id>/ (Tableau for client_a, Power BI for client_b).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB = ROOT / "warehouse" / "amazon_seller.db"
MARTS = ROOT / "data" / "marts"

# Views / tables exported for the BI tools: (object, file name, optional filter)
EXPORTS = [
    ("mart_daily_sku_pnl", "daily_sku_pnl"),
    ("v_pnl_monthly", "pnl_monthly"),
    ("v_product_profitability", "product_profitability"),
    ("v_campaign_performance", "campaign_performance"),
    ("v_target_performance_l30", "keyword_performance_l30"),
    ("v_search_term_analysis", "search_term_analysis_l90"),
    ("v_tacos_monthly", "tacos_monthly"),
    ("v_inventory_health", "inventory_health"),
    ("v_listing_quality", "listing_quality"),
    ("v_missing_keywords", "missing_keywords"),
    ("v_keyword_rank_trend", "keyword_rank_trend"),
    ("v_competitor_price_gap", "competitor_price_gap"),
    ("v_sales_change_drivers", "sales_change_drivers"),
    ("v_returns_by_reason", "returns_by_reason_l90"),
    ("dim_product", "dim_product"),
    ("dim_date", "dim_date"),
]


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    return sqlite3.connect(DB)


def load_staging(con: sqlite3.Connection) -> None:
    names = sorted({p.stem for p in RAW.glob("*/*.csv")})
    for name in names:
        frames = [pd.read_csv(p) for p in sorted(RAW.glob(f"*/{name}.csv"))]
        df = pd.concat(frames, ignore_index=True)
        df.to_sql(f"stg_{name}", con, if_exists="replace", index=False)
        print(f"  stg_{name:<28} {len(df):>9,} rows")


def run_sql(con: sqlite3.Connection) -> None:
    for f in sorted((ROOT / "sql").glob("*.sql")):
        con.executescript(f.read_text())
        print(f"  ran {f.name}")


def export_marts(con: sqlite3.Connection) -> None:
    for client in pd.read_sql("SELECT client_id FROM dim_client", con).client_id:
        out = MARTS / client
        out.mkdir(parents=True, exist_ok=True)
        for obj, fname in EXPORTS:
            if obj == "dim_date":
                df = pd.read_sql("SELECT * FROM dim_date WHERE date_key BETWEEN '2025-12-01' AND '2027-02-28'", con)
            else:
                df = pd.read_sql(f"SELECT * FROM {obj} WHERE client_id = ?", con, params=(client,))
            df.to_csv(out / f"{fname}.csv", index=False)
    print(f"  exported {len(EXPORTS)} marts per client to {MARTS.relative_to(ROOT)}/")


def main() -> None:
    con = connect()
    print("Loading staging tables")
    load_staging(con)
    print("Building star schema and KPI layer")
    run_sql(con)
    export_marts(con)
    con.commit()
    con.close()


if __name__ == "__main__":
    main()
