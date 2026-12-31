import os
import random
import re
import time
from threading import Thread

from cryptography.fernet import Fernet
from dotenv import load_dotenv
from flask import Flask, abort, redirect, render_template, request, session, url_for, jsonify

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from google_auth_oauthlib.flow import Flow
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

import mailer
import verCodes

load_dotenv()

# --- Database Setup ---
cluster = os.getenv("MDB_CLUST")
client = MongoClient(cluster)
db = client.Users
usernames = db.names
names = db.mails  # Stores {encrypted_username: encrypted_email}
dbCount = client.WebView
counts = dbCount.Count
temp = db.temp
flet_auth_sessions = {}
result = []
correspondingEmails = []

# --- Flask & OAuth Setup ---
app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
app.permanent_session_lifetime = 3600
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

SCOPES = ["openid", "https://www.googleapis.com/auth/userinfo.email"]

if os.environ.get("FLASK_ENV") == "development":
    os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

f = Fernet(os.getenv("FERNET_KEY").encode())


def _build_flow(code_verifier: str | None = None) -> Flow:
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": os.environ["GOOGLE_CLIENT_ID"],
                "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=SCOPES,
    )
    flow.redirect_uri = url_for("callback", _external=True)
    if code_verifier:
        flow.code_verifier = code_verifier
    return flow


def username_exists(user: str) -> bool:
    existing = usernames.find_one(
        {"_id": {"$regex": f"^{re.escape(user)}$", "$options": "i"}},
        {"_id": 1},
    )
    if existing:
        return True

    user_lower = user.lower()
    if any(u.lower() == user_lower for u in verCodes.verPend.keys()):
        return True

    return False


def create_default_user_doc(user: str, passwd: str) -> dict:
    hashed_passwd = generate_password_hash(passwd)
    return {
        "_id": f"{user}",
        f"{user}": hashed_passwd,
        "wood": 50,
        "steel": {"type1": 0, "type2": 0, "type3": 0},
        "consumables": {
            "cotton": 0,
            "wool": 0,
            "silk": 0,
            "bamboo": 0,
            "tomato": 0,
            "onion": 0,
        },
        "metal": {"iron": 0, "tungsten": 0, "copper": 0},
        "plastic": 0,
        "money": 10000,
        "group": "None",
        "recipes": {
            "Wooden Planks": 0,
            "Wood Pulp": 0,
            "Paper": 0,
            "Bamboo Poles": 0,
            "Cotton Fabric": 0,
            "Woolen Yarn": 0,
            "Silk Cloth": 0,
            "Iron Nails": 0,
            "Iron Ingot": 0,
            "Copper Wire": 0,
            "Copper Coil": 0,
            "Plastic Casing": 0,
            "Plastic Pipes": 0,
            "Tungsten Filament": 0,
            "Steel Beam": 0,
            "Steel Sheet": 0,
            "High-Grade Alloy": 0,
            "Potato Chips": 0,
            "Tomato Sauce": 0,
            "Vegetable Stew": 0,
            "Insulated Cable": 0,
            "Wooden Chair": 0,
            "Bamboo Table": 0,
            "Cotton T-Shirt": 0,
            "Winter Sweater": 0,
            "Luxury Dress": 0,
            "Notebook": 0,
            "Light Bulb": 0,
            "Kitchen Knife": 0,
            "Cooking Pot": 0,
            "Power Tool": 0,
            "Cardboard Box": 0,
            "Silk Bedding": 0,
            "Wool Blanket": 0,
            "Plumbing Kit": 0,
            "Metal Shelving": 0,
            "Electric Fan": 0,
            "Packaged Meal": 0,
            "Gourmet Pasta Sauce": 0,
            "Alloy Wrench": 0,
            "Electric Motor": 0,
            "Reinforced Frame": 0,
            "Industrial Drill": 0,
            "Smart Appliance": 0,
            "Heavy Machinery": 0,
            "Dining Set": 0,
            "Designer Wardrobe": 0,
            "Office Desk Setup": 0,
            "Commercial Kitchen Kit": 0,
            "HVAC Unit": 0,
            "Portable Generator": 0,
            "Automated Conveyor": 0,
            "Luxury Bedroom Suite": 0,
            "Catering Food Pack": 0,
            "Industrial Water Pump": 0,
            "Workshop Toolset": 0,
            "High-Intensity Floodlight": 0,
            "Precision Lathe": 0,
            "Modular Prefab Cabin": 0,
            "Automated Factory Line": 0,
        },
        "valuations": {
            "January": 10000,
            "February": 10000,
            "March": 10000,
            "April": 10000,
            "May": 10000,
            "June": 10000,
            "July": 10000,
            "August": 10000,
            "September": 10000,
            "October": 10000,
            "November": 10000,
            "December": 10000,
        },
        "workers": 0,
    }


def refreshList():
    global result
    global correspondingEmails
    while True:
        l = []
        r = []
        for x in names.find():
            del x["_id"]
            for e in x.keys():
                if e != "e":
                    l.append(f.decrypt(x[e].encode("utf-8")).decode())
                    r.append(f.decrypt(e.encode("utf-8")).decode())
        result = r
        correspondingEmails = l
        time.sleep(1)

def find_user_by_email(target_email: str) -> str | None:
    target = target_email.strip().lower()
    for doc in names.find():
        for k, v in doc.items():
            if k in ("_id", "e") or not isinstance(v, str):
                continue
            try:
                decrypted_email = f.decrypt(v.encode("utf-8")).decode().strip().lower()
                if decrypted_email == target:
                    return f.decrypt(k.encode("utf-8")).decode()
            except Exception:
                continue
    return None
def main():
    global app
    @app.route("/login")
    def login():
        flet_token = request.args.get("flet_token")
        if flet_token:
            session["flet_token"] = flet_token

        flow = _build_flow()
        authorization_url, state = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="select_account",
        )
        session["oauth_state"] = state
        session["code_verifier"] = flow.code_verifier
        return redirect(authorization_url)

    @app.route("/callback")
    def callback():
        if "oauth_state" not in session:
            abort(403, description="Missing OAuth state")

        code_verifier = session.pop("code_verifier")
        flow = _build_flow(code_verifier=code_verifier)
        flow.state = session.pop("oauth_state")

        try:
            flow.fetch_token(authorization_response=request.url)
        except Exception as e:
            abort(500, description=f"Token exchange failed: {e}")

        try:
            id_info = google_id_token.verify_oauth2_token(
                flow.credentials.id_token,
                google_requests.Request(),
                audience=os.environ["GOOGLE_CLIENT_ID"],
                clock_skew_in_seconds=10,
            )
        except Exception as e:
            abort(500, description=f"ID token verification failed: {e}")

        email = id_info["email"].strip().lower()
        session.permanent = True
        session["email"] = email
        session["user_id"] = id_info["sub"]

        existing_user = find_user_by_email(email)
        flet_token = session.get("flet_token")

        if flet_token:
            if existing_user:
                session.pop("flet_token", None)
                flet_auth_sessions[flet_token] = {
                    "status": "ready",
                    "email": email,
                    "username": existing_user,
                }
                return "<h2>Google sign-in complete!</h2><p>You can close this tab and return to the app.</p>"

            return redirect(url_for("complete_registration"))

        # Normal web flow
        if existing_user:
            session["username"] = existing_user
            return render_template("registerAgainEmail.html", user=existing_user)

        return redirect(url_for("complete_registration"))
    @app.route("/flet-auth-status")
    def flet_auth_status():
        token = request.args.get("token", "")
        data = flet_auth_sessions.pop(token, None)
        if data:
            return jsonify(data)
        return jsonify({"status": "pending"})


    @app.route("/complete-registration", methods=["GET", "POST"])
    def complete_registration():
        email = session.get("email")
        if not email:
            return redirect(url_for("login"))

        if request.method == "POST":
            user = request.form["user"].strip()
            passwd = request.form["passwd"]

            if not user:
                return render_template(
                    "complete_registration.html",
                    email=email,
                    error="Username cannot be empty.",
                )
            if not re.fullmatch(r"\d{4}", passwd):
                return render_template(
                    "complete_registration.html",
                    email=email,
                    error="PIN must be exactly 4 digits.",
                )
            if username_exists(user):
                return render_template(
                    "complete_registration.html",
                    email=email,
                    error="Username is already taken.",
                )
            if find_user_by_email(email):
                return render_template("registerAgainEmail.html", user=user)

            try:
                usernames.insert_one(create_default_user_doc(user, passwd))
            except DuplicateKeyError:
                return render_template(
                    "complete_registration.html",
                    email=email,
                    error="Username is already taken.",
                )

            enc_user = f.encrypt(user.encode("utf-8")).decode()
            enc_email = f.encrypt(email.encode("utf-8")).decode()
            names.insert_one({enc_user: enc_email})

            result.append(user)
            correspondingEmails.append(email)
            mailer.send("regSuc", email, user)

            session["username"] = user

            flet_token = session.pop("flet_token", None)
            if flet_token:
                flet_auth_sessions[flet_token] = {
                    "status": "ready",
                    "email": email,
                    "username": user,
                }
                return "<h2>Registration complete!</h2><p>You can close this tab and return to the app.</p>"

            return render_template("veried.html", user=user.title())

        return render_template("complete_registration.html", email=email)

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"))

    # --- Existing Routes ---
    @app.route("/")
    def home():
        t = request.args.get("t", "")
        if t == "":
            return render_template("home.html")
        else:
            return render_template("home2.html")

    @app.route("/register")
    def my_form():
        return render_template("register.html")

    @app.route("/new")
    def count():
        red = request.args.get("red")
        t = request.args.get("t")
        r = counts.find_one({t: {"$exists": True}})
        d = counts.find_one({"count": {"$exists": True}})
        del d["_id"]
        del r["_id"]
        d["count"] += 1
        r[t] += 1
        counts.delete_one({"count": {"$exists": True}})
        counts.insert_one(d)
        counts.delete_one({t: {"$exists": True}})
        counts.insert_one(r)
        return redirect(f"{red}?t={t}")

    @app.route("/ana")
    def showCount():
        d = {}
        for x in counts.find():
            del x["_id"]
            for e in x.keys():
                d[e] = counts.find_one({e: {"$exists": True}})[e]
        return f"""<title>Analysis</title>{d}"""

    @app.route("/testing")
    def testingPage():
        return render_template("test.html")

    @app.route("/about")
    def aboutGame():
        return render_template("about.html")

    @app.route("/register", methods=["POST"])
    def my_form_post():
        mail = request.form["email"].lower()
        user = request.form["user"].strip()
        e = send(mail, user, "reg")
        if e["error"] == "Exist":
            return render_template("registerAgain.html", user=user)
        if e["error"] == "Email Exist":
            return render_template("registerAgainEmail.html", user=user)
        else:
            return redirect(url_for("veri", enc=e["usern"], user=user))

    def send(senderAdd, username, typ):
        global usern

        def send_email(recipients, username, typ, code=0):
            if typ == "reg":
                mailer.send("regCode", recipients, username, code)
            else:
                mailer.send("regSuc", recipients, username)
            print("Message sent!")

        if typ == "reg":
            username = username.strip()
            if username_exists(username):
                return {"error": "Exist"}
            elif senderAdd in correspondingEmails:
                return {"error": "Email Exist"}
            else:
                code = random.randint(100000, 999999)
                x = verCodes.verPend
                x[username] = code
                with open("verCodes.py", "w") as writeVer:
                    writeVer.write(f"verPend={x}")
                recipients = senderAdd
                result.append(username)
                usern = f.encrypt(username.encode("utf-8")).decode()
                senderAdd = f.encrypt(senderAdd.encode("utf-8")).decode()
                c = {f"{usern}": f"{senderAdd}"}
                temp.insert_one(c)
                send_email(recipients, username, "reg", code)
                return {"usern": usern, "error": "None"}
        elif typ == "codeVerd":
            send_email(senderAdd, username, "codeVerd")

    @app.route("/veri")
    def veri():
        return render_template(
            "veri.html",
            enc=request.args.get("enc"),
            user=request.args.get("user"),
        )

    @app.route("/veri", methods=["POST"])
    def veriPost():
        user = request.form["user"].strip()
        code = int(request.form["code"])
        passwd = request.form["passwd"]
        x = verCodes.verPend
        if x[user] == code:
            del x[user]
            with open("verCodes.py", "w") as writeVer:
                writeVer.write(f"verPend={x}")
            d = temp.find_one({f"{usern}": {"$exists": True}})
            mail = f.decrypt(d[usern]).decode("utf-8")

            try:
                usernames.insert_one(create_default_user_doc(user, passwd))
            except DuplicateKeyError:
                return render_template("registerAgain.html", user=user)

            send(mail, user, "codeVerd")
            names.insert_one(d)
            temp.delete_one(d)
            return render_template("veried.html", user=user.title())
        else:
            return "Code was wrong"


def j():
    while True:
        t = names.find_one({"_id": "up"})
        print(t["e"])
        time.sleep(20)


if __name__ != "__main__":
    t1 = Thread(target=j, daemon=True)
    t1.start()
    t2 = Thread(target=refreshList, daemon=True)
    t2.start()
    main()
else:
    t1 = Thread(target=j, daemon=True)
    t1.start()
    t2 = Thread(target=refreshList, daemon=True)
    t2.start()
    main()
    app.run(debug=True)