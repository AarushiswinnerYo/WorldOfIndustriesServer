from flask import Flask, request, render_template, redirect, url_for
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import random
import time
import verCodes
from cryptography.fernet import Fernet
import hashlib
from threading import Thread
from pymongo import MongoClient
import verEmails
import requests
import os
import mailer
from recipes_manager import (
    render_recipes_page,
    handle_add_recipe,
    handle_delete_recipe,
)
from prices_manager import (
    render_prices_page,
    handle_save_price,
    handle_delete_price,
    render_edit_prices_page,
    handle_update_price,
    render_auto_prices_page,
    handle_auto_update_prices,
)

cluster=os.getenv("MDB_CLUST")
client=MongoClient(cluster)
db=client.Users
usernames=db.names
names=db.mails
dbCount=client.WebView
counts=dbCount.Count
temp=db.temp
result=[]
correspondingEmails=[]
recipes_col = client["Users"]["rawMaterialsToRecipes"]
price_col = client["Users"]["Price"]

app = Flask(__name__)
f=Fernet(os.getenv("FERNET_KEY").encode())
def refreshList():
    global result
    global correspondingEmails
    while True:
        l=[]
        r=[]
        for x in names.find():
            del x['_id']
            for e in x.keys():
                if e!="e":
                    l.append(f.decrypt(x[e].encode('utf-8')).decode())
                    r.append(f.decrypt(e.encode('utf-8')).decode())
                else:
                    pass
        result=r
        correspondingEmails=l
        time.sleep(1)

def main():
    global app

    @app.route('/')
    def home():
        t=request.args.get("t","")
        if t=="":
             return render_template('home.html')
        else:
             return render_template('home2.html')

    @app.route('/register')
    def my_form():
        return render_template('register.html')
    @app.route("/recipes", methods=["GET"])
    def recipes_page():
        return render_recipes_page(recipes_col)


    @app.route("/recipes/add", methods=["POST"])
    def add_recipe():
        return handle_add_recipe(recipes_col)


    @app.route("/recipes/delete/<path:recipe_id>", methods=["POST"])
    def delete_recipe(recipe_id):
        return handle_delete_recipe(recipes_col, recipe_id)
    @app.route('/new')
    def count():
        red=request.args.get('red')
        t=request.args.get('t')
        r=counts.find_one({t:{"$exists":True}})
        d=counts.find_one({"count":{'$exists': True}})
        del d['_id']
        del r['_id']
        q=d['count']
        m=r[t]
        m+=1
        q+=1
        d['count']=q
        r[t]=m
        counts.delete_one({"count":{'$exists': True}})
        counts.insert_one(d)
        counts.delete_one({t:{'$exists': True}})
        counts.insert_one(r)
        return redirect(f"{red}?t={t}")
    @app.route('/ana')
    def showCount():
        d={}
        for x in counts.find():
            del x['_id']
            for e in x.keys():
                  d[e]=counts.find_one({e:{'$exists': True}})[e]
        return f"""<title>Analysis</title>{d}"""
    @app.route('/testing')
    def testingPage():
        return render_template("test.html")
    @app.route('/about')
    def aboutGame():
        return render_template("about.html")
    @app.route("/prices", methods=["GET"])
    def prices_page():
        return render_prices_page(recipes_col, price_col)
    @app.route("/prices/save", methods=["POST"])
    def save_price():
        return handle_save_price(price_col)
    @app.route("/prices/delete/<path:product_name>", methods=["POST"])
    def delete_price(product_name):
        return handle_delete_price(price_col, product_name)
    @app.route("/prices/edit", methods=["GET"])
    def edit_prices_page():
        return render_edit_prices_page(recipes_col, price_col)


    @app.route("/prices/update/<path:product_name>", methods=["POST"])
    def update_price(product_name):
        return handle_update_price(price_col, product_name)
    @app.route('/register', methods=['POST'])
    def my_form_post():
        mail = request.form['email']
        user=request.form['user']
        mail = mail.lower()
        e=send(mail, user, "reg")
        if e["error"]=="Exist":
            return render_template("registerAgain.html", user=user)
        if e["error"]=="Email Exist":
            return render_template("registerAgainEmail.html", user=user)
        else:
            return redirect(url_for("veri", enc=e["usern"], user=user))

    def send(senderAdd, username, typ):
        global usern
        def send_email(recipients, username, typ, code=0):
            if typ=="reg":
                mailer.send("regCode", recipients, username, code)
            else:
                mailer.send("regSuc", recipients, username)
            print("Message sent!")
        if typ=="reg":
            if username in result:
                return {"error": "Exist"}
            elif senderAdd in correspondingEmails:
                return {"error": "Email Exist"}
            else:
                code=random.randint(100000,999999)
                x=verCodes.verPend
                x[username]=code
                with open("verCodes.py", "w") as writeVer:
                        writeVer.write(f"verPend={x}")
                recipients = senderAdd
                result.append(username)
                usern = f.encrypt(username.encode('utf-8')).decode()
                senderAdd = f.encrypt(senderAdd.encode('utf-8')).decode()
                c={f"{usern}":f"{senderAdd}"}
                temp.insert_one(c)
                send_email(recipients, username, "reg", code)
                return {'usern': usern, 'error': "None"}
        elif typ=="codeVerd":
            recipients = senderAdd
            send_email(recipients, username, "codeVerd")

    @app.route('/veri')
    def veri():
        return render_template("veri.html", enc=request.args.get('enc'), user=request.args.get('user'))
    @app.route("/prices/auto", methods=["GET"])
    def auto_prices_page():
        return render_auto_prices_page(price_col)


    @app.route("/prices/auto/update", methods=["POST"])
    def auto_update_prices():
        return handle_auto_update_prices(recipes_col, price_col)
    @app.route('/veri', methods=['POST'])
    def veriPost():
        user=request.form['user']
        code=request.form["code"]
        passwd=request.form["passwd"]
        code=int(code)
        x=verCodes.verPend
        if x[user]==code:
            del x[user]
            with open("verCodes.py", "w") as writeVer:
                writeVer.write(f"verPend={x}")
            d=temp.find_one({f"{usern}": {'$exists': True}})
            mail=f.decrypt(d[usern]).decode('utf-8')
            send(mail, user, "codeVerd")
            c={
                "_id":f"{user}",f"{user}":passwd,
                "wood":50,
                "steel":{"type1":0, "type2":0, "type3":0},
                "consumables":{"cotton":0, "wool":0, "silk":0, "bamboo":0, "tomato":0, "onion":0},
                "metal":{"iron":0, "tungsten":0, "copper":0},
                "plastic":0,
                "money":10000,
                "group":"None",
                "recipes":
                {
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
                    "Automated Factory Line": 0
                },
                'valuations': {
                    "January":10000,
                    "February":10000,
                    "March":10000,
                    "April":10000,
                    "May":10000,
                    "June":10000,
                    "July":10000,
                    "August":10000,
                    "September":10000,
                    "October":10000,
                    "November":10000,
                    "December":10000,
                },
                'workers': 0
            }
            usernames.insert_one(c)
            names.insert_one(d)
            temp.delete_one(d)
            user=user.title()
            return render_template("veried.html", user=user)
        else:
            return "Code was wrong"

def j():
    while True:
        t=names.find_one({"_id":"up"})
        print(t["e"])
        time.sleep(20)

if __name__ != "__main__":
    t1=Thread(target=j)
    t1.start()
    t2=Thread(target=refreshList)
    t2.start()
    main()