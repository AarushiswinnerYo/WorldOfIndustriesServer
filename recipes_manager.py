import math
from flask import request, redirect, url_for, render_template

RAW_MATERIALS = [
    "Wood",
    "Steel Type 1",
    "Steel Type 2",
    "Steel Type 3",
    "Cotton",
    "Wool",
    "Silk",
    "Bamboo",
    "Tomato",
    "Onion",
    "Potato",
    "Iron",
    "Tungsten",
    "Copper",
    "Plastic",
]

PER_PAGE = 10


# --- Database Helper Functions ---

def get_all_recipes(recipes_col):
    return list(recipes_col.find().sort([("tier", 1), ("_id", 1)]))


def upsert_recipe(recipes_col, product_name, tier, requirements):
    recipes_col.update_one(
        {"_id": product_name},
        {"$set": {"tier": tier, "requirements": requirements}},
        upsert=True,
    )


def remove_recipe(recipes_col, recipe_id):
    recipes_col.delete_one({"_id": recipe_id})


# --- Route Handler Functions ---

def render_recipes_page(recipes_col):
    all_recipes = get_all_recipes(recipes_col)
    total_recipes = len(all_recipes)
    total_pages = max(1, math.ceil(total_recipes / PER_PAGE))

    page = request.args.get("page", 1, type=int)
    page = max(1, min(page, total_pages))

    start = (page - 1) * PER_PAGE
    paginated_recipes = all_recipes[start : start + PER_PAGE]
    msg = request.args.get("msg")

    return render_template(
        "recipes.html",
        recipes=paginated_recipes,
        all_recipes=all_recipes,
        raw_materials=RAW_MATERIALS,
        page=page,
        total_pages=total_pages,
        total_recipes=total_recipes,
        msg=msg,
    )


def handle_add_recipe(recipes_col):
    product_name = request.form.get("product_name", "").strip()
    tier = request.form.get("tier", "Tier 1").strip()
    req_names = request.form.getlist("req_name[]")
    req_amounts = request.form.getlist("req_amount[]")

    requirements = [
        {"item": name.strip(), "amount": int(amt)}
        for name, amt in zip(req_names, req_amounts)
        if name.strip() and amt.isdigit()
    ]

    if not product_name or not requirements:
        return redirect(url_for("recipes_page", msg="Product name and at least one valid requirement are required."))

    upsert_recipe(recipes_col, product_name, tier, requirements)
    return redirect(url_for("recipes_page", msg=f"Saved '{product_name}' to MongoDB."))


def handle_delete_recipe(recipes_col, recipe_id):
    page = request.form.get("page", 1, type=int)
    remove_recipe(recipes_col, recipe_id)
    return redirect(url_for("recipes_page", page=page, msg=f"Deleted '{recipe_id}'."))