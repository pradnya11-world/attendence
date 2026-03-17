import os
import sys
import cv2
import base64
import numpy as np
import sqlite3
import face_recognition

from flask import Flask, render_template, request, jsonify

import cloudinary
import cloudinary.uploader


# ---------------- CLOUDINARY CONFIG ---------------- #

cloudinary.config(
    cloud_name="dphvl7o7d",
    api_key="514685196672852",
    api_secret="9Ugj7JOW-OM1hDFkqkOumK9fD_4"
)


# ---------------- APP SETUP ---------------- #

if getattr(sys, 'frozen', False):
    base_path = sys._MEIPASS
else:
    base_path = os.path.abspath(".")


app = Flask(__name__,
            template_folder=os.path.join(base_path, "templates"),
            static_folder=os.path.join(base_path, "static"))


DB_PATH = "database.db"


# ---------------- DATABASE INIT ---------------- #

def init_db():

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        contact TEXT UNIQUE,
        organization TEXT,
        photo TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        contact TEXT,
        organization TEXT,
        time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    conn.commit()
    conn.close()


# ---------------- LOAD USERS ---------------- #

known_encodings = []
user_data = []


def load_users():

    global known_encodings, user_data

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT name, contact, organization, photo FROM users")
    rows = cursor.fetchall()

    for name, contact, org, photo_url in rows:

        try:
            # download image from URL
            import urllib.request

            resp = urllib.request.urlopen(photo_url)
            image = np.asarray(bytearray(resp.read()), dtype="uint8")
            image = cv2.imdecode(image, cv2.IMREAD_COLOR)

            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            encodings = face_recognition.face_encodings(rgb)

            if encodings:
                known_encodings.append(encodings[0])
                user_data.append({
                    "name": name,
                    "contact": contact,
                    "organization": org,
                    "photo_path": photo_url
                })

        except:
            print("Error loading:", name)

    conn.close()


# ---------------- ROUTES ---------------- #

@app.route("/")
def start():
    return render_template("start.html")


@app.route("/scan")
def scan():
    return render_template("scan.html")


@app.route("/confirm")
def confirm():
    return render_template("confirm.html")


@app.route("/phone")
def phone():
    return render_template("phone.html")


@app.route("/manual")
def manual():
    return render_template("manual.html")


# ---------------- FACE SCAN ---------------- #

@app.route("/scan_face", methods=["POST"])
def scan_face():

    data = request.json["image"]

    img_data = base64.b64decode(data.split(",")[1])
    nparr = np.frombuffer(img_data, np.uint8)

    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    faces = face_recognition.face_encodings(rgb)

    if not faces:
        return jsonify({"found": False})

    encoding = faces[0]

    distances = face_recognition.face_distance(known_encodings, encoding)
    best = np.argmin(distances)

    if distances[best] < 0.45:

        user = user_data[best]

        return jsonify({
            "found": True,
            "name": user["name"],
            "contact": user["contact"],
            "organization": user["organization"],
            "photo_path": user["photo_path"]
        })

    return jsonify({"found": False})


# ---------------- PHONE LOOKUP ---------------- #

@app.route("/lookup_phone", methods=["POST"])
def lookup_phone():

    phone = request.json["phone"]

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT name, contact, organization, photo FROM users WHERE contact=?", (phone,))
    row = cursor.fetchone()

    conn.close()

    if row:
        return jsonify({
            "found": True,
            "name": row[0],
            "contact": row[1],
            "organization": row[2],
            "photo_path": row[3]
        })

    return jsonify({"found": False})


# ---------------- MANUAL REGISTER ---------------- #

@app.route("/manual_register", methods=["POST"])
def manual_register():

    data = request.json

    name = data["name"]
    contact = data["contact"]
    org = data["organization"]
    image = data["image"]

    img_data = base64.b64decode(image.split(",")[1])

    with open("temp.jpg", "wb") as f:
        f.write(img_data)

    result = cloudinary.uploader.upload("temp.jpg")
    photo_url = result["secure_url"]

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
    INSERT OR IGNORE INTO users (name, contact, organization, photo)
    VALUES (?, ?, ?, ?)
    """, (name, contact, org, photo_url))

    conn.commit()
    conn.close()

    return jsonify({
        "name": name,
        "contact": contact,
        "organization": org,
        "photo_path": photo_url
    })


# ---------------- ATTENDANCE ---------------- #

@app.route("/mark_attendance", methods=["POST"])
def mark_attendance():

    data = request.json

    name = data["name"]
    contact = data["contact"]
    org = data["organization"]

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM attendance WHERE contact=?", (contact,))
    if cursor.fetchone():
        return jsonify({"status": "already_marked"})

    cursor.execute("""
    INSERT INTO attendance (name, contact, organization)
    VALUES (?, ?, ?)
    """, (name, contact, org))

    conn.commit()
    conn.close()

    return jsonify({"status": "saved"})


# ---------------- RUN ---------------- #

if __name__ == "__main__":

    init_db()
    load_users()

    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)