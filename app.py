from flask import Flask, flash, redirect, render_template, request, url_for
from markupsafe import escape
from flask_login import (
    LoginManager, UserMixin, login_user, login_required, logout_user, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import select, exists, func, case, delete, update, distinct
import re 

app = Flask(__name__)
app.config["SECRET_KEY"] = "secret"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///booking.db"
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)

class User(UserMixin, db.Model): 
    id = db.Column(db.Integer, primary_key = True)
    name = db.Column(db.String, nullable = False)
    email = db.Column(db.String, unique = True, nullable = False)
    password = db.Column(db.String, unique = True, nullable = False)
    password_hash = db.Column(db.String(255), nullable = False)

    def __init__(self, name, email, password):
        self.name = name
        self.email = email
        self.password = password

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

with app.app_context():
    db.create_all()

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

@app.route('/')
def home():
    return render_template("index.html")

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get("email").strip().lower()
        password = request.form.get("password")
        user = db.session.scalar(db.select(User).where(User.email == email))
        if user and user.check_password(user, password):
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Invalid email or password", "danger")
    return render_template('login.html')

@app.route('/about')
def about():
    return "Welcome to the About Page"

@app.route('/hello/<name>')
def hello(name):
    return f"<h1>Hello, {name}!</h1>"

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for("home"))

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

EMAIL_RE = r"[a-zA-Z0-9](?:[a-zA-Z0-9.]*[a-zA-Z0-9])?@[a-zA-Z0-9]+\.[a-zA-Z0-9]+"
PASSWORD_RE = r"[a-zA-Z0-9]{8, 32}"
NAME_RE = r"[A-Z](?:[a-z]*)? [A-Z](?:[a-z]*)?"

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get("name")
        email = request.form.get("email").strip().lower()
        password = request.form.get("password").strip()

        stmt = (
            select(exists().where((User.email == email) or (User.password == password)))
        )

        if not re.fullmatch(NAME_RE, name):
            flash("Invalid name", "danger")
        elif not re.fullmatch(EMAIL_RE, email):
            flash("Invalid email", "danger")
        elif not re.fullmatch(PASSWORD_RE, password):
            flash("Invalid password", "danger")
        elif db.session.scalar(stmt):
            flash("Email or password already taken", "danger")
        else:
            new_user = User(name, email, password)
            new_user.set_password(password)
            db.session.add(new_user)
            db.session.commit()

    return render_template('register.html')