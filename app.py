from flask import Flask, flash, redirect, render_template, request, url_for, abort
from markupsafe import escape
from flask_login import (
    LoginManager, UserMixin, login_user, login_required, logout_user, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import select, exists, func, case, delete, update, distinct
import re 
from datetime import date, datetime, time, timedelta

app = Flask(__name__)
app.config["SECRET_KEY"] = "secret"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///booking.db"
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


EMAIL_RE = r"[a-zA-Z0-9](?:[a-zA-Z0-9.]*[a-zA-Z0-9])?@[a-zA-Z0-9]+\.[a-zA-Z0-9]+"
PASSWORD_RE = r"[a-zA-Z0-9]{8,32}"
NAME_RE = r"[A-Z](?:[a-z]*)? [A-Z](?:[a-z]*)?"

START_TIME = 9
END_TIME = 18
SLOT_DURATION = 60
CLOSED_DAYS = {5, 6}

class User(UserMixin, db.Model): 
    id = db.Column(db.Integer, primary_key = True)
    name = db.Column(db.String(255), nullable = False)
    email = db.Column(db.String, unique = True, nullable = False)
    # password = db.Column(db.String, unique = True, nullable = False)
    password_hash = db.Column(db.String(255), nullable = False)

    # def __init__(self, name, email, password):
    #     self.name = name
    #     self.email = email
    #     self.password = password

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Service(db.Model):
    id = db.Column(db.Integer, primary_key = True)
    name = db.Column(db.String(255), nullable = False)
    price_cents = db.Column(db.Integer, nullable = False, default = 10000)
    duration_minutes = db.Column(db.Integer, nullable = False, default = 60)
    active = db.Column(db.Boolean, nullable = False, default = True)

    @property 
    def price(self):
        return f"${self.price_cents / 100:.2f}"

class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False) 
    service_id = db.Column(db.Integer, db.ForeignKey("service.id"), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    customer = db.relationship("User", backref="bookings")
    service = db.relationship("Service")
    @property
    def end_time(self):
        return self.start_time + timedelta(minutes=self.service.duration_minutes)

with app.app_context():
    db.create_all()

@app.cli.command('seed')
def seed():
    if db.session.scalar(db.select(Service).limit(1)):
        print("Database already seeded.")
        return
    db.session.add_all([
        Service(name="Tennis Lesson 60 min", duration_minutes=60, price_cents=10000),
        Service(name="Group Tennis Lesson 60 min", duration_minutes=60, price_cents=5000),
        Service(name="Tennis Lesson Premium with Roger Federer", duration_minutes=60, price_cents=100000)
        ])
    db.session.commit()
    print("Database seeded.")

# @app.cli.command('seed')
# def seed():
#     if db.session.scalar(db.select(Booking).limit(1)):
#         print("Database already seeded.")
#         return
    
#     services = db.session.scalars(db.select(Service)).all()
#     start = datetime.now()
#     for service in services:
#         db.session.add(
#             Booking(customer_id=None, service_id=service.id, start_time=start)
#         )
#         start += timedelta(minutes=service.duration_minutes)
#         db.session.commit()
#     print("Database seeded.")

# @app.cli.command('seed')
# def seed():
#     dummy_user = User()
    
@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def available_slots(service, day): 
    if day.weekday() in CLOSED_DAYS:
        return []
    
    day_start = datetime.combine(day, time.min)
    opens = datetime.combine(day, time(START_TIME))
    closes = datetime.combine(day, time(END_TIME))
    duration = timedelta(minutes=service.duration_minutes)
    
    bookings = db.session.scalars(
        db.select(Booking).where(Booking.status != "cancelled", 
                                 Booking.start_time >= day_start,
                                 Booking.start_time <= day_start + timedelta(days=1))
    ).all()

    now = datetime.now()
    slots = []
    start = opens
    while start + duration <= closes:
        end = start + duration
        clash = any(start < b.end_time and end > b.start_time for b in bookings)
        if start > now and not clash:
            slots.append(start)
        start += timedelta(minutes=SLOT_DURATION)
    return slots


@app.route('/')
def home():
    services = db.session.scalars(
        db.select(Service).where(Service.active == True).order_by(Service.name)
    ).all()
    return render_template("index.html", services=services)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get("email").strip().lower()
        password = request.form.get("password")
        user = db.session.scalar(db.select(User).where(User.email == email))
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Invalid email or password", "danger")
    return render_template('login.html')

# @app.route('/about')
# def about():
#     return "Welcome to the About Page"

# @app.route('/hello/<name>')
# def hello(name):
#     return f"<h1>Hello, {escape(name)}!</h1>"

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for("home"))

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

@login_required
@app.route('/my-bookings')
def my_bookings():
    bookings = db.session.scalars(
        db.select(Booking).where(
            Booking.customer_id == current_user.id,
            Booking.status == "confirmed"
        ).order_by(Booking.start_time)
    ).all()
    return render_template("my_bookings.html", bookings=bookings)
    
@app.route('/make-booking', methods=['GET', 'POST'])
@login_required
def make_booking():
    # 1. Allow user to select the service, day, and time slot
    services = db.session.scalars(db.select(Service))
    selected_service = None
    slots = []
    selected_slot = None
    if request.method == 'POST':
        selected_service = db.session.get(Service, int(request.form.get('service')))

        if selected_service:
            day = datetime.today()
            for i in range(0, 6):
                slots.extend(available_slots(selected_service, day))
                day += timedelta(days=1)

            slot_value = request.form.get('slot')
            selected_slot = datetime.fromisoformat(slot_value) if slot_value else None
            # 2. Update booking slot with the user's id
            if selected_service and selected_slot:
                db.session.add(
                    Booking(customer_id=current_user.id, 
                            service_id=selected_service.id, 
                            start_time=selected_slot,
                            status="confirmed")
                )
                db.session.commit()

    return render_template(
        'make_booking.html',
        services=services,
        slots=slots,
        selected_service=selected_service,
        selected_slot=selected_slot
    )

@app.route('/reschedule-booking', methods=['GET', 'POST'])
@login_required
def reschedule_booking():
    # 1. Allow user to select the booking to be rescheduled
    now = datetime.now()
    bookings = db.session.scalars(
        db.select(Booking).where(Booking.customer_id == current_user.id,
                                 Booking.start_time > now)
    )
    selected_booking = None
    service = None
    slots = []
    selected_slot = None
    if request.method == 'POST':
        selected_booking = db.session.get(Booking, int(request.form.get('booking')))
        if selected_booking:
            service = selected_booking.service

            start_time = selected_booking.start_time
            if datetime.now() + timedelta(days=1) > start_time:
                flash("Bookings cannot be rescheduled within 24 hours", "danger")
                return

            # 2. Allow user to select time to be rescheduled
            day = datetime.today()
            for i in range(0, 6):
                slots.extend(available_slots(service, day))
                day += timedelta(days=1)
            
            slot_value = request.form.get('slot')
            selected_slot = datetime.fromisoformat(slot_value) if slot_value else None

            if selected_booking and selected_slot:
                # 3. Update both bookings
                selected_booking.start_time = selected_slot
                db.session.commit()

    return render_template(
        'reschedule_booking.html',
        bookings=bookings,
        slots=slots,
        selected_booking=selected_booking,
        selected_slot=selected_slot
    )

@login_required
@app.route('/cancel-booking', methods=['GET', 'POST'])
def cancel_booking():
    # 1. Allow user to select booking to cancel
    now = datetime.now()
    bookings = db.session.scalars(
        db.select(Booking).where(Booking.customer_id == current_user.id,
                                 Booking.start_time > now)
    )
    selected_booking = None
    if request.method == 'POST':
        selected_booking = db.session.get(Booking, int(request.form.get('booking')))

        if selected_booking:
            selected_booking.status = "cancelled"
            db.session.commit()

    return render_template(
        'cancel_booking.html',
        bookings=bookings,
        selected_booking=selected_booking
    )

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get("name")
        email = request.form.get("email").strip().lower()
        password = request.form.get("password").strip()

        stmt = (
            select(exists().where((User.email == email)))
        )

        if not re.fullmatch(NAME_RE, name):
            flash("Invalid name", "danger")
        elif not re.fullmatch(EMAIL_RE, email):
            flash("Invalid email", "danger")
        elif not re.fullmatch(PASSWORD_RE, password):
            flash("Invalid password", "danger")
        elif db.session.scalar(stmt):
            flash("Email taken", "danger")
        else:
            new_user = User(name=name, email=email)
            new_user.set_password(password)
            db.session.add(new_user)
            db.session.commit()
            return redirect(url_for("home"))

    return render_template('register.html')
