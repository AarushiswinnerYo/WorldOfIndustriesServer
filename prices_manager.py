from flask import request, redirect, url_for, render_template


# --- Database Helper Functions ---

RAW_PRICE_MAP = {
    "Wood": ("wood", 26),
    "Steel Type 1": ("steel.type1", 10),
    "Steel Type 2": ("steel.type2", 55),
    "Steel Type 3": ("steel.type3", 70),
    "Cotton": ("consumables.cotton", 80),
    "Wool": ("consumables.wool", 80),
    "Silk": ("consumables.silk", 85),
    "Bamboo": ("consumables.bamboo", 90),
    "Tomato": ("consumables.tomato", 20),
    "Onion": ("consumables.onion", 15),
    "Potato": ("consumables.potato", 26),
    "Iron": ("metal.iron", 80),
    "Tungsten": ("metal.tungsten", 150),
    "Copper": ("metal.copper", 65),
    "Plastic": ("plastic", 15),
}
CRAFT_FEE_RATE = {"Tier 1": 0.10, "Tier 2": 0.15, "Tier 3": 0.20}
PROFIT_MARGIN = {"Tier 1": 1.20, "Tier 2": 1.25, "Tier 3": 1.30}


def _round_to_5(value):
    return int(round(value / 5.0) * 5)


def recalculate_all_prices(recipes_col, price_col, raw_prices):
    """Recalculate crafting & selling prices for every recipe and save to MongoDB."""
    all_recipes = list(recipes_col.find())
    recipe_map = {r["_id"]: r for r in all_recipes}

    # Case-insensitive lookup for raw materials
    raw_lookup = {k.lower(): v for k, v in raw_prices.items()}

    computed_sell = {}
    computed_craft = {}
    visiting = set()

    def get_item_value(item_name):
        if item_name.lower() in raw_lookup:
            return raw_lookup[item_name.lower()]
        if item_name in computed_sell:
            return computed_sell[item_name]
        if item_name not in recipe_map or item_name in visiting:
            return 0

        visiting.add(item_name)
        recipe = recipe_map[item_name]
        tier = recipe.get("tier", "Tier 1")

        # Sum cost of all direct ingredients
        ingredient_cost = sum(
            get_item_value(req["item"]) * int(req["amount"])
            for req in recipe.get("requirements", [])
        )

        # Crafting Price = additional manufacturing fee
        fee_rate = CRAFT_FEE_RATE.get(tier, 0.10)
        craft_fee = max(5, _round_to_5(ingredient_cost * fee_rate))

        # Selling Price = (ingredient cost + crafting fee) * tier margin
        total_cost = ingredient_cost + craft_fee
        margin = PROFIT_MARGIN.get(tier, 1.20)
        sell_price = _round_to_5(total_cost * margin)
        if sell_price <= total_cost:
            sell_price = total_cost + 5

        computed_craft[item_name] = craft_fee
        computed_sell[item_name] = sell_price
        visiting.remove(item_name)
        return sell_price

    for prod_name in recipe_map:
        get_item_value(prod_name)

    if computed_craft:
        price_col.update_one(
            {"_id": "craftingprices"},
            {"$set": computed_craft},
            upsert=True,
        )
    if computed_sell:
        price_col.update_one(
            {"_id": "sellrecipe"},
            {"$set": computed_sell},
            upsert=True,
        )

    return len(computed_sell)


def _get_nested(doc, path, default):
    val = doc
    for key in path.split("."):
        if isinstance(val, dict) and key in val:
            val = val[key]
        else:
            return default
    return val


def load_raw_buy_prices(price_col):
    buy_doc = price_col.find_one({"_id": "buyprices"}) or {}
    return {
        mat: _get_nested(buy_doc, path, default_val)
        for mat, (path, default_val) in RAW_PRICE_MAP.items()
    }


def render_auto_prices_page(price_col):
    current_raw = load_raw_buy_prices(price_col)
    msg = request.args.get("msg")
    return render_template("auto_prices.html", raw_prices=current_raw, msg=msg)


def handle_auto_update_prices(recipes_col, price_col):
    new_raw_prices = {}
    mongo_updates = {}

    for mat, (path, _) in RAW_PRICE_MAP.items():
        val = request.form.get(mat, "").strip()
        if not val.isdigit():
            return redirect(url_for("auto_prices_page", msg=f"Invalid price entered for '{mat}'."))
        price_int = int(val)
        new_raw_prices[mat] = price_int
        mongo_updates[path] = price_int

    # Update the nested "buyprices" document in the Price collection
    price_col.update_one(
        {"_id": "buyprices"},
        {"$set": mongo_updates},
        upsert=True,
    )

    # Recalculate and update "craftingprices" and "sellrecipe"
    updated_count = recalculate_all_prices(recipes_col, price_col, new_raw_prices)
    return redirect(
        url_for(
            "auto_prices_page",
            msg=f"Updated 'buyprices' and recalculated {updated_count} recipes in 'craftingprices' & 'sellrecipe'.",
        )
    )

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