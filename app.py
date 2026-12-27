import os, secrets
from functools import wraps
import click
from flask import Flask, Response, abort, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
import config, database as dbm
from detect import engine, model_available

app = Flask(__name__)
app.config.from_object(config)
os.makedirs(config.VIDEO_DIR, exist_ok=True)
dbm.init_db()

@app.before_request
def csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and (request.headers.get("X-CSRF") or request.form.get("csrf")) != session["csrf"]:
        abort(400, "Form expired. Reload the page and try again.")

@app.context_processor
def inject():
    return {"model_ready": model_available()}

def login_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if "uid" not in session:
            return redirect(url_for("login"))
        return f(*a, **k)
    return wrapper

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        pw = request.form["password"]
        if not name or "@" not in email or len(pw) < 8:
            flash("Enter a name, a valid email and a password of 8+ characters.")
        elif dbm.query("SELECT 1 x FROM users WHERE email=?", (email,)):
            flash("That email is already registered.")
        else:
            dbm.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)",
                        (name, email, generate_password_hash(pw)))
            flash("Account created. Log in now.")
            return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = next(iter(dbm.query("SELECT * FROM users WHERE email=?",
                                (request.form["email"].strip().lower(),))), None)
        if u and check_password_hash(u["password"], request.form["password"]):
            session.clear()
            session.update(uid=u["id"], name=u["name"], admin=u["is_admin"])
            return redirect(url_for("dashboard"))
        flash("Wrong email or password.")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))

def videos():
    return sorted(f for f in os.listdir(config.VIDEO_DIR) if f.lower().endswith((".mp4", ".avi", ".mov", ".mkv")))

def coords(data):
    lat, lon = str(data.get("lat") or "").strip(), str(data.get("lon") or "").strip()
    if not lat and not lon:
        return None, None
    lat, lon = float(lat), float(lon)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError
    return lat, lon

def can_control():
    return engine.owner == session["uid"] or session.get("admin")

BAD_LOCATION = "Enter a valid latitude and longitude, or leave both empty."

@app.route("/")
@login_required
def dashboard():
    return render_template("dashboard.html", videos=videos())

@app.post("/api/start")
@login_required
def start():
    data = request.get_json(silent=True) or {}
    try:
        location = coords(data)
    except ValueError:
        return jsonify(error=BAD_LOCATION), 400
    choice = str(data.get("source", "0"))
    if choice in ("0", "1", "2"):
        source, name = int(choice), "Webcam " + choice
    elif choice in videos():
        source, name = os.path.join(config.VIDEO_DIR, choice), choice
    else:
        return jsonify(error="Unknown video source."), 400
    if not engine.start(source, name, session["uid"], location):
        return jsonify(error="Detection is already running."), 409
    return jsonify(ok=True)

@app.post("/api/stop")
@login_required
def stop():
    if not can_control():
        abort(403)
    engine.stop()
    return jsonify(ok=True)

@app.post("/api/location")
@login_required
def location():
    if not can_control():
        return jsonify(error="Start detection first."), 403
    try:
        engine.location = coords(request.get_json(silent=True) or {})
    except ValueError:
        return jsonify(error=BAD_LOCATION), 400
    return jsonify(ok=True)

@app.route("/video_feed")
@login_required
def video_feed():
    if not can_control():
        abort(403)
    return Response(engine.stream(), mimetype="multipart/x-mixed-replace; boundary=frame")

@app.route("/api/state")
@login_required
def state():
    mine, uid = can_control(), session["uid"]
    return jsonify(
        running=engine.running, mine=bool(mine), fps=engine.fps if mine else 0,
        error=engine.error if mine else "", current=engine.current if mine else [],
        stats=dbm.stats(uid),
        recent=dbm.query("SELECT * FROM events WHERE user_id=? ORDER BY id DESC LIMIT 8", (uid,)),
        points=dbm.query("SELECT * FROM events WHERE user_id=? AND lat IS NOT NULL ORDER BY id DESC LIMIT 200", (uid,)))

@app.route("/history")
@login_required
def history():
    rows = dbm.query("SELECT * FROM events WHERE user_id=? ORDER BY id DESC LIMIT 500", (session["uid"],))
    return render_template("history.html", rows=rows)

@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    if not session.get("admin"):
        abort(403)
    if request.method == "POST":
        dbm.execute("DELETE FROM events WHERE id=?", (request.form["id"],))
        return redirect(url_for("admin"))
    return render_template("admin.html", s=dbm.stats(),
        users=dbm.query("SELECT name,email,is_admin FROM users"),
        rows=dbm.query("SELECT e.*, u.name user FROM events e JOIN users u ON u.id=e.user_id ORDER BY e.id DESC LIMIT 500"))

@app.cli.command("make-admin")
@click.argument("email")
def make_admin(email):
    dbm.execute("UPDATE users SET is_admin=1 WHERE email=?", (email.lower(),))
    print("Done if that email is registered. Log in again.")

if __name__ == "__main__":
    app.run(debug=False, threaded=True)
