import os, sqlite3, socket
from flask import Flask, request, redirect, session, render_template_string, g
from werkzeug.security import generate_password_hash, check_password_hash

DB = os.environ.get("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db"))
FREE_LIMIT = 3
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    d = g.pop("db", None)
    if d is not None:
        d.close()

def init():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, password TEXT, plan TEXT DEFAULT 'free');
    CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT, text TEXT);
    """)
    c.commit()
    c.close()
init()

PAGE = """
<!doctype html><title>TaskSaaS</title>
<body style="font-family:Arial;max-width:560px;margin:40px auto">
<h1>TaskSaaS v2</h1>
{% if msg %}<p style="color:#b00">{{ msg }}</p>{% endif %}
{% if user %}
  <p>Logged in as <b>{{ user }}</b> | Plan: <b>{{ plan|upper }}</b> | <a href="/logout">Logout</a></p>
  {% if plan == 'free' %}
  <p>Free plan: {{ tasks|length }}/{{ limit }} tasks used.
  <form method="post" action="/upgrade" style="display:inline"><button>Upgrade to Pro</button></form></p>
  {% endif %}
  <form method="post" action="/add"><input name="text" placeholder="New task" required> <button>Add</button></form>
  <ul>
  {% for t in tasks %}
    <li>{{ t['text'] }}
    <form method="post" action="/delete/{{ t['id'] }}" style="display:inline"><button>x</button></form></li>
  {% endfor %}
  </ul>
{% else %}
  <form method="post" action="/login"><h3>Login</h3>
    <input name="username" placeholder="username" required>
    <input name="password" type="password" placeholder="password" required> <button>Login</button></form>
  <form method="post" action="/register"><h3>Sign up (new customer)</h3>
    <input name="username" placeholder="username" required>
    <input name="password" type="password" placeholder="password" required> <button>Register</button></form>
{% endif %}
<hr><small>Served by {{ host }} on Render</small>
</body>
"""

def plan_of(u):
    return db().execute("SELECT plan FROM users WHERE username=?", (u,)).fetchone()["plan"]

def tasks_of(u):
    return db().execute("SELECT id, text FROM tasks WHERE owner=?", (u,)).fetchall()

@app.route("/")
def home():
    u = session.get("user")
    tasks, plan = [], None
    if u:
        row = db().execute("SELECT plan FROM users WHERE username=?", (u,)).fetchone()
        if row is None:
            session.clear()
            return redirect("/")
        plan, tasks = row["plan"], tasks_of(u)
    return render_template_string(PAGE, user=u, tasks=tasks, plan=plan, limit=FREE_LIMIT,
                                  msg=request.args.get("msg"), host=socket.gethostname())

@app.route("/register", methods=["POST"])
def register():
    u = request.form["username"].strip().lower()
    if not u.isalnum() or db().execute("SELECT 1 FROM users WHERE username=?", (u,)).fetchone():
        return redirect("/?msg=Invalid or taken username (letters and digits only)")
    db().execute("INSERT INTO users(username, password) VALUES(?, ?)",
                 (u, generate_password_hash(request.form["password"])))
    db().commit()
    session["user"] = u
    return redirect("/")

@app.route("/login", methods=["POST"])
def login():
    u = request.form["username"].strip().lower()
    row = db().execute("SELECT password FROM users WHERE username=?", (u,)).fetchone()
    if row is None or not check_password_hash(row["password"], request.form["password"]):
        return redirect("/?msg=Wrong username or password")
    session["user"] = u
    return redirect("/")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.route("/add", methods=["POST"])
def add():
    u = session.get("user")
    if not u:
        return redirect("/")
    if plan_of(u) == "free" and len(tasks_of(u)) >= FREE_LIMIT:
        return redirect("/?msg=Free plan limit reached. Upgrade to Pro.")
    db().execute("INSERT INTO tasks(owner, text) VALUES(?, ?)", (u, request.form["text"]))
    db().commit()
    return redirect("/")

@app.route("/delete/<int:tid>", methods=["POST"])
def delete(tid):
    u = session.get("user")
    if u:
        db().execute("DELETE FROM tasks WHERE id=? AND owner=?", (tid, u))
        db().commit()
    return redirect("/")

@app.route("/upgrade", methods=["POST"])
def upgrade():
    u = session.get("user")
    if u:
        db().execute("UPDATE users SET plan='pro' WHERE username=?", (u,))
        db().commit()
    return redirect("/")
