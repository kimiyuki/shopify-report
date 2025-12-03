import argparse
import json
import os
import sys
from pathlib import Path

import shopify
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def _require_env(name: str, *, alt: str | None = None) -> str:
    """
    環境変数の取得。altが指定されていればそちらもフォールバックとして許可する。
    """
    value = os.getenv(name)
    if not value and alt:
        value = os.getenv(alt)
    if not value:
        missing = f"{name}" if not alt else f"{name} または {alt}"
        raise RuntimeError(f"環境変数 {missing} が設定されていません。")
    return value


SHOP_DOMAIN = _require_env("SHOP_DOMAIN")
ACCESS_TOKEN = _require_env("ACCESS_TOKEN", alt="SHOPIFY_ACCESS_TOKEN")
API_VERSION = os.getenv("SHOPIFY_API_VERSION", "2025-10")

DEFAULT_QUERIES_DIR = ROOT / "src" / "queries"


def run() -> None:
    parser = argparse.ArgumentParser(description="Run a ShopifyQL query from file.")
    parser.add_argument(
        "--query",
        "-q",
        required=True,
        help="ShopifyQLクエリファイルへのパス（例: src/queries/socialSessions.query）",
    )
    args = parser.parse_args()

    query_path = Path(args.query)
    if not query_path.is_absolute():
        root_based = (ROOT / query_path).resolve()
        queries_based = (DEFAULT_QUERIES_DIR / query_path.name).resolve()
        if root_based.exists():
            query_path = root_based
        else:
            query_path = queries_based

    if not query_path.exists():
        raise FileNotFoundError(f"クエリファイルが見つかりません: {query_path}")

    shopifyql = query_path.read_text(encoding="utf-8").strip()
    if not shopifyql:
        raise RuntimeError(f"クエリファイルが空です: {query_path}")

    graphql = """
    query RunShopifyQL($query: String!) {
      shopifyqlQuery(query: $query) {
        tableData {
          columns { name dataType displayName }
          rows
        }
        parseErrors
      }
    }
    """

    # temp() ensures the session is activated and cleaned up automatically
    with shopify.Session.temp(SHOP_DOMAIN, API_VERSION, ACCESS_TOKEN):
        raw = shopify.GraphQL().execute(graphql, variables={"query": shopifyql})
        if isinstance(raw, str):
            try:
                response = json.loads(raw)
            except json.JSONDecodeError:
                print(raw)
                sys.exit(1)
        else:
            response = raw

        errors = response.get("errors") or []
        if errors:
            print("GraphQLエラー:")
            for err in errors:
                msg = err.get("message", "")
                code = err.get("extensions", {}).get("code")
                required = err.get("extensions", {}).get("requiredAccess")
                print(f"- {code or 'UNKNOWN'}: {msg}")
                if required:
                    print(f"  必要なアクセス権: {required}")
            sys.exit(1)

        body = response.get("data", {}).get("shopifyqlQuery")
        if not body:
            print(response)
            sys.exit(1)

        parse_errors = body.get("parseErrors")
        if parse_errors:
            print("ShopifyQLパースエラー:")
            if isinstance(parse_errors, list):
                for msg in parse_errors:
                    print(f"- {msg}")
            else:
                print(parse_errors)
            sys.exit(1)

        print(json.dumps(body, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
