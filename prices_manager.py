from flask import request, redirect, url_for, render_template


# --- Database Helper Functions ---

def get_price_docs(price_col):
    crafting_doc = price_col.find_one({"_id": "craftingprices"}) or {}
    sell_doc = price_col.find_one({"_id": "sellrecipe"}) or {}
    # Remove _id so only product -> price mappings remain
    crafting_doc.pop("_id", None)
    sell_doc.pop("_id", None)
    return crafting_doc, sell_doc


def upsert_prices(price_col, product_name, crafting_price, selling_price):
    price_col.update_one(
        {"_id": "craftingprices"},
        {"$set": {product_name: crafting_price}},
        upsert=True,
    )
    price_col.update_one(
        {"_id": "sellrecipe"},
        {"$set": {product_name: selling_price}},
        upsert=True,
    )


def remove_prices(price_col, product_name):
    price_col.update_one(
        {"_id": "craftingprices"},
        {"$unset": {product_name: ""}},
    )
    price_col.update_one(
        {"_id": "sellrecipe"},
        {"$unset": {product_name: ""}},
    )


# --- Route Handler Functions ---

def render_prices_page(recipes_col, price_col):
    recipes = list(recipes_col.find().sort([("tier", 1), ("_id", 1)]))
    tier_map = {r["_id"]: r.get("tier", "Tier 1") for r in recipes}

    crafting_doc, sell_doc = get_price_docs(price_col)
    priced_set = set(crafting_doc.keys()) | set(sell_doc.keys())
    all_priced_names = sorted(priced_set)

    # Only show recipes that don't have prices yet
    remaining_recipes = [r for r in recipes if r["_id"] not in priced_set]

    priced_items = [
        {
            "name": name,
            "tier": tier_map.get(name, ""),
            "crafting_price": crafting_doc.get(name, "-"),
            "selling_price": sell_doc.get(name, "-"),
        }
        for name in all_priced_names
    ]

    msg = request.args.get("msg")
    return render_template(
        "prices.html",
        recipes=remaining_recipes,
        priced_items=priced_items,
        msg=msg,
    )

def handle_save_price(price_col):
    product_name = request.form.get("product_name", "").strip()
    crafting_raw = request.form.get("crafting_price", "").strip()
    selling_raw = request.form.get("selling_price", "").strip()

    if not product_name or not crafting_raw.isdigit() or not selling_raw.isdigit():
        return redirect(url_for("prices_page", msg="Please select a recipe and enter valid numeric prices."))

    upsert_prices(price_col, product_name, int(crafting_raw), int(selling_raw))
    return redirect(url_for("prices_page", msg=f"Saved prices for '{product_name}' in Price collection."))

def render_edit_prices_page(recipes_col, price_col):
    recipes = list(recipes_col.find().sort([("tier", 1), ("_id", 1)]))
    tier_map = {r["_id"]: r.get("tier", "Tier 1") for r in recipes}

    crafting_doc, sell_doc = get_price_docs(price_col)
    all_priced_names = sorted(set(crafting_doc.keys()) | set(sell_doc.keys()))

    priced_items = [
        {
            "name": name,
            "tier": tier_map.get(name, ""),
            "crafting_price": crafting_doc.get(name, 0),
            "selling_price": sell_doc.get(name, 0),
        }
        for name in all_priced_names
    ]

    msg = request.args.get("msg")
    return render_template(
        "edit_prices.html",
        priced_items=priced_items,
        msg=msg,
    )


def handle_update_price(price_col, product_name):
    crafting_raw = request.form.get("crafting_price", "").strip()
    selling_raw = request.form.get("selling_price", "").strip()

    if not crafting_raw.isdigit() or not selling_raw.isdigit():
        return redirect(url_for("edit_prices_page", msg=f"Invalid price values for '{product_name}'."))

    upsert_prices(price_col, product_name, int(crafting_raw), int(selling_raw))
    return redirect(url_for("edit_prices_page", msg=f"Updated prices for '{product_name}'."))

def handle_delete_price(price_col, product_name):
    remove_prices(price_col, product_name)
    return redirect(url_for("prices_page", msg=f"Removed prices for '{product_name}'."))