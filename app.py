from datetime import datetime, timedelta, timezone
import os
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, request, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint, select
from sqlalchemy.exc import IntegrityError

app = Flask(__name__, static_folder="public/static", static_url_path="/static")
database_url = os.environ.get("DATABASE_URL", "sqlite:///cinema.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)


def now_utc():
    return datetime.now(timezone.utc)


class Movie(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    genre = db.Column(db.String(80), nullable=False)
    duration = db.Column(db.Integer, nullable=False)
    rating = db.Column(db.String(12), nullable=False)
    synopsis = db.Column(db.Text, nullable=False)
    poster = db.Column(db.String(500), nullable=False)


class Screening(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    movie_id = db.Column(db.Integer, db.ForeignKey("movie.id"), nullable=False)
    cinema = db.Column(db.String(80), nullable=False)
    auditorium = db.Column(db.String(40), nullable=False)
    starts_at = db.Column(db.DateTime(timezone=True), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    movie = db.relationship(Movie)


class Booking(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid4()))
    customer_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(200), nullable=False)
    screening_id = db.Column(db.Integer, db.ForeignKey("screening.id"), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="held")
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now_utc)
    screening = db.relationship(Screening)
    seats = db.relationship("BookingSeat", cascade="all, delete-orphan")


class BookingSeat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.String(36), db.ForeignKey("booking.id"), nullable=False)
    screening_id = db.Column(db.Integer, db.ForeignKey("screening.id"), nullable=False)
    seat_code = db.Column(db.String(8), nullable=False)
    __table_args__ = (UniqueConstraint("screening_id", "seat_code", name="uq_screening_seat"),)


def dt(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def expire_holds():
    for booking in db.session.scalars(select(Booking).where(Booking.status == "held")):
        if dt(booking.expires_at) <= now_utc():
            booking.status = "expired"
            db.session.delete(booking)
    db.session.commit()


def screening_json(s):
    return {"id": s.id, "movie_id": s.movie_id, "cinema": s.cinema, "auditorium": s.auditorium,
            "starts_at": dt(s.starts_at).isoformat(), "price": s.price}


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/movies")
def movies():
    return jsonify([{"id": m.id, "title": m.title, "genre": m.genre, "duration": m.duration,
                     "rating": m.rating, "synopsis": m.synopsis, "poster": m.poster,
                     "screenings": [screening_json(s) for s in Screening.query.filter_by(movie_id=m.id).order_by(Screening.starts_at)]}
                    for m in Movie.query.all()])


@app.get("/api/screenings/<int:screening_id>/seats")
def seats(screening_id):
    s = db.get_or_404(Screening, screening_id)
    expire_holds()
    occupied = {row.seat_code for row in BookingSeat.query.filter_by(screening_id=s.id).all()}
    rows = "ABCDEFGH"
    return jsonify({"screening": screening_json(s), "movie": s.movie.title,
                    "rows": [{"row": row, "seats": [f"{row}{n}" for n in range(1, 11)],
                              "occupied": [f"{row}{n}" for n in range(1, 11) if f"{row}{n}" in occupied]}
                             for row in rows]})


@app.post("/api/bookings")
def create_booking():
    body = request.get_json(silent=True) or {}
    name, email, seat_list, screening_id = body.get("name", "").strip(), body.get("email", "").strip(), body.get("seats"), body.get("screening_id")
    if not name or "@" not in email or not isinstance(seat_list, list) or not 1 <= len(seat_list) <= 8:
        return jsonify(error="Isi nama, email valid, dan pilih 1–8 kursi."), 400
    if len(set(seat_list)) != len(seat_list) or any(not isinstance(x, str) or len(x) < 2 or x[0] not in "ABCDEFGH" or not x[1:].isdigit() or not 1 <= int(x[1:]) <= 10 for x in seat_list):
        return jsonify(error="Daftar kursi tidak valid."), 400
    screening = db.session.get(Screening, screening_id)
    if not screening or dt(screening.starts_at) <= now_utc():
        return jsonify(error="Jadwal tidak tersedia."), 404
    expire_holds()
    booking = Booking(customer_name=name, email=email, screening=screening, status="held", expires_at=now_utc() + timedelta(minutes=5))
    db.session.add(booking)
    try:
        db.session.flush()
        db.session.add_all([BookingSeat(booking_id=booking.id, screening_id=screening.id, seat_code=code) for code in seat_list])
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Salah satu kursi baru saja dipesan. Segarkan peta kursi lalu coba lagi."), 409
    return jsonify(booking_detail(booking)), 201


def booking_detail(b):
    return {"id": b.id, "name": b.customer_name, "email": b.email, "status": b.status,
            "expires_at": dt(b.expires_at).isoformat(), "seats": [x.seat_code for x in b.seats],
            "screening": screening_json(b.screening), "movie": b.screening.movie.title,
            "total": b.screening.price * len(b.seats)}


@app.get("/api/bookings/<booking_id>")
def get_booking(booking_id):
    expire_holds()
    b = db.session.get(Booking, booking_id)
    if not b:
        return jsonify(error="Booking tidak ditemukan atau sudah kedaluwarsa."), 404
    return jsonify(booking_detail(b))


@app.post("/api/bookings/<booking_id>/checkout")
def checkout(booking_id):
    expire_holds()
    b = db.session.get(Booking, booking_id)
    if not b or b.status != "held":
        return jsonify(error="Booking tidak aktif. Buat booking baru."), 409
    b.status = "confirmed"
    db.session.commit()
    return jsonify(booking_detail(b) | {"ticket_code": b.id[:8].upper(), "payment": "simulated"})


@app.get("/api/health")
def health():
    return jsonify(status="ok")


def seed():
    if Movie.query.first():
        return
    films = [
        Movie(title="Dune: Part Two", genre="Sci-Fi · Adventure", duration=166, rating="13+", synopsis="Paul Atreides menyatukan diri dengan Chani dan Fremen dalam perjalanan membalas dendam sekaligus menghadapi masa depan yang mengancam seluruh galaksi.", poster="https://image.tmdb.org/t/p/w780/1pdfLvkbY9ohJlCjQH2CZjjYVvJ.jpg"),
        Movie(title="The Batman", genre="Action · Crime", duration=176, rating="13+", synopsis="Di tahun keduanya sebagai Batman, Bruce Wayne menyelidiki korupsi di Gotham dan menghadapi teka-teki mematikan dari Riddler.", poster="https://image.tmdb.org/t/p/w780/74xTEgt7R36Fpooo50r9T25onhq.jpg"),
        Movie(title="Spider-Man: Across the Spider-Verse", genre="Animation · Action", duration=140, rating="SU", synopsis="Miles Morales melintasi multiverse dan bertemu tim Spider-People yang bertugas melindungi keberadaannya.", poster="https://image.tmdb.org/t/p/w780/8Vt6mWEReuy4Of61Lnj5Xjzr9MI.jpg"),
    ]
    db.session.add_all(films)
    db.session.flush()
    jakarta = ZoneInfo("Asia/Jakarta")
    local_now = now_utc().astimezone(jakarta)
    base = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    for movie in films:
        for day in range(3):
            for hour, minute in [(13, 0), (16, 30), (20, 0)]:
                starts_local = base + timedelta(days=day, hours=hour, minutes=minute)
                if starts_local <= local_now:
                    continue
                db.session.add(Screening(movie=movie, cinema="CineNova Grand Indonesia", auditorium="Studio Premium", starts_at=starts_local.astimezone(timezone.utc), price=55000 if hour < 17 else 65000))
    db.session.commit()


if os.environ.get("AUTO_INIT_DB", "true").lower() in {"1", "true", "yes"}:
    with app.app_context():
        db.create_all()
        seed()


if __name__ == "__main__":
    app.run(debug=True, port=5000)
