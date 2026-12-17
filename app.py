import os, io, sqlite3, secrets
from datetime import datetime
from functools import wraps
from decimal import Decimal, InvalidOperation
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_file, abort
from werkzeug.security import generate_password_hash, check_password_hash
import qrcode

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "davis_pay.db")
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me-please")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "0") == "1"

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
      password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user',
      balance_cents INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS merchants(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
      business_name TEXT NOT NULL, document TEXT, category TEXT, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS transactions(
      id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER REFERENCES users(id),
      receiver_id INTEGER REFERENCES users(id), amount_cents INTEGER NOT NULL,
      kind TEXT NOT NULL, description TEXT, status TEXT NOT NULL DEFAULT 'completed',
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS qr_intents(
      token TEXT PRIMARY KEY, merchant_id INTEGER NOT NULL REFERENCES merchants(id),
      amount_cents INTEGER NOT NULL, description TEXT, status TEXT NOT NULL DEFAULT 'pending',
      created_at TEXT NOT NULL
    );
    """)
    count = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count == 0:
        now = datetime.now().isoformat(timespec="seconds")
        demo_users = [
          ("Administrador DAVIS", "admin@davispay.demo", "Admin123!", "admin", 2500000),
          ("David Comerciante", "comerciante@davispay.demo", "Demo123!", "merchant", 1285000),
          ("Cliente Demonstração", "cliente@davispay.demo", "Demo123!", "user", 350000),
          ("Loja Parceira", "loja@davispay.demo", "Demo123!", "merchant", 720000)
        ]
        for name,email,pw,role,balance in demo_users:
            con.execute("INSERT INTO users(name,email,password_hash,role,balance_cents,created_at) VALUES(?,?,?,?,?,?)",
                        (name,email,generate_password_hash(pw),role,balance,now))
        con.execute("INSERT INTO merchants(user_id,business_name,document,category,created_at) VALUES(2,?,?,?,?)",
                    ("Davis Store", "00.000.000/0001-00", "Varejo", now))
        con.execute("INSERT INTO merchants(user_id,business_name,document,category,created_at) VALUES(4,?,?,?,?)",
                    ("Loja Parceira", "11.111.111/0001-11", "Comércio", now))
        con.execute("INSERT INTO transactions(sender_id,receiver_id,amount_cents,kind,description,created_at) VALUES(NULL,2,1285000,'credit','Saldo inicial de demonstração',?)",(now,))
        con.execute("INSERT INTO transactions(sender_id,receiver_id,amount_cents,kind,description,created_at) VALUES(NULL,3,350000,'credit','Saldo inicial de demonstração',?)",(now,))
    con.commit()
    con.close()

@app.before_request
def csrf_prepare():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(24)

@app.context_processor
def inject_globals():
    return {"csrf_token": session.get("csrf"), "current_user": get_user()}

def get_user():
    uid = session.get("user_id")
    if not uid: return None
    con = db()
    user = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    con.close()
    return user

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not get_user():
            flash("Entre na sua conta para continuar.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def role_required(*roles):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            user = get_user()
            if user["role"] not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return deco

@app.before_request
def csrf_check():
    if request.method == "POST":
        sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
        if not sent or sent != session.get("csrf"):
            abort(400, "Token de segurança inválido. Atualize a página e tente novamente.")

def money(cents):
    return "R$ {:,.2f}".format(cents / 100).replace(",", "X").replace(".", ",").replace("X", ".")

@app.template_filter("brl")
def brl(cents):
    return money(cents or 0)

def parse_amount(value):
    try:
        normalized = str(value).strip().replace(".", "").replace(",", ".")
        amount = Decimal(normalized).quantize(Decimal("0.01"))
        cents = int(amount * 100)
        if cents <= 0 or cents > 100000000:
            raise ValueError()
        return cents
    except (InvalidOperation, ValueError):
        raise ValueError("Informe um valor válido maior que zero.")

@app.route("/")
def index():
    if get_user(): return redirect(url_for("dashboard"))
    return render_template("landing.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name=request.form.get("name","").strip()
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        if len(name)<2 or "@" not in email or len(password)<8:
            flash("Confira seus dados. A senha deve ter pelo menos 8 caracteres.", "danger")
            return render_template("auth.html", mode="register")
        con=db()
        try:
            cur=con.execute("INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
              (name,email,generate_password_hash(password),datetime.now().isoformat(timespec="seconds")))
            con.commit()
            session["user_id"]=cur.lastrowid
            flash("Conta criada! Seu saldo inicial é fictício e está zerado.", "success")
            return redirect(url_for("dashboard"))
        except sqlite3.IntegrityError:
            flash("Este e-mail já está cadastrado.", "danger")
        finally: con.close()
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        con=db(); user=con.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone(); con.close()
        if user and check_password_hash(user["password_hash"],request.form.get("password","")):
            session.clear(); session["user_id"]=user["id"]; session["csrf"]=secrets.token_hex(24)
            return redirect(url_for("dashboard"))
        flash("E-mail ou senha incorretos.", "danger")
    return render_template("auth.html", mode="login")

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear(); flash("Você saiu da sua conta.", "info")
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    user=get_user(); con=db()
    tx=con.execute("""SELECT t.*, s.name sender_name, r.name receiver_name FROM transactions t
      LEFT JOIN users s ON s.id=t.sender_id LEFT JOIN users r ON r.id=t.receiver_id
      WHERE t.sender_id=? OR t.receiver_id=? ORDER BY t.id DESC LIMIT 8""",(user["id"],user["id"])).fetchall()
    merchant=con.execute("SELECT * FROM merchants WHERE user_id=?",(user["id"],)).fetchone()
    totals=con.execute("""SELECT
      COALESCE(SUM(CASE WHEN receiver_id=? THEN amount_cents ELSE 0 END),0) incoming,
      COALESCE(SUM(CASE WHEN sender_id=? THEN amount_cents ELSE 0 END),0) outgoing
      FROM transactions WHERE status='completed'""",(user["id"],user["id"])).fetchone()
    con.close()
    return render_template("dashboard.html", user=user, tx=tx, merchant=merchant, totals=totals)

@app.route("/transfer", methods=["GET","POST"])
@login_required
def transfer():
    user=get_user()
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        try: cents=parse_amount(request.form.get("amount",""))
        except ValueError as e:
            flash(str(e),"danger"); return redirect(url_for("transfer"))
        con=db()
        recipient=con.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
        sender=con.execute("SELECT * FROM users WHERE id=?",(user["id"],)).fetchone()
        if not recipient or recipient["id"]==user["id"]:
            flash("Destinatário inválido.", "danger")
        elif sender["balance_cents"] < cents:
            flash("Saldo fictício insuficiente.", "danger")
        else:
            now=datetime.now().isoformat(timespec="seconds")
            con.execute("UPDATE users SET balance_cents=balance_cents-? WHERE id=?",(cents,user["id"]))
            con.execute("UPDATE users SET balance_cents=balance_cents+? WHERE id=?",(cents,recipient["id"]))
            con.execute("INSERT INTO transactions(sender_id,receiver_id,amount_cents,kind,description,created_at) VALUES(?,?,?,?,?,?)",
                        (user["id"],recipient["id"],cents,"transfer",request.form.get("description","Transferência entre usuários")[:120],now))
            con.commit(); flash("Transferência simulada realizada com sucesso.", "success")
        con.close()
        return redirect(url_for("transfer"))
    return render_template("transfer.html")

@app.route("/merchant/register", methods=["GET","POST"])
@login_required
def merchant_register():
    user=get_user(); con=db()
    existing=con.execute("SELECT * FROM merchants WHERE user_id=?",(user["id"],)).fetchone()
    if request.method=="POST":
        name=request.form.get("business_name","").strip()
        if len(name)<2:
            flash("Informe o nome do estabelecimento.","danger")
        elif existing:
            flash("Você já possui um estabelecimento cadastrado.","warning")
        else:
            con.execute("INSERT INTO merchants(user_id,business_name,document,category,created_at) VALUES(?,?,?,?,?)",
              (user["id"],name,request.form.get("document","")[:30],request.form.get("category","Comércio")[:50],datetime.now().isoformat(timespec="seconds")))
            con.execute("UPDATE users SET role='merchant' WHERE id=?",(user["id"],))
            con.commit(); flash("Estabelecimento cadastrado!","success")
            con.close(); return redirect(url_for("merchant_panel"))
    con.close()
    if existing: return redirect(url_for("merchant_panel"))
    return render_template("merchant_register.html")

@app.route("/merchant")
@role_required("merchant","admin")
def merchant_panel():
    user=get_user(); con=db()
    merchant=con.execute("SELECT * FROM merchants WHERE user_id=?",(user["id"],)).fetchone()
    if not merchant:
        con.close(); return redirect(url_for("merchant_register"))
    payments=con.execute("""SELECT t.*, u.name sender_name FROM transactions t
      LEFT JOIN users u ON u.id=t.sender_id WHERE t.receiver_id=? AND t.kind='payment'
      ORDER BY t.id DESC LIMIT 20""",(user["id"],)).fetchall()
    con.close()
    return render_template("merchant.html",merchant=merchant,payments=payments)

@app.route("/merchant/transfer", methods=["POST"])
@role_required("merchant","admin")
def merchant_transfer():
    user=get_user()
    try: cents=parse_amount(request.form.get("amount",""))
    except ValueError as e:
        flash(str(e),"danger"); return redirect(url_for("merchant_panel"))
    email=request.form.get("email","").strip().lower()
    con=db(); target=con.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
    sender=con.execute("SELECT * FROM users WHERE id=?",(user["id"],)).fetchone()
    if not target or target["id"]==user["id"] or sender["balance_cents"]<cents:
        flash("Destinatário inválido ou saldo insuficiente.","danger")
    else:
        now=datetime.now().isoformat(timespec="seconds")
        con.execute("UPDATE users SET balance_cents=balance_cents-? WHERE id=?",(cents,user["id"]))
        con.execute("UPDATE users SET balance_cents=balance_cents+? WHERE id=?",(cents,target["id"]))
        con.execute("INSERT INTO transactions(sender_id,receiver_id,amount_cents,kind,description,created_at) VALUES(?,?,?,?,?,?)",
          (user["id"],target["id"],cents,"merchant_transfer","Transferência entre comerciantes",now))
        con.commit(); flash("Transferência comercial simulada concluída.","success")
    con.close(); return redirect(url_for("merchant_panel"))

@app.route("/pay", methods=["GET","POST"])
@login_required
def pay():
    user=get_user()
    if request.method=="POST":
        token=request.form.get("token","").strip()
        con=db(); intent=con.execute("SELECT * FROM qr_intents WHERE token=?",(token,)).fetchone()
        payer=con.execute("SELECT * FROM users WHERE id=?",(user["id"],)).fetchone()
        if not intent or intent["status"]!="pending":
            flash("Cobrança não encontrada ou já utilizada.","danger")
        elif intent["merchant_id"]==user["id"]:
            flash("Você não pode pagar sua própria cobrança.","warning")
        elif payer["balance_cents"]<intent["amount_cents"]:
            flash("Saldo fictício insuficiente.","danger")
        else:
            now=datetime.now().isoformat(timespec="seconds")
            con.execute("UPDATE users SET balance_cents=balance_cents-? WHERE id=?",(intent["amount_cents"],user["id"]))
            con.execute("UPDATE users SET balance_cents=balance_cents+? WHERE id=?",(intent["amount_cents"],intent["merchant_id"]))
            con.execute("UPDATE qr_intents SET status='paid' WHERE token=?",(token,))
            con.execute("INSERT INTO transactions(sender_id,receiver_id,amount_cents,kind,description,created_at) VALUES(?,?,?,?,?,?)",
              (user["id"],intent["merchant_id"],intent["amount_cents"],"payment",intent["description"] or "Pagamento QR Code",now))
            con.commit(); flash("Pagamento fictício aprovado!","success")
        con.close(); return redirect(url_for("pay"))
    return render_template("pay.html")

@app.route("/merchant/qr", methods=["POST"])
@role_required("merchant","admin")
def create_qr():
    user=get_user()
    try: cents=parse_amount(request.form.get("amount",""))
    except ValueError as e:
        flash(str(e),"danger"); return redirect(url_for("merchant_panel"))
    con=db()
    merchant=con.execute("SELECT * FROM merchants WHERE user_id=?",(user["id"],)).fetchone()
    if not merchant:
        con.close(); flash("Cadastre um estabelecimento primeiro.","warning"); return redirect(url_for("merchant_register"))
    token=secrets.token_urlsafe(18)
    con.execute("INSERT INTO qr_intents(token,merchant_id,amount_cents,description,created_at) VALUES(?,?,?,?,?)",
      (token,user["id"],cents,request.form.get("description","Compra").strip()[:100],datetime.now().isoformat(timespec="seconds")))
    con.commit(); con.close()
    return redirect(url_for("qr_view",token=token))

@app.route("/qr/<token>")
def qr_view(token):
    con=db(); intent=con.execute("""SELECT q.*,m.business_name FROM qr_intents q JOIN merchants m ON m.user_id=q.merchant_id WHERE q.token=?""",(token,)).fetchone(); con.close()
    if not intent: abort(404)
    return render_template("qr.html",intent=intent)

@app.route("/qr-image/<token>.png")
def qr_image(token):
    con=db(); exists=con.execute("SELECT token FROM qr_intents WHERE token=?",(token,)).fetchone(); con.close()
    if not exists: abort(404)
    payload=url_for("qr_view",token=token,_external=True)
    img=qrcode.make(payload); buf=io.BytesIO(); img.save(buf,format="PNG"); buf.seek(0)
    return send_file(buf,mimetype="image/png")

@app.route("/history")
@login_required
def history():
    user=get_user(); con=db()
    rows=con.execute("""SELECT t.*,s.name sender_name,r.name receiver_name FROM transactions t
      LEFT JOIN users s ON s.id=t.sender_id LEFT JOIN users r ON r.id=t.receiver_id
      WHERE t.sender_id=? OR t.receiver_id=? ORDER BY t.id DESC""",(user["id"],user["id"])).fetchall()
    con.close(); return render_template("history.html",rows=rows)

@app.route("/admin")
@role_required("admin")
def admin():
    con=db()
    users=con.execute("SELECT id,name,email,role,balance_cents,created_at FROM users ORDER BY id DESC").fetchall()
    stats=con.execute("""SELECT COUNT(*) tx_count, COALESCE(SUM(amount_cents),0) volume FROM transactions WHERE status='completed'""").fetchone()
    tx=con.execute("""SELECT t.*,s.name sender_name,r.name receiver_name FROM transactions t
      LEFT JOIN users s ON s.id=t.sender_id LEFT JOIN users r ON r.id=t.receiver_id ORDER BY t.id DESC LIMIT 12""").fetchall()
    con.close(); return render_template("admin.html",users=users,stats=stats,tx=tx)

@app.route("/api/report")
@role_required("admin")
def api_report():
    con=db()
    rows=con.execute("""SELECT substr(created_at,1,10) day, SUM(amount_cents) total
      FROM transactions WHERE status='completed' GROUP BY substr(created_at,1,10) ORDER BY day DESC LIMIT 7""").fetchall()
    con.close()
    rows=list(reversed(rows))
    return jsonify({"labels":[r["day"] for r in rows],"values":[round(r["total"]/100,2) for r in rows]})

@app.errorhandler(403)
def forbidden(e): return render_template("error.html",code=403,message="Acesso não autorizado."),403
@app.errorhandler(404)
def not_found(e): return render_template("error.html",code=404,message="Página não encontrada."),404

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=os.environ.get("FLASK_DEBUG")=="1")
