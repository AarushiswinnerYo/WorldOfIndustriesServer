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
    recipes = get_all_recipes(recipes_col)
    msg = request.args.get("msg")
    return render_template(
        "recipes.html",
        recipes=recipes,
        raw_materials=RAW_MATERIALS,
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
    remove_recipe(recipes_col, recipe_id)
    return redirect(url_for("recipes_page", msg=f"Deleted '{recipe_id}'."))