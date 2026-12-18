"""StockSense AI - backend (Flask + SQLite) for SDKS Store."""
import os
import smtplib
import sqlite3
from email.message import EmailMessage

from flask import Flask, g, jsonify, render_template, request

app = Flask(__name__)
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stocksense.db")

SAMPLE = [
    ("Rice 5 kg", 42, 3, [9, 11, 10, 13, 12, 15, 16]),
    ("Milk 1 L", 60, 1, [30, 28, 34, 31, 36, 40, 44]),
    ("Eggs (tray)", 25, 2, [8, 9, 7, 10, 9, 11, 12]),
    ("Bread", 18, 1, [22, 20, 24, 21, 23, 25, 27]),
    ("Sugar 1 kg", 70, 3, [6, 7, 6, 5, 7, 6, 6]),
    ("Cooking oil 1 L", 15, 3, [7, 6, 8, 9, 8, 10, 11]),
    ("Tomatoes (kg)", 20, 1, [12, 14, 13, 16, 15, 18, 17]),
    ("Tea powder", 34, 4, [4, 5, 4, 5, 4, 5, 5]),
]

# ---------- database ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_err):
    con = g.pop("db", None)
    if con:
        con.close()


def init_db(reset=False):
    con = sqlite3.connect(DB)
    if reset:
        con.executescript("DROP TABLE IF EXISTS items; DROP TABLE IF EXISTS sales;")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS items(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, stock INTEGER NOT NULL, lead INTEGER NOT NULL DEFAULT 2);
        CREATE TABLE IF NOT EXISTS sales(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL, qty INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS owner(
            id INTEGER PRIMARY KEY CHECK (id = 1), phone TEXT, email TEXT);
        """
    )
    if con.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0:
        for name, stock, lead, history in SAMPLE:
            cur = con.execute("INSERT INTO items(name, stock, lead) VALUES (?,?,?)", (name, stock, lead))
            con.executemany("INSERT INTO sales(item_id, qty) VALUES (?,?)", [(cur.lastrowid, q) for q in history])
    con.execute("INSERT OR IGNORE INTO owner(id, phone, email) VALUES (1, '', '')")
    con.commit()
    con.close()


# ---------- prediction ("AI") ----------
def forecast(history, stock, lead):
    """Weighted moving average of the last 7 days + linear trend."""
    h = history[-7:] or [0]
    n = len(h)
    wma = sum(v * (i + 1) for i, v in enumerate(h)) / sum(range(1, n + 1))
    mx, my = (n - 1) / 2, sum(h) / n
    den = sum((i - mx) ** 2 for i in range(n))
    slope = sum((i - mx) * (v - my) for i, v in enumerate(h)) / den if den else 0
    days = [max(0, round(wma + slope * k * 0.5)) for k in range(1, 8)]
    total = sum(days)
    per_day = total / 7 or 0.01
    left = stock / per_day
    need = max(0, int(-(-per_day * (lead + 7) // 1)) - stock)
    if left < lead:
        status, label = "bad", "Reorder now"
    elif left < lead + 3:
        status, label = "warn", "Reorder soon"
    else:
        status, label = "ok", "Healthy"
    return {"days": days, "total": total, "per_day": round(per_day, 1),
            "left": round(left, 1), "need": need, "status": status, "label": label}


def item_dict(row):
    sales = db().execute("SELECT qty FROM sales WHERE item_id=? ORDER BY id", (row["id"],)).fetchall()
    history = [s["qty"] for s in sales]
    return {"id": row["id"], "name": row["name"], "stock": row["stock"], "lead": row["lead"],
            "history": history[-7:], **forecast(history, row["stock"], row["lead"])}


def all_items():
    return [item_dict(r) for r in db().execute("SELECT * FROM items ORDER BY id")]


# ---------- owner alerts ----------
def alert_lines(items):
    out = []
    for it in sorted(items, key=lambda i: i["status"] != "bad"):
        if it["status"] != "ok":
            tag = "URGENT" if it["status"] == "bad" else "Soon"
            out.append(f"{tag}: {it['name']} has about {it['left']} days of stock left. Order {it['need']} units.")
    return out


def send_email(subject, body, to):
    """Sends mail only when SMTP_HOST, SMTP_USER and SMTP_PASS are set."""
    host, user, pwd = os.getenv("SMTP_HOST"), os.getenv("SMTP_USER"), os.getenv("SMTP_PASS")
    if not (host and user and pwd and to):
        return False, "Email is not set up. Set SMTP_HOST, SMTP_USER, SMTP_PASS and the owner email."
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL(host, int(os.getenv("SMTP_PORT", "465"))) as s:
            s.login(user, pwd)
            s.send_message(msg)
        return True, "Alert email sent."
    except Exception as exc:  # network / login problems
        return False, f"Could not send email: {exc}"


ALERTED = set()  # items already emailed, so the owner is not spammed


def auto_notify():
    items = all_items()
    ALERTED.intersection_update({i["id"] for i in items if i["status"] != "ok"})
    fresh = [i for i in items if i["status"] == "bad" and i["id"] not in ALERTED]
    if not fresh:
        return
    owner = db().execute("SELECT email FROM owner WHERE id=1").fetchone()["email"]
    ok, _ = send_email("SDKS Store stock alert", "\n".join(alert_lines(fresh)), owner)
    if ok:
        ALERTED.update(i["id"] for i in fresh)


# ---------- pages and API ----------
@app.route("/")
def home():
    return render_template("index.html")


@app.get("/api/items")
def get_items():
    return jsonify(all_items())


@app.post("/api/items")
def add_item():
    d = request.get_json(force=True)
    name = str(d.get("name", "")).strip()[:30]
    if not name:
        return jsonify(error="Item name is required."), 400
    stock, lead, avg = int(d.get("stock", 0)), int(d.get("lead", 2)), int(d.get("avg", 0))
    cur = db().execute("INSERT INTO items(name, stock, lead) VALUES (?,?,?)", (name, stock, lead))
    db().executemany("INSERT INTO sales(item_id, qty) VALUES (?,?)", [(cur.lastrowid, avg)] * 7)
    db().commit()
    return jsonify(ok=True), 201


@app.post("/api/items/<int:item_id>/sales")
def log_sales(item_id):
    qty = int(request.get_json(force=True).get("qty", 0))
    row = db().execute("SELECT stock FROM items WHERE id=?", (item_id,)).fetchone()
    if not row:
        return jsonify(error="Item not found."), 404
    db().execute("INSERT INTO sales(item_id, qty) VALUES (?,?)", (item_id, qty))
    db().execute("UPDATE items SET stock=? WHERE id=?", (max(0, row["stock"] - qty), item_id))
    db().commit()
    auto_notify()
    return jsonify(ok=True)


@app.post("/api/items/<int:item_id>/receive")
def receive(item_id):
    qty = int(request.get_json(force=True).get("qty", 0))
    db().execute("UPDATE items SET stock = stock + ? WHERE id=?", (qty, item_id))
    db().commit()
    return jsonify(ok=True)


@app.get("/api/alerts")
def alerts():
    lines = alert_lines(all_items())
    return jsonify(lines=lines, message="SDKS Store stock alert:\n" + ("\n".join(lines) or "All stock is healthy."))


@app.route("/api/owner", methods=["GET", "POST"])
def owner():
    if request.method == "POST":
        d = request.get_json(force=True)
        db().execute("UPDATE owner SET phone=?, email=? WHERE id=1", (d.get("phone", ""), d.get("email", "")))
        db().commit()
    row = db().execute("SELECT phone, email FROM owner WHERE id=1").fetchone()
    return jsonify(phone=row["phone"], email=row["email"])


@app.post("/api/alerts/send")
def send_now():
    lines = alert_lines(all_items())
    email = db().execute("SELECT email FROM owner WHERE id=1").fetchone()["email"]
    ok, info = send_email("SDKS Store stock alert", "\n".join(lines) or "All stock is healthy.", email)
    return jsonify(ok=ok, info=info)


@app.post("/api/reset")
def reset():
    g.pop("db", None)
    init_db(reset=True)
    ALERTED.clear()
    return jsonify(ok=True)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
