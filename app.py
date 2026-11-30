from flask import Flask, flash, redirect, render_template, request, url_for
from markupsafe import escape
from flask_login import (
    LoginManager, UserMixin, login_user, login_required, logout_user, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

app.config["SECRET_KEY"] = "secret"
login_manager = LoginManager()
login_manager.init_app(app)

class User(UserMixin): 
    def __init__(self, id, email, password_hash):
        self.id = id 
        self.email = email
        self.password_hash = password_hash

USERS = {
    "1": User("1", "sample@gmail.com", generate_password_hash("secret"))
}

@login_manager.user_loader
def load_user(user_id):
    return USERS.get(user_id)

@app.route('/')
def home():
    return render_template("index.html")

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get("email").strip().lower()
        password = request.form.get("password")
        user = next((u for u in USERS.values() if u.email == email), None)
        if user and check_password_hash(user.password_hash, password):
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


