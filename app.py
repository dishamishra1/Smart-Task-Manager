import os
from datetime import date, datetime
from functools import wraps

from flask import Flask, jsonify, request, session
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import case, func
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-change-me")
# MySQL: mysql+pymysql://user:password@localhost/taskmanager  (falls back to SQLite for quick runs)
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///tasks.db")
db = SQLAlchemy(app)

STATUSES = ("Pending", "In Progress", "Completed")
PRIORITIES = ("Low", "Medium", "High")


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)


class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, default="")
    category = db.Column(db.String(50), default="General")
    priority = db.Column(db.String(10), default="Medium")
    status = db.Column(db.String(15), default="Pending", index=True)
    deadline = db.Column(db.Date, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        overdue = bool(self.deadline and self.deadline < date.today() and self.status != "Completed")
        return dict(id=self.id, title=self.title, description=self.description, category=self.category,
                    priority=self.priority, status=self.status, overdue=overdue,
                    deadline=self.deadline.isoformat() if self.deadline else None)


with app.app_context():
    db.create_all()


def err(msg, code=400):
    return jsonify(error=msg), code


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "uid" not in session:
            return err("Please log in to continue", 401)
        return f(*args, **kwargs)
    return wrapper


def parse_task(data, partial=False):
    out = {}
    if not partial or "title" in data:
        title = (data.get("title") or "").strip()
        if not title or len(title) > 120:
            raise ValueError("Title is required (max 120 characters)")
        out["title"] = title
    for key, allowed in (("status", STATUSES), ("priority", PRIORITIES)):
        if key in data:
            if data[key] not in allowed:
                raise ValueError(f"{key.capitalize()} must be one of: {', '.join(allowed)}")
            out[key] = data[key]
    if "deadline" in data:
        try:
            out["deadline"] = date.fromisoformat(data["deadline"]) if data["deadline"] else None
        except (ValueError, TypeError):
            raise ValueError("Deadline must be a valid date (YYYY-MM-DD)")
    for key in ("description", "category"):
        if key in data:
            out[key] = (data[key] or "").strip()[:500] or ("General" if key == "category" else "")
    return out


@app.errorhandler(ValueError)
def handle_value_error(e):
    return err(str(e), 400)


@app.errorhandler(404)
def handle_404(e):
    return err("Not found", 404)


@app.errorhandler(500)
def handle_500(e):
    return err("Something went wrong on the server", 500)


@app.get("/")
def index():
    return app.send_static_file("index.html")


# ---------- auth ----------
@app.post("/api/auth/register")
def register():
    d = request.get_json(silent=True) or {}
    name, email, pw = (d.get("name") or "").strip(), (d.get("email") or "").strip().lower(), d.get("password") or ""
    if not name or "@" not in email or len(pw) < 6:
        return err("Enter your name, a valid email and a password of at least 6 characters")
    if User.query.filter_by(email=email).first():
        return err("This email is already registered", 409)
    user = User(name=name, email=email, password_hash=generate_password_hash(pw))
    db.session.add(user)
    db.session.commit()
    session["uid"] = user.id
    return jsonify(name=user.name), 201


@app.post("/api/auth/login")
def login():
    d = request.get_json(silent=True) or {}
    user = User.query.filter_by(email=(d.get("email") or "").strip().lower()).first()
    if not user or not check_password_hash(user.password_hash, d.get("password") or ""):
        return err("Incorrect email or password", 401)
    session["uid"] = user.id
    return jsonify(name=user.name)


@app.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/auth/me")
@login_required
def me():
    return jsonify(name=db.session.get(User, session["uid"]).name)


# ---------- tasks ----------
def own_task(tid):
    task = db.session.get(Task, tid)
    return task if task and task.user_id == session["uid"] else None


@app.get("/api/tasks")
@login_required
def list_tasks():
    q, a = Task.query.filter_by(user_id=session["uid"]), request.args
    if a.get("search"):
        q = q.filter(Task.title.ilike(f"%{a['search']}%"))
    for field in ("status", "priority", "category"):
        if a.get(field):
            q = q.filter(getattr(Task, field) == a[field])
    q = q.order_by(Task.deadline.is_(None), Task.deadline, Task.created_at.desc())
    return jsonify([t.to_dict() for t in q.all()])


@app.post("/api/tasks")
@login_required
def create_task():
    task = Task(user_id=session["uid"], **parse_task(request.get_json(silent=True) or {}))
    db.session.add(task)
    db.session.commit()
    return jsonify(task.to_dict()), 201


@app.route("/api/tasks/<int:tid>", methods=["PUT", "PATCH"])
@login_required
def update_task(tid):
    task = own_task(tid)
    if not task:
        return err("Task not found", 404)
    for key, value in parse_task(request.get_json(silent=True) or {}, partial=True).items():
        setattr(task, key, value)
    db.session.commit()
    return jsonify(task.to_dict())


@app.delete("/api/tasks/<int:tid>")
@login_required
def delete_task(tid):
    task = own_task(tid)
    if not task:
        return err("Task not found", 404)
    db.session.delete(task)
    db.session.commit()
    return jsonify(ok=True)


# ---------- dashboard ----------
@app.get("/api/dashboard/stats")
@login_required
def stats():
    count = lambda cond: func.sum(case((cond, 1), else_=0))
    row = db.session.query(
        func.count(Task.id),
        count(Task.status == "Pending"),
        count(Task.status == "In Progress"),
        count(Task.status == "Completed"),
        count((Task.deadline < date.today()) & (Task.status != "Completed")),
    ).filter(Task.user_id == session["uid"]).one()
    total, pending, progress, done, overdue = (int(x or 0) for x in row)
    return jsonify(total=total, pending=pending, in_progress=progress, completed=done, overdue=overdue,
                   completion_rate=round(done * 100 / total) if total else 0)


if __name__ == "__main__":
    app.run(debug=True)
