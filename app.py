from __future__ import annotations

import os
import secrets
import sqlite3
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from functools import wraps
from pathlib import Path

from flask import (
    Flask, abort, flash, g, redirect, render_template, request, send_file,
    session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix

BASE_DIR = Path(__file__).resolve().parent
# En alojamiento cloud AIP_DATA_DIR apunta a un disco persistente. En Windows,
# si no se define, los datos quedan dentro de la carpeta del proyecto.
DATA_DIR = Path(os.environ.get("AIP_DATA_DIR", str(BASE_DIR))).expanduser().resolve()
INSTANCE_DIR = DATA_DIR / "instance"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = INSTANCE_DIR / "aip_gestion.db"
SECRET_PATH = INSTANCE_DIR / "secret_key.txt"
APP_TIMEZONE = ZoneInfo(os.environ.get("AIP_TIMEZONE", "America/Lima"))
ALLOWED_EXTENSIONS = {"pdf", "doc", "docx"}
MAX_FILE_SIZE = 15 * 1024 * 1024

INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
SECRET_KEY = os.environ.get("SECRET_KEY", "").strip()
if not SECRET_KEY:
    if SECRET_PATH.exists():
        SECRET_KEY = SECRET_PATH.read_text(encoding="utf-8").strip()
    else:
        SECRET_KEY = secrets.token_hex(32)
        SECRET_PATH.write_text(SECRET_KEY, encoding="utf-8")


def now_local() -> datetime:
    """Fecha y hora oficial de la aplicación (Perú por defecto)."""
    return datetime.now(APP_TIMEZONE)


def today_local() -> date:
    return now_local().date()

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    MAX_CONTENT_LENGTH=MAX_FILE_SIZE,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("AIP_HTTPS", "0") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_REFRESH_EACH_REQUEST=True,
)
if os.environ.get("AIP_PROXY_FIX", "0") == "1":
    # Render termina HTTPS delante de Gunicorn; confiar solo en su proxy inmediato.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=30)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA busy_timeout = 30000")
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("PRAGMA busy_timeout = 30000")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin','teacher')),
        area TEXT DEFAULT '',
        password_hash TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        must_change_password INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        attendance_date TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('Presente','Tardanza','Justificado')),
        marked_at TEXT NOT NULL,
        note TEXT DEFAULT '',
        UNIQUE(user_id, attendance_date),
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS classes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        class_date TEXT NOT NULL,
        level TEXT NOT NULL,
        grade TEXT NOT NULL,
        section TEXT NOT NULL,
        area TEXT NOT NULL,
        title TEXT NOT NULL,
        competency TEXT DEFAULT '',
        purpose TEXT DEFAULT '',
        activities TEXT DEFAULT '',
        duration INTEGER DEFAULT 0,
        observations TEXT DEFAULT '',
        original_filename TEXT NOT NULL,
        stored_filename TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Pendiente' CHECK(status IN ('Pendiente','Revisada')),
        submitted_at TEXT NOT NULL,
        reviewed_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE RESTRICT
    );
    CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(attendance_date);
    CREATE INDEX IF NOT EXISTS idx_classes_status ON classes(status);
    CREATE INDEX IF NOT EXISTS idx_classes_user ON classes(user_id);
    """)
    admin = db.execute("SELECT id FROM users WHERE username='admin'").fetchone()
    if not admin:
        initial_password = os.environ.get("AIP_ADMIN_INITIAL_PASSWORD", "AIP2027*")
        if os.environ.get("AIP_REQUIRE_INITIAL_ADMIN_PASSWORD", "0") == "1" and not os.environ.get("AIP_ADMIN_INITIAL_PASSWORD"):
            db.close()
            raise RuntimeError(
                "Configura AIP_ADMIN_INITIAL_PASSWORD en el alojamiento antes del primer inicio."
            )
        if (os.environ.get("AIP_REQUIRE_INITIAL_ADMIN_PASSWORD", "0") == "1"
                or os.environ.get("AIP_ADMIN_INITIAL_PASSWORD")) and len(initial_password) < 12:
            db.close()
            raise RuntimeError("La clave inicial del administrador debe tener al menos 12 caracteres.")
        db.execute(
            "INSERT INTO users(username,full_name,role,area,password_hash,must_change_password) VALUES(?,?,?,?,?,1)",
            ("admin", "Administrador AIP", "admin", "", generate_password_hash(initial_password)),
        )
    db.commit()
    db.close()


init_db()


def csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(24)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token
app.jinja_env.globals["today"] = lambda: today_local().isoformat()


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=()")
    if os.environ.get("AIP_HTTPS", "0") == "1":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.before_request
def protect_posts():
    if request.method == "POST":
        submitted = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(submitted, expected):
            abort(400, description="La sesión del formulario venció. Actualiza la página e inténtalo nuevamente.")


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    user = get_db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not user or not user["active"]:
        session.clear()
        return None
    return user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Inicia sesión para continuar.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user or user["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def password_change_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        user = current_user()
        if user and user["must_change_password"] and request.endpoint != "change_password":
            flash("Por seguridad, cambia tu contraseña antes de continuar.", "info")
            return redirect(url_for("change_password"))
        return view(*args, **kwargs)
    return wrapped


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def admin_only():
    user = current_user()
    if not user or user["role"] != "admin":
        abort(403)
    return user


@app.context_processor
def inject_globals():
    return {"current_user": current_user()}


@app.route("/_health")
def health_check():
    return {"status": "ok"}, 200


@app.route("/")
def index():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    if user["must_change_password"]:
        return redirect(url_for("change_password"))
    return redirect(url_for("admin_dashboard" if user["role"] == "admin" else "teacher_dashboard"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and user["active"] and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["csrf_token"] = secrets.token_hex(24)
            session.permanent = True
            flash(f"Bienvenido/a, {user['full_name']}.", "success")
            return redirect(url_for("index"))
        flash("Usuario o contraseña incorrectos, o cuenta desactivada.", "danger")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("Sesión cerrada correctamente.", "success")
    return redirect(url_for("login"))


@app.route("/cambiar-clave", methods=["GET", "POST"])
@login_required
def change_password():
    user = current_user()
    if request.method == "POST":
        current = request.form.get("current_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if not check_password_hash(user["password_hash"], current):
            flash("La contraseña actual no es correcta.", "danger")
        elif len(new) < 8:
            flash("La nueva contraseña debe tener al menos 8 caracteres.", "warning")
        elif new != confirm:
            flash("Las contraseñas nuevas no coinciden.", "warning")
        else:
            get_db().execute(
                "UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?",
                (generate_password_hash(new), user["id"]),
            )
            get_db().commit()
            flash("Contraseña actualizada.", "success")
            return redirect(url_for("index"))
    return render_template("change_password.html")


@app.route("/administrador")
@role_required("admin")
@password_change_required
def admin_dashboard():
    db = get_db()
    today_str = today_local().isoformat()
    stats = {
        "teachers": db.execute("SELECT COUNT(*) FROM users WHERE role='teacher' AND active=1").fetchone()[0],
        "attendance": db.execute("SELECT COUNT(*) FROM attendance WHERE attendance_date=?", (today_str,)).fetchone()[0],
        "pending": db.execute("SELECT COUNT(*) FROM classes WHERE status='Pendiente'").fetchone()[0],
        "classes": db.execute("SELECT COUNT(*) FROM classes").fetchone()[0],
    }
    recent = db.execute("""SELECT c.*,u.full_name FROM classes c JOIN users u ON u.id=c.user_id
                         ORDER BY c.submitted_at DESC LIMIT 6""").fetchall()
    today_attendance = db.execute("""SELECT a.*,u.full_name FROM attendance a JOIN users u ON u.id=a.user_id
                                  WHERE a.attendance_date=? ORDER BY a.marked_at DESC""", (today_str,)).fetchall()
    return render_template("admin_dashboard.html", stats=stats, recent=recent, today_attendance=today_attendance)


@app.route("/administrador/docentes", methods=["GET", "POST"])
@role_required("admin")
@password_change_required
def admin_teachers():
    db = get_db()
    if request.method == "POST":
        dni = request.form.get("dni", "").strip()
        full_name = request.form.get("full_name", "").strip()
        area = request.form.get("area", "").strip()
        initial_password = request.form.get("initial_password", "Docente2027*")
        if not dni.isdigit() or len(dni) not in (8,):
            flash("El DNI debe tener 8 dígitos.", "warning")
        elif not full_name:
            flash("Ingresa los nombres y apellidos del docente.", "warning")
        elif len(initial_password) < 8:
            flash("La contraseña inicial debe tener al menos 8 caracteres.", "warning")
        else:
            try:
                db.execute("""INSERT INTO users(username,full_name,role,area,password_hash,must_change_password)
                              VALUES(?,?,'teacher',?,?,1)""",
                           (dni, full_name, area, generate_password_hash(initial_password)))
                db.commit()
                flash(f"Docente registrado. Usuario: {dni}. Clave inicial: {initial_password}. Deberá cambiarla al ingresar.", "success")
                return redirect(url_for("admin_teachers"))
            except sqlite3.IntegrityError:
                flash("Ya existe una cuenta con ese DNI.", "danger")
    teachers = db.execute("SELECT * FROM users WHERE role='teacher' ORDER BY full_name").fetchall()
    return render_template("admin_teachers.html", teachers=teachers)


@app.route("/administrador/docentes/<int:user_id>/estado", methods=["POST"])
@role_required("admin")
@password_change_required
def toggle_teacher(user_id):
    db = get_db()
    teacher = db.execute("SELECT * FROM users WHERE id=? AND role='teacher'", (user_id,)).fetchone()
    if not teacher:
        abort(404)
    db.execute("UPDATE users SET active=? WHERE id=?", (0 if teacher["active"] else 1, user_id))
    db.commit()
    flash("Estado de la cuenta actualizado.", "success")
    return redirect(url_for("admin_teachers"))


@app.route("/administrador/docentes/<int:user_id>/restablecer", methods=["POST"])
@role_required("admin")
@password_change_required
def reset_teacher_password(user_id):
    db = get_db()
    teacher = db.execute("SELECT * FROM users WHERE id=? AND role='teacher'", (user_id,)).fetchone()
    if not teacher:
        abort(404)
    temporary = "Docente2027*"
    db.execute("UPDATE users SET password_hash=?,must_change_password=1 WHERE id=?",
               (generate_password_hash(temporary), user_id))
    db.commit()
    flash(f"Clave restablecida para {teacher['full_name']}. Nueva clave temporal: {temporary}", "success")
    return redirect(url_for("admin_teachers"))


@app.route("/administrador/asistencias")
@role_required("admin")
@password_change_required
def admin_attendance():
    selected_date = request.args.get("fecha", today_local().isoformat())
    rows = get_db().execute("""SELECT a.*,u.full_name,u.username,u.area FROM attendance a
                           JOIN users u ON u.id=a.user_id WHERE a.attendance_date=?
                           ORDER BY u.full_name""", (selected_date,)).fetchall()
    teachers = get_db().execute("SELECT id,full_name FROM users WHERE role='teacher' AND active=1 ORDER BY full_name").fetchall()
    return render_template("admin_attendance.html", rows=rows, selected_date=selected_date, teachers=teachers)


@app.route("/administrador/clases")
@role_required("admin")
@password_change_required
def admin_classes():
    status = request.args.get("estado", "Todos")
    query = """SELECT c.*,u.full_name,u.username FROM classes c JOIN users u ON u.id=c.user_id"""
    params = []
    if status in ("Pendiente", "Revisada"):
        query += " WHERE c.status=?"
        params.append(status)
    query += " ORDER BY c.submitted_at DESC"
    rows = get_db().execute(query, params).fetchall()
    return render_template("admin_classes.html", rows=rows, selected_status=status)


@app.route("/administrador/clases/<int:class_id>")
@role_required("admin")
@password_change_required
def admin_class_detail(class_id):
    row = get_db().execute("""SELECT c.*,u.full_name,u.username FROM classes c JOIN users u ON u.id=c.user_id
                          WHERE c.id=?""", (class_id,)).fetchone()
    if not row:
        abort(404)
    return render_template("class_detail.html", item=row, is_admin=True)


@app.route("/administrador/clases/<int:class_id>/revisar", methods=["POST"])
@role_required("admin")
@password_change_required
def review_class(class_id):
    db = get_db()
    row = db.execute("SELECT id FROM classes WHERE id=?", (class_id,)).fetchone()
    if not row:
        abort(404)
    db.execute("UPDATE classes SET status='Revisada',reviewed_at=? WHERE id=?",
               (now_local().strftime("%Y-%m-%d %H:%M:%S"), class_id))
    db.commit()
    flash("La clase fue marcada como revisada.", "success")
    return redirect(url_for("admin_class_detail", class_id=class_id))


@app.route("/docente")
@role_required("teacher")
@password_change_required
def teacher_dashboard():
    user = current_user()
    today_str = today_local().isoformat()
    db = get_db()
    attendance = db.execute("SELECT * FROM attendance WHERE user_id=? AND attendance_date=?",
                            (user["id"], today_str)).fetchone()
    count = db.execute("SELECT COUNT(*) FROM classes WHERE user_id=?", (user["id"],)).fetchone()[0]
    pending = db.execute("SELECT COUNT(*) FROM classes WHERE user_id=? AND status='Pendiente'", (user["id"],)).fetchone()[0]
    recent = db.execute("SELECT * FROM classes WHERE user_id=? ORDER BY submitted_at DESC LIMIT 5",
                        (user["id"],)).fetchall()
    return render_template("teacher_dashboard.html", attendance=attendance, count=count, pending=pending, recent=recent)


@app.route("/docente/asistencia", methods=["POST"])
@role_required("teacher")
@password_change_required
def mark_attendance():
    user = current_user()
    status = request.form.get("status", "")
    note = request.form.get("note", "").strip()
    if status not in ("Presente", "Tardanza", "Justificado"):
        flash("Selecciona un estado de asistencia válido.", "warning")
    else:
        try:
            get_db().execute("""INSERT INTO attendance(user_id,attendance_date,status,marked_at,note)
                              VALUES(?,?,?,?,?)""",
                             (user["id"], today_local().isoformat(), status,
                              now_local().strftime("%Y-%m-%d %H:%M:%S"), note))
            get_db().commit()
            flash("Tu asistencia quedó registrada.", "success")
        except sqlite3.IntegrityError:
            flash("Ya registraste tu asistencia de hoy.", "info")
    return redirect(url_for("teacher_dashboard"))


@app.route("/docente/clases/nueva", methods=["GET", "POST"])
@role_required("teacher")
@password_change_required
def new_class():
    if request.method == "POST":
        fields = {
            "class_date": request.form.get("class_date", "").strip(),
            "level": request.form.get("level", "").strip(),
            "grade": request.form.get("grade", "").strip(),
            "section": request.form.get("section", "").strip(),
            "area": request.form.get("area", "").strip(),
            "title": request.form.get("title", "").strip(),
            "competency": request.form.get("competency", "").strip(),
            "purpose": request.form.get("purpose", "").strip(),
            "activities": request.form.get("activities", "").strip(),
            "observations": request.form.get("observations", "").strip(),
        }
        try:
            duration = int(request.form.get("duration", "0") or 0)
        except ValueError:
            duration = 0
        upload = request.files.get("document")
        missing = [key for key in ("class_date", "level", "grade", "section", "area", "title") if not fields[key]]
        if missing:
            flash("Completa la fecha, nivel, grado, sección, área y título de la clase.", "warning")
        elif not upload or not upload.filename:
            flash("Adjunta el documento de tu clase en PDF, DOC o DOCX.", "warning")
        elif not allowed_file(upload.filename):
            flash("Formato no permitido. Solo se aceptan PDF, DOC y DOCX.", "danger")
        else:
            original = secure_filename(upload.filename) or "documento"
            extension = original.rsplit(".", 1)[1].lower()
            stored = f"{uuid.uuid4().hex}.{extension}"
            upload.save(UPLOAD_DIR / stored)
            user = current_user()
            db = get_db()
            db.execute("""INSERT INTO classes(user_id,class_date,level,grade,section,area,title,competency,
                       purpose,activities,duration,observations,original_filename,stored_filename,submitted_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (user["id"], fields["class_date"], fields["level"], fields["grade"], fields["section"],
                        fields["area"], fields["title"], fields["competency"], fields["purpose"],
                        fields["activities"], duration, fields["observations"], original, stored,
                        now_local().strftime("%Y-%m-%d %H:%M:%S")))
            db.commit()
            flash("¡Clase enviada al administrador correctamente!", "success")
            return redirect(url_for("teacher_history"))
    return render_template("new_class.html")


@app.route("/docente/historial")
@role_required("teacher")
@password_change_required
def teacher_history():
    user = current_user()
    rows = get_db().execute("SELECT * FROM classes WHERE user_id=? ORDER BY submitted_at DESC", (user["id"],)).fetchall()
    return render_template("teacher_history.html", rows=rows)


@app.route("/documento/<int:class_id>")
@login_required
def download_document(class_id):
    user = current_user()
    row = get_db().execute("SELECT * FROM classes WHERE id=?", (class_id,)).fetchone()
    if not row:
        abort(404)
    if user["role"] != "admin" and row["user_id"] != user["id"]:
        abort(403)
    path = UPLOAD_DIR / row["stored_filename"]
    if not path.is_file():
        abort(404, description="El archivo ya no está disponible en el servidor.")
    return send_file(path, as_attachment=True, download_name=row["original_filename"])


@app.errorhandler(413)
def too_large(_error):
    flash("El archivo supera el límite de 15 MB.", "danger")
    return redirect(request.referrer or url_for("new_class"))


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="No tienes permiso para acceder a esta sección."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="No encontramos la página o el archivo solicitado."), 404


if __name__ == "__main__":
    host = os.environ.get("AIP_HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", os.environ.get("AIP_PORT", "5000")))
    app.run(host=host, port=port, debug=False)
