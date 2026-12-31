import secrets
from flask import Flask, redirect, render_template, request
import requests

from shopify import ShopifyAPI

CLIENT_ID = "9962026f3c5cf8042d7cbb6182d4f50a"
CLIENT_SECRET = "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"
SCOPES = "read_products,read_orders"
REDIRECT_URI = "http://localhost:5000/shopify-callback"
API_VERSION = "2026-10"

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)

STATES = {}
TOKENS = {}


def normalize_shop(raw: str) -> str:
    shop = raw.strip().lower()
    shop = shop.replace("https://", "").replace("http://", "").strip("/")
    if not shop:
        return ""
    if not shop.endswith(".myshopify.com"):
        shop = f"{shop}.myshopify.com"
    return shop


@app.route("/")
def home():
    return render_template("base.html")


@app.route("/connect-shopify", methods=["POST"])
def connect_shopify():
    raw_shop = request.form.get("shop", "")
    shop = normalize_shop(raw_shop)
    if not shop:
        return "Store name is required.", 400

    state = secrets.token_urlsafe(16)
    STATES[state] = shop

    auth_url = (
        f"https://{shop}/admin/oauth/authorize"
        f"?client_id={CLIENT_ID}"
        f"&scope={SCOPES}"
        f"&redirect_uri={REDIRECT_URI}"
        f"&state={state}"
    )

    print("AUTH URL:", auth_url)

    return redirect(auth_url)


@app.route("/shopify-callback")
def callback():
    shop = request.args.get("shop", "")
    state = request.args.get("state", "")
    code = request.args.get("code", "")

    if not code or not shop or STATES.get(state) != shop:
        return "Invalid or expired OAuth request.", 400
    del STATES[state]

    token_res = requests.post(
        f"https://{shop}/admin/oauth/access_token",
        json={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "code": code,
        },
        timeout=30,
    )
    token_res.raise_for_status()
    access_token = token_res.json()["access_token"]
    TOKENS[shop] = access_token

    return render_template("home.html", shop=shop)


@app.route("/show-products", methods=["GET"])
def show_products():
    raw_shop = request.args.get("shop", "")
    shop = normalize_shop(raw_shop)
    if not shop:
        return "Missing shop parameter.", 400

    token = TOKENS.get(shop)
    if not token:
        return "Store not connected.", 404


    products = ShopifyAPI(token, shop).get_products()
    return render_template("show_products.html", shop=shop, products=products)


if __name__ == "__main__":
    app.run(debug=True)
