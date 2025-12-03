"""CLI entrypoint for sales-location analysis.

.env 例:
  SHOP_DOMAIN=your-store.myshopify.com
  SHOPIFY_API_VERSION=2024-01
  SHOPIFY_ACCESS_TOKEN=shpat_xxx

使い方 (uv):
  uv run python -m src.sales_location --from 2025-09-01 --status any --max-pages 5
"""

import argparse
import os
import sys
from pathlib import Path
from datetime import datetime

import pandas as pd
import requests

# optional: load .env if python-dotenv is installed
try:  # pragma: no cover - optional dependency
    from dotenv import load_dotenv
except ModuleNotFoundError:  # pragma: no cover
    load_dotenv = None

# ローカルモジュールへのパスを追加
ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "src"))

from shopify_data import (  # noqa: E402
    SHOP_DOMAIN,
    compute_inventory_weeks,
    fetch_inventory_levels_df,
    fetch_locations_df,
    fetch_order_lines_df,
    fetch_orders_df,
    fetch_products_variants_df,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Shopify sales & inventory weeks analyzer")
    parser.add_argument("--from", dest="created_at_min", help="開始日 YYYY-MM-DD", required=True)
    parser.add_argument("--to", dest="created_at_max", help="終了日 YYYY-MM-DD", default=None)
    parser.add_argument("--status", default="any", help="Order status (default:any)")
    parser.add_argument("--financial-status", dest="financial_status", default="paid")
    parser.add_argument("--lookback-days", dest="lookback_days", type=int, default=56)
    parser.add_argument("--max-pages", dest="max_pages", type=int, default=10)
    parser.add_argument("--head", dest="head", type=int, default=10, help="表示する先頭行数")
    return parser.parse_args()


def ensure_env():
    """Optionally load .env and validate required variables."""
    if load_dotenv:
        load_dotenv(ROOT / ".env")
    missing = []
    for key in ["SHOP_DOMAIN", "SHOPIFY_ACCESS_TOKEN"]:
        if not os.getenv(key):
            missing.append(key)
    if missing:
        raise SystemExit(f"環境変数が足りません: {', '.join(missing)} (.env に設定してください)")


def main():
    args = parse_args()
    ensure_env()

    try:
        orders_df = fetch_orders_df(
            created_at_min=args.created_at_min,
            created_at_max=args.created_at_max,
            status=args.status,
            financial_status=args.financial_status,
            max_pages=args.max_pages,
        )
    except requests.HTTPError as e:
        print("API呼び出しでエラーが発生しました (orders)")
        print(e)
        print("\n確認ポイント: SHOP_DOMAIN, SHOPIFY_ACCESS_TOKEN, SHOPIFY_API_VERSION/API_VERSION の誤りや権限不足をチェックしてください。")
        sys.exit(1)

    print("orders_df", orders_df.shape)

    order_lines_df = fetch_order_lines_df(orders_df)
    print("order_lines_df", order_lines_df.shape)

    # CSV出力 (out/YYYYMMDD-HHmm.csv)
    ts = datetime.now().strftime("%Y%m%d-%H%M")

    # order_lines_df 出力
    out_dir = ROOT / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{ts}.csv"
    order_lines_df.to_csv(out_path, index=False)
    print(f"order_lines_df を CSV 出力: {out_path}")

    locations_df = fetch_locations_df()
    print("locations_df", locations_df[["id", "name"]])

    inv_levels_df = fetch_inventory_levels_df(location_ids=locations_df["id"].tolist())
    print("inv_levels_df", inv_levels_df.shape)

    inv_weeks_df = compute_inventory_weeks(
        order_lines_df=order_lines_df,
        inventory_levels_df=inv_levels_df,
        lookback_days=args.lookback_days,
    )

    # SKU や商品リンク付与
    variants_df = fetch_products_variants_df()
    if not variants_df.empty:
        cols = [
            "inventory_item_id",
            "sku",
            "product_id",
            "variant_id",
            "product_handle",
            "product_title",
            "variant_title",
        ]
        inv_weeks_df = inv_weeks_df.merge(
            variants_df[cols],
            on="inventory_item_id",
            how="left",
        )
        # 管理画面URL（商品/バリアント）
        admin_base = f"https://{SHOP_DOMAIN}/admin/products"
        inv_weeks_df["admin_product_url"] = inv_weeks_df["product_id"].apply(
            lambda pid: f"{admin_base}/{int(pid)}" if pd.notna(pid) else None
        )
        inv_weeks_df["admin_variant_url"] = inv_weeks_df.apply(
            lambda r: (
                f"{admin_base}/{int(r['product_id'])}/variants/{int(r['variant_id'])}"
                if pd.notna(r.get("product_id")) and pd.notna(r.get("variant_id"))
                else None
            ),
            axis=1,
        )

    pd.set_option("display.max_columns", 50)
    print(inv_weeks_df.head(args.head))

    # inv_weeks_df 出力 (out/inv_weeks_df/YYYYMMDD-HHmm.csv)
    inv_dir = out_dir / "inv_weeks_df"
    inv_dir.mkdir(parents=True, exist_ok=True)
    inv_path = inv_dir / f"{ts}.csv"
    inv_weeks_df.to_csv(inv_path, index=False)
    print(f"inv_weeks_df を CSV 出力: {inv_path}")


if __name__ == "__main__":
    main()
