"""HRSync - a small Human Resource Management System built with Flask + SQLite.

Run:  python app.py   then open http://127.0.0.1:5000
"""
import csv
import io
import os
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps

from flask import (Flask, Response, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
DB_PATH = os.path.join(INSTANCE_DIR, "hrsync.db")
os.makedirs(INSTANCE_DIR, exist_ok=True)

app = Flask(__name__)


def _secret_key():
    """Keep one secret key per install so logins survive restarts."""
    path = os.path.join(INSTANCE_DIR, "secret_key")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()


app.config["SECRET_KEY"] = os.environ.get("HRSYNC_SECRET_KEY") or _secret_key()

DEPARTMENTS = ["Engineering", "Human Resources", "Finance", "Sales", "Marketing", "Operations"]
LEAVE_TYPES = ["Casual Leave", "Sick Leave", "Earned Leave", "Unpaid Leave"]
ATTENDANCE_STATUSES = ["Present", "Absent", "Half Day", "Leave"]

# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS employees (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_code      TEXT UNIQUE NOT NULL,
    name          TEXT NOT NULL,
    email         TEXT UNIQUE NOT NULL,
    phone         TEXT,
    department    TEXT NOT NULL,
    designation   TEXT NOT NULL,
    joining_date  TEXT NOT NULL,
    basic_salary  REAL NOT NULL,
    status        TEXT NOT NULL DEFAULT 'Active'
);
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'employee')),
    employee_id   INTEGER REFERENCES employees(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS attendance (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id  INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    date         TEXT NOT NULL,
    status       TEXT NOT NULL,
    UNIQUE (employee_id, date)
);
CREATE TABLE IF NOT EXISTS leaves (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id  INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    leave_type   TEXT NOT NULL,
    from_date    TEXT NOT NULL,
    to_date      TEXT NOT NULL,
    reason       TEXT,
    status       TEXT NOT NULL DEFAULT 'Pending',
    applied_on   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payroll (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id  INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    month        TEXT NOT NULL,
    basic        REAL, hra REAL, allowance REAL,
    pf           REAL, tax REAL, lop REAL, lop_days REAL,
    net          REAL,
    generated_on TEXT,
    UNIQUE (employee_id, month)
);
CREATE TABLE IF NOT EXISTS jobs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    title        TEXT NOT NULL,
    department   TEXT NOT NULL,
    location     TEXT NOT NULL,
    openings     INTEGER NOT NULL DEFAULT 1,
    description  TEXT,
    status       TEXT NOT NULL DEFAULT 'Open',
    posted_on    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    at      TEXT NOT NULL,
    actor   TEXT NOT NULL,
    action  TEXT NOT NULL
);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def audit(action):
    db = get_db()
    db.execute("INSERT INTO audit_log (at, actor, action) VALUES (?, ?, ?)",
               (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), session.get("username", "system"), action))


def init_db():
    """Create tables and, on first run, load demo data."""
    with app.app_context():
        db = get_db()
        db.executescript(SCHEMA)
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            seed_demo_data(db)
        db.commit()


def seed_demo_data(db):
    db.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
               ("admin", generate_password_hash("admin123")))
    people = [
        ("EMP001", "Priya Sharma", "priya.sharma@hrsync.local", "9876500001", "Engineering", "Software Engineer", "2022-07-01", 55000),
        ("EMP002", "Rahul Verma", "rahul.verma@hrsync.local", "9876500002", "Finance", "Accountant", "2021-03-15", 42000),
        ("EMP003", "Anjali Reddy", "anjali.reddy@hrsync.local", "9876500003", "Human Resources", "HR Executive", "2023-01-10", 38000),
        ("EMP004", "Kiran Kumar", "kiran.kumar@hrsync.local", "9876500004", "Sales", "Sales Manager", "2020-11-02", 60000),
        ("EMP005", "Sneha Patel", "sneha.patel@hrsync.local", "9876500005", "Marketing", "Marketing Analyst", "2023-06-19", 45000),
        ("EMP006", "Arjun Rao", "arjun.rao@hrsync.local", "9876500006", "Engineering", "Senior Developer", "2019-08-26", 85000),
    ]
    for p in people:
        cur = db.execute("""INSERT INTO employees (emp_code, name, email, phone, department, designation,
                            joining_date, basic_salary) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", p)
        db.execute("INSERT INTO users (username, password_hash, role, employee_id) VALUES (?, ?, 'employee', ?)",
                   (p[0].lower(), generate_password_hash("emp123"), cur.lastrowid))

    # Attendance for the last 15 working days, with a fixed, repeatable pattern.
    emp_ids = [r[0] for r in db.execute("SELECT id FROM employees ORDER BY id")]
    day, added = date.today() - timedelta(days=1), 0
    while added < 15:
        if day.weekday() < 5:
            for i, eid in enumerate(emp_ids):
                n = (day.toordinal() + i * 7) % 17
                status = "Absent" if n == 0 else "Half Day" if n == 5 else "Present"
                db.execute("INSERT INTO attendance (employee_id, date, status) VALUES (?, ?, ?)",
                           (eid, day.isoformat(), status))
            added += 1
        day -= timedelta(days=1)

    today = date.today()
    db.execute("""INSERT INTO leaves (employee_id, leave_type, from_date, to_date, reason, status, applied_on)
                  VALUES (?, 'Sick Leave', ?, ?, 'Fever', 'Pending', ?)""",
               (emp_ids[0], (today + timedelta(days=2)).isoformat(), (today + timedelta(days=3)).isoformat(), today.isoformat()))
    db.execute("""INSERT INTO leaves (employee_id, leave_type, from_date, to_date, reason, status, applied_on)
                  VALUES (?, 'Casual Leave', ?, ?, 'Family function', 'Approved', ?)""",
               (emp_ids[3], (today + timedelta(days=7)).isoformat(), (today + timedelta(days=7)).isoformat(), today.isoformat()))

    jobs = [
        ("Python Developer", "Engineering", "Hyderabad", 2, "Build and maintain backend services using Python and Flask."),
        ("HR Recruiter", "Human Resources", "Hyderabad", 1, "Own end-to-end hiring for technical and non-technical roles."),
        ("Sales Executive", "Sales", "Bengaluru", 3, "Grow client accounts across South India."),
    ]
    for j in jobs:
        db.execute("""INSERT INTO jobs (title, department, location, openings, description, posted_on)
                      VALUES (?, ?, ?, ?, ?, ?)""", (*j, today.isoformat()))


# --------------------------------------------------------------------------
# Auth helpers
# --------------------------------------------------------------------------
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def is_admin():
    return session.get("role") == "admin"


@app.context_processor
def inject_globals():
    return {"is_admin": is_admin(), "current_user": session.get("username"), "today": date.today().isoformat()}


# --------------------------------------------------------------------------
# Login / logout
# --------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.update(user_id=user["id"], username=user["username"], role=user["role"],
                           employee_id=user["employee_id"])
            audit("Logged in")
            get_db().commit()
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    if "user_id" in session:
        audit("Logged out")
        get_db().commit()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
@app.route("/")
@login_required
def dashboard():
    db = get_db()
    month = date.today().strftime("%Y-%m")
    if is_admin():
        stats = {
            "employees": db.execute("SELECT COUNT(*) FROM employees WHERE status='Active'").fetchone()[0],
            "pending_leaves": db.execute("SELECT COUNT(*) FROM leaves WHERE status='Pending'").fetchone()[0],
            "open_jobs": db.execute("SELECT COALESCE(SUM(openings),0) FROM jobs WHERE status='Open'").fetchone()[0],
            "payroll": db.execute("SELECT COALESCE(SUM(net),0) FROM payroll WHERE month=?", (month,)).fetchone()[0],
        }
        att = db.execute("""SELECT SUM(CASE status WHEN 'Present' THEN 1 WHEN 'Half Day' THEN 0.5 ELSE 0 END) AS p,
                                   COUNT(*) AS n FROM attendance WHERE substr(date,1,7)=?""", (month,)).fetchone()
        stats["attendance_rate"] = round(100 * (att["p"] or 0) / att["n"], 1) if att["n"] else 0
        by_dept = db.execute("""SELECT department, COUNT(*) AS n FROM employees WHERE status='Active'
                                GROUP BY department ORDER BY n DESC""").fetchall()
        max_dept = max([r["n"] for r in by_dept], default=1)
        pending = db.execute("""SELECT l.*, e.name FROM leaves l JOIN employees e ON e.id=l.employee_id
                                WHERE l.status='Pending' ORDER BY l.from_date LIMIT 5""").fetchall()
        absentees = db.execute("""SELECT e.name, e.department, COUNT(*) AS days FROM attendance a
                                  JOIN employees e ON e.id=a.employee_id
                                  WHERE a.status='Absent' AND substr(a.date,1,7)=?
                                  GROUP BY e.id ORDER BY days DESC LIMIT 5""", (month,)).fetchall()
        return render_template("dashboard_admin.html", stats=stats, by_dept=by_dept, max_dept=max_dept,
                               pending=pending, absentees=absentees, month=month)

    eid = session["employee_id"]
    emp = db.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()
    summary = {s: db.execute("SELECT COUNT(*) FROM attendance WHERE employee_id=? AND status=? AND substr(date,1,7)=?",
                             (eid, s, month)).fetchone()[0] for s in ATTENDANCE_STATUSES}
    leaves = db.execute("SELECT * FROM leaves WHERE employee_id=? ORDER BY applied_on DESC LIMIT 5", (eid,)).fetchall()
    payslip = db.execute("SELECT * FROM payroll WHERE employee_id=? ORDER BY month DESC LIMIT 1", (eid,)).fetchone()
    return render_template("dashboard_employee.html", emp=emp, summary=summary, leaves=leaves, payslip=payslip, month=month)


# --------------------------------------------------------------------------
# Employees
# --------------------------------------------------------------------------
@app.route("/employees")
@admin_required
def employees():
    q = request.args.get("q", "").strip()
    dept = request.args.get("department", "")
    sql, params = "SELECT * FROM employees WHERE 1=1", []
    if q:
        sql += " AND (name LIKE ? OR emp_code LIKE ? OR email LIKE ? OR designation LIKE ?)"
        params += [f"%{q}%"] * 4
    if dept:
        sql += " AND department = ?"
        params.append(dept)
    rows = get_db().execute(sql + " ORDER BY emp_code", params).fetchall()
    return render_template("employees.html", employees=rows, q=q, dept=dept, departments=DEPARTMENTS)


def _employee_form_errors(form, creating, emp_id=None):
    errors = []
    for field in ["emp_code", "name", "email", "department", "designation", "joining_date", "basic_salary"]:
        if not form.get(field, "").strip():
            errors.append(f"{field.replace('_', ' ').title()} is required.")
    email = form.get("email", "")
    if email and ("@" not in email or "." not in email.split("@")[-1]):
        errors.append("Enter a valid email address.")
    phone = form.get("phone", "").strip()
    if phone and (not phone.isdigit() or len(phone) != 10):
        errors.append("Phone number must be 10 digits.")
    try:
        if float(form.get("basic_salary") or 0) <= 0:
            errors.append("Basic salary must be greater than zero.")
    except ValueError:
        errors.append("Basic salary must be a number.")
    if creating and len(form.get("password", "")) < 6:
        errors.append("Login password must be at least 6 characters.")
    db = get_db()
    for col in ("emp_code", "email"):
        row = db.execute(f"SELECT id FROM employees WHERE {col} = ?", (form.get(col, "").strip(),)).fetchone()
        if row and row["id"] != emp_id:
            errors.append(f"{col.replace('_', ' ').title()} already exists.")
    return errors


@app.route("/employees/new", methods=["GET", "POST"])
@admin_required
def employee_new():
    form = request.form
    if request.method == "POST":
        errors = _employee_form_errors(form, creating=True)
        if not errors:
            db = get_db()
            code = form["emp_code"].strip().upper()
            cur = db.execute("""INSERT INTO employees (emp_code, name, email, phone, department, designation,
                                joining_date, basic_salary, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                             (code, form["name"].strip(), form["email"].strip(), form.get("phone", "").strip(),
                              form["department"], form["designation"].strip(), form["joining_date"],
                              float(form["basic_salary"]), form.get("status", "Active")))
            db.execute("INSERT INTO users (username, password_hash, role, employee_id) VALUES (?, ?, 'employee', ?)",
                       (code.lower(), generate_password_hash(form["password"]), cur.lastrowid))
            audit(f"Added employee {code}")
            db.commit()
            flash(f"Employee {code} added. They can log in with username '{code.lower()}'.", "success")
            return redirect(url_for("employees"))
        for e in errors:
            flash(e, "error")
    return render_template("employee_form.html", emp=form.to_dict(), creating=True, departments=DEPARTMENTS)


@app.route("/employees/<int:emp_id>/edit", methods=["GET", "POST"])
@admin_required
def employee_edit(emp_id):
    db = get_db()
    emp = db.execute("SELECT * FROM employees WHERE id=?", (emp_id,)).fetchone() or abort(404)
    if request.method == "POST":
        form = request.form
        errors = _employee_form_errors(form, creating=False, emp_id=emp_id)
        if not errors:
            db.execute("""UPDATE employees SET emp_code=?, name=?, email=?, phone=?, department=?, designation=?,
                          joining_date=?, basic_salary=?, status=? WHERE id=?""",
                       (form["emp_code"].strip().upper(), form["name"].strip(), form["email"].strip(),
                        form.get("phone", "").strip(), form["department"], form["designation"].strip(),
                        form["joining_date"], float(form["basic_salary"]), form.get("status", "Active"), emp_id))
            if form.get("password"):
                if len(form["password"]) < 6:
                    flash("Password not changed: it must be at least 6 characters.", "error")
                else:
                    db.execute("UPDATE users SET password_hash=? WHERE employee_id=?",
                               (generate_password_hash(form["password"]), emp_id))
            audit(f"Updated employee {form['emp_code'].strip().upper()}")
            db.commit()
            flash("Employee updated.", "success")
            return redirect(url_for("employees"))
        for e in errors:
            flash(e, "error")
        emp = form.to_dict()
    return render_template("employee_form.html", emp=dict(emp), creating=False, emp_id=emp_id, departments=DEPARTMENTS)


@app.route("/employees/<int:emp_id>/delete", methods=["POST"])
@admin_required
def employee_delete(emp_id):
    db = get_db()
    emp = db.execute("SELECT emp_code FROM employees WHERE id=?", (emp_id,)).fetchone() or abort(404)
    db.execute("DELETE FROM employees WHERE id=?", (emp_id,))
    audit(f"Deleted employee {emp['emp_code']}")
    db.commit()
    flash(f"Employee {emp['emp_code']} deleted.", "success")
    return redirect(url_for("employees"))


@app.route("/employees/export")
@admin_required
def employees_export():
    rows = get_db().execute("""SELECT emp_code, name, email, phone, department, designation, joining_date,
                               basic_salary, status FROM employees ORDER BY emp_code""").fetchall()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Code", "Name", "Email", "Phone", "Department", "Designation", "Joining Date", "Basic Salary", "Status"])
    writer.writerows([tuple(r) for r in rows])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=employees.csv"})


@app.route("/profile")
@login_required
def profile():
    if is_admin():
        return redirect(url_for("employees"))
    emp = get_db().execute("SELECT * FROM employees WHERE id=?", (session["employee_id"],)).fetchone()
    return render_template("profile.html", emp=emp)


# --------------------------------------------------------------------------
# Attendance
# --------------------------------------------------------------------------
@app.route("/attendance", methods=["GET", "POST"])
@login_required
def attendance():
    db = get_db()
    if is_admin():
        day = request.values.get("date") or date.today().isoformat()
        if request.method == "POST":
            for key, status in request.form.items():
                if key.startswith("status_") and status in ATTENDANCE_STATUSES:
                    db.execute("""INSERT INTO attendance (employee_id, date, status) VALUES (?, ?, ?)
                                  ON CONFLICT(employee_id, date) DO UPDATE SET status=excluded.status""",
                               (int(key[7:]), day, status))
            audit(f"Marked attendance for {day}")
            db.commit()
            flash(f"Attendance saved for {day}.", "success")
            return redirect(url_for("attendance", date=day))
        rows = db.execute("""SELECT e.id, e.emp_code, e.name, e.department, a.status FROM employees e
                             LEFT JOIN attendance a ON a.employee_id=e.id AND a.date=?
                             WHERE e.status='Active' ORDER BY e.emp_code""", (day,)).fetchall()
        return render_template("attendance_admin.html", rows=rows, day=day, statuses=ATTENDANCE_STATUSES)

    month = request.args.get("month") or date.today().strftime("%Y-%m")
    rows = db.execute("""SELECT * FROM attendance WHERE employee_id=? AND substr(date,1,7)=? ORDER BY date DESC""",
                      (session["employee_id"], month)).fetchall()
    return render_template("attendance_employee.html", rows=rows, month=month)


# --------------------------------------------------------------------------
# Leave management
# --------------------------------------------------------------------------
@app.route("/leaves", methods=["GET", "POST"])
@login_required
def leaves():
    db = get_db()
    if request.method == "POST" and not is_admin():
        f = request.form
        try:
            start, end = date.fromisoformat(f["from_date"]), date.fromisoformat(f["to_date"])
        except (KeyError, ValueError):
            flash("Please choose valid dates.", "error")
            return redirect(url_for("leaves"))
        if end < start:
            flash("'To' date cannot be before 'From' date.", "error")
        elif f.get("leave_type") not in LEAVE_TYPES:
            flash("Choose a leave type.", "error")
        else:
            db.execute("""INSERT INTO leaves (employee_id, leave_type, from_date, to_date, reason, applied_on)
                          VALUES (?, ?, ?, ?, ?, ?)""",
                       (session["employee_id"], f["leave_type"], start.isoformat(), end.isoformat(),
                        f.get("reason", "").strip(), date.today().isoformat()))
            audit(f"Applied for {f['leave_type']} {start} to {end}")
            db.commit()
            flash("Leave request submitted.", "success")
        return redirect(url_for("leaves"))

    if is_admin():
        status = request.args.get("status", "Pending")
        sql = """SELECT l.*, e.name, e.emp_code FROM leaves l JOIN employees e ON e.id=l.employee_id"""
        params = []
        if status != "All":
            sql += " WHERE l.status=?"
            params.append(status)
        rows = db.execute(sql + " ORDER BY l.from_date DESC", params).fetchall()
        return render_template("leaves_admin.html", rows=rows, status=status)

    rows = db.execute("SELECT * FROM leaves WHERE employee_id=? ORDER BY applied_on DESC, id DESC",
                      (session["employee_id"],)).fetchall()
    return render_template("leaves_employee.html", rows=rows, leave_types=LEAVE_TYPES)


@app.route("/leaves/<int:leave_id>/<action>", methods=["POST"])
@admin_required
def leave_decide(leave_id, action):
    if action not in ("approve", "reject"):
        abort(404)
    db = get_db()
    lv = db.execute("SELECT * FROM leaves WHERE id=?", (leave_id,)).fetchone() or abort(404)
    new_status = "Approved" if action == "approve" else "Rejected"
    db.execute("UPDATE leaves SET status=? WHERE id=?", (new_status, leave_id))
    if new_status == "Approved":
        # Mark each weekday of the leave on the attendance register.
        day, end = date.fromisoformat(lv["from_date"]), date.fromisoformat(lv["to_date"])
        mark = "Absent" if lv["leave_type"] == "Unpaid Leave" else "Leave"
        while day <= end:
            if day.weekday() < 5:
                db.execute("""INSERT INTO attendance (employee_id, date, status) VALUES (?, ?, ?)
                              ON CONFLICT(employee_id, date) DO UPDATE SET status=excluded.status""",
                           (lv["employee_id"], day.isoformat(), mark))
            day += timedelta(days=1)
    audit(f"{new_status} leave #{leave_id}")
    db.commit()
    flash(f"Leave {new_status.lower()}.", "success")
    return redirect(url_for("leaves"))


# --------------------------------------------------------------------------
# Payroll
# --------------------------------------------------------------------------
def calculate_pay(basic, lop_days):
    """Monthly salary breakdown.

    HRA 40% and special allowance 10% of basic; PF 12% of basic; loss of pay
    = basic / 30 per unpaid day; income tax: 10% of monthly gross above
    Rs 7,00,000 a year (a simplified slab for demonstration).
    """
    hra = round(basic * 0.40, 2)
    allowance = round(basic * 0.10, 2)
    gross = basic + hra + allowance
    pf = round(basic * 0.12, 2)
    lop = round(basic / 30 * lop_days, 2)
    tax = round(max(0.0, (gross - 700000 / 12) * 0.10), 2)
    net = round(gross - pf - tax - lop, 2)
    return dict(basic=basic, hra=hra, allowance=allowance, pf=pf, tax=tax, lop=lop, lop_days=lop_days, net=net)


@app.route("/payroll", methods=["GET", "POST"])
@login_required
def payroll():
    db = get_db()
    if not is_admin():
        rows = db.execute("SELECT * FROM payroll WHERE employee_id=? ORDER BY month DESC",
                          (session["employee_id"],)).fetchall()
        return render_template("payroll_employee.html", rows=rows)

    month = request.values.get("month") or date.today().strftime("%Y-%m")
    if request.method == "POST":
        emps = db.execute("SELECT * FROM employees WHERE status='Active'").fetchall()
        for e in emps:
            lop_days = db.execute("""SELECT COALESCE(SUM(CASE status WHEN 'Absent' THEN 1 WHEN 'Half Day' THEN 0.5 ELSE 0 END), 0)
                                     FROM attendance WHERE employee_id=? AND substr(date,1,7)=?""",
                                  (e["id"], month)).fetchone()[0]
            p = calculate_pay(e["basic_salary"], lop_days)
            db.execute("""INSERT INTO payroll (employee_id, month, basic, hra, allowance, pf, tax, lop, lop_days, net, generated_on)
                          VALUES (:eid, :month, :basic, :hra, :allowance, :pf, :tax, :lop, :lop_days, :net, :on)
                          ON CONFLICT(employee_id, month) DO UPDATE SET basic=excluded.basic, hra=excluded.hra,
                          allowance=excluded.allowance, pf=excluded.pf, tax=excluded.tax, lop=excluded.lop,
                          lop_days=excluded.lop_days, net=excluded.net, generated_on=excluded.generated_on""",
                       dict(p, eid=e["id"], month=month, on=datetime.now().strftime("%Y-%m-%d %H:%M")))
        audit(f"Generated payroll for {month}")
        db.commit()
        flash(f"Payroll generated for {len(emps)} employees for {month}.", "success")
        return redirect(url_for("payroll", month=month))

    rows = db.execute("""SELECT p.*, e.name, e.emp_code, e.department FROM payroll p
                         JOIN employees e ON e.id=p.employee_id WHERE p.month=? ORDER BY e.emp_code""",
                      (month,)).fetchall()
    total = sum(r["net"] for r in rows)
    return render_template("payroll_admin.html", rows=rows, month=month, total=total)


@app.route("/payroll/<int:pid>")
@login_required
def payslip(pid):
    p = get_db().execute("""SELECT p.*, e.name, e.emp_code, e.department, e.designation, e.email
                            FROM payroll p JOIN employees e ON e.id=p.employee_id WHERE p.id=?""",
                         (pid,)).fetchone() or abort(404)
    if not is_admin() and p["employee_id"] != session.get("employee_id"):
        abort(403)
    return render_template("payslip.html", p=p)


# --------------------------------------------------------------------------
# Recruitment
# --------------------------------------------------------------------------
@app.route("/jobs", methods=["GET", "POST"])
@login_required
def jobs():
    db = get_db()
    if request.method == "POST":
        if not is_admin():
            abort(403)
        f = request.form
        try:
            openings = int(f.get("openings") or 1)
        except ValueError:
            openings = 0
        if not f.get("title", "").strip() or not f.get("location", "").strip() or openings < 1:
            flash("Title, location and at least 1 opening are required.", "error")
        else:
            db.execute("""INSERT INTO jobs (title, department, location, openings, description, posted_on)
                          VALUES (?, ?, ?, ?, ?, ?)""",
                       (f["title"].strip(), f["department"], f["location"].strip(), openings,
                        f.get("description", "").strip(), date.today().isoformat()))
            audit(f"Posted job {f['title'].strip()}")
            db.commit()
            flash("Job posted.", "success")
        return redirect(url_for("jobs"))
    rows = db.execute("SELECT * FROM jobs ORDER BY status DESC, posted_on DESC, id DESC").fetchall()
    return render_template("jobs.html", rows=rows, departments=DEPARTMENTS)


@app.route("/jobs/<int:job_id>/toggle", methods=["POST"])
@admin_required
def job_toggle(job_id):
    db = get_db()
    job = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone() or abort(404)
    new = "Closed" if job["status"] == "Open" else "Open"
    db.execute("UPDATE jobs SET status=? WHERE id=?", (new, job_id))
    audit(f"{'Closed' if new == 'Closed' else 'Reopened'} job {job['title']}")
    db.commit()
    return redirect(url_for("jobs"))


# --------------------------------------------------------------------------
# Audit trail
# --------------------------------------------------------------------------
@app.route("/audit")
@admin_required
def audit_trail():
    rows = get_db().execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200").fetchall()
    return render_template("audit.html", rows=rows)


@app.template_filter("inr")
def inr(value):
    return f"₹{value:,.2f}"


@app.template_filter("weekday")
def weekday(iso_date):
    return date.fromisoformat(iso_date).strftime("%A")


init_db()

if __name__ == "__main__":
    app.run(debug=True)
