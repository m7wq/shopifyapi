import json, os
from decimal import Decimal
import requests



def clean_shop(raw_shop: str) -> str:
    """Turn 'my-store' or 'https://my-store.myshopify.com/' into 'my-store.myshopify.com'."""
    shop = raw_shop.strip().lower()
    shop = shop.replace("https://", "").replace("http://", "").strip("/")
    if not shop.endswith(".myshopify.com"):
        shop = f"{shop}.myshopify.com"
    return shop


def get_access_token(client_id, client_secret, shop_address: str):



    r = requests.post(
        f"https://{clean_shop(shop_address)}/admin/oauth/access_token", data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }, timeout=30
    )
    if not r.ok:
        raise SystemExit(f"Login failed: {r.status_code} {r.text[:300]}")
    else:
        return r.json()["access_token"]


API = "2026-10"

class ShopifyAPI():
    def __init__(self, access_token, shop_address):
        self.access_token = access_token
        self.shop_address = clean_shop(shop_address)
        self.HEADERS = {"X-Shopify-Access-Token": access_token}

    def __fetch_all(self, name, fields):
        query = f"""query($after: String) {{
          {name}(first: 50, after: $after) {{
            nodes {{ {fields} }}
            pageInfo {{ hasNextPage endCursor }}
          }}
        }}"""
        items, after = [], None
        while True:
            r = requests.post(
                f"https://{self.shop_address}/admin/api/{API}/graphql.json",
                headers=self.HEADERS, timeout=30,
                json={"query": query, "variables": {"after": after}}
            )
            r.raise_for_status()
            body = r.json()
            if "errors" in body:
                raise SystemExit(body["errors"])
            page = body["data"][name]
            items += page["nodes"]
            if not page["pageInfo"]["hasNextPage"]:
                return items
            after = page["pageInfo"]["endCursor"]

    def __amount(order, field):
        return Decimal(order[field]["shopMoney"]["amount"])

    def get_products(self):
        return self.__fetch_all("products", """
            id title status totalInventory
            variants(first: 20) { nodes { sku price inventoryQuantity } }
            """)

    def get_orders(self):
        money = "{ shopMoney { amount currencyCode } }"
        orders = self.__fetch_all(
            "orders", f"""
            name createdAt cancelledAt test displayFinancialStatus
            currentTotalPriceSet {money}
            currentTotalTaxSet {money}
            currentShippingPriceSet {money}
        """
        )
        return orders

    def get_paid_orders(self):
        paid = [o for o in self.get_orders()
            if not o["test"] and not o["cancelledAt"]
               and o["displayFinancialStatus"] in ("PAID", "PARTIALLY_REFUNDED")]
        return paid

    def get_total_tax(self):
       return sum(self.__amount(o, "currentTotalTaxSet") for o in self.get_paid_orders())

    # With no discounts
    def get_revenue(self):
        return sum(self.__amount(o, "currentTotalPriceSet") for o in self.get_paid_orders())

    def get_currency(self):
        currency = (
            self.get_paid_orders()[0]["currentTotalPriceSet"]["shopMoney"]["currencyCode"] if self.get_paid_orders() else ""
        )
        return currency

    def get_profit(self):
        paid_orders = self.get_paid_orders()
        tax = sum(self.__amount(o, "currentTotalTaxSet") for o in paid_orders)
        shipping = sum(self.__amount(o, "currentShippingPriceSet") for o in paid_orders)
        revenue = sum(self.__amount(o, "currentTotalPriceSet") for o in paid_orders)
        return revenue - tax - shipping

