from datetime import datetime, timedelta, timezone
from functools import wraps
import os
import secrets
from urllib.parse import urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

from authlib.integrations.flask_client import OAuth
from flask import Flask, g, jsonify, redirect, request, send_from_directory, session, url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.middleware.proxy_fix import ProxyFix
from sqlalchemy import UniqueConstraint, select
from sqlalchemy.exc import IntegrityError

if not os.environ.get("VERCEL"):
    os.environ.setdefault("AUTHLIB_INSECURE_TRANSPORT", "1")

app = Flask(__name__, static_folder="public/static", static_url_path="/static")
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or (None if os.environ.get("VERCEL") else secrets.token_urlsafe(48)),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")),
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=14),
)
database_url = os.environ.get("DATABASE_URL", "sqlite:///cinema.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)
oauth = OAuth(app)
google = oauth.register(
    name="google",
    client_id=os.environ.get("GOOGLE_CLIENT_ID"),
    client_secret=os.environ.get("GOOGLE_CLIENT_SECRET"),
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


def admin_emails():
    return {email.strip().lower() for email in os.environ.get("ADMIN_EMAILS", "").split(",") if email.strip()}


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


class User(db.Model):
    __tablename__ = "app_user"
    id = db.Column(db.Integer, primary_key=True)
    google_sub = db.Column(db.String(255), nullable=False, unique=True, index=True)
    email = db.Column(db.String(320), nullable=False, unique=True, index=True)
    name = db.Column(db.String(120), nullable=False)
    picture = db.Column(db.String(500), nullable=True)
    role = db.Column(db.String(20), nullable=False, default="user")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now_utc)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now_utc)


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


def valid_poster(value):
    value = str(value or "").strip()
    parsed = urlsplit(value)
    safe_chars = "'\"<>\\"
    if any(char in value for char in safe_chars):
        return False
    return (value.startswith("/static/") and ".." not in value.split("/")) or (parsed.scheme == "https" and bool(parsed.netloc))


@app.before_request
def load_signed_in_user():
    g.user = db.session.get(User, session.get("user_id")) if session.get("user_id") else None
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.headers.get("Origin"):
        origin = urlsplit(request.headers["Origin"])
        if origin.netloc.lower() != request.host.lower() or origin.scheme not in {"http", "https"}:
            return jsonify(error="Permintaan lintas situs ditolak."), 403


@app.after_request
def protect_personal_responses(response):
    if request.path.startswith(("/api/", "/auth/")) or request.path in {"/account", "/admin"}:
        response.headers["Cache-Control"] = "no-store"
        response.headers["Vary"] = "Cookie"
    return response


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user:
            return jsonify(error="Silakan masuk dengan Google terlebih dahulu.", login_url="/auth/google"), 401
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user:
            return jsonify(error="Silakan masuk dengan Google terlebih dahulu.", login_url="/auth/google"), 401
        if current_role() != "admin":
            return jsonify(error="Fitur ini hanya tersedia untuk admin."), 403
        return view(*args, **kwargs)
    return wrapped


def can_view_booking(booking):
    return g.user and (current_role() == "admin" or booking.email.lower() == g.user.email.lower())


def current_role():
    if not g.user:
        return None
    return "admin" if g.user.email.lower() in admin_emails() else "user"


def dt(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def expire_holds():
    for booking in db.session.scalars(select(Booking).where(Booking.status == "held")):
        if dt(booking.expires_at) <= now_utc():
            booking.status = "expired"
            for seat in list(booking.seats):
                db.session.delete(seat)
    db.session.commit()


def screening_json(s):
    return {"id": s.id, "movie_id": s.movie_id, "cinema": s.cinema, "auditorium": s.auditorium,
            "starts_at": dt(s.starts_at).isoformat(), "price": s.price}


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/account")
def account_page():
    if not g.user:
        return redirect("/auth/google")
    return redirect("/static/account.html")


@app.get("/admin")
def admin_page():
    if not g.user:
        return redirect("/auth/google")
    if current_role() != "admin":
        return redirect("/account")
    return redirect("/static/admin.html")


@app.get("/auth/google")
def google_login():
    if not app.config["SECRET_KEY"] or not os.environ.get("GOOGLE_CLIENT_ID") or not os.environ.get("GOOGLE_CLIENT_SECRET"):
        return "Login Google belum dikonfigurasi. Atur SECRET_KEY, GOOGLE_CLIENT_ID, dan GOOGLE_CLIENT_SECRET di environment aplikasi.", 503
    redirect_uri = os.environ.get("GOOGLE_REDIRECT_URI") or url_for("google_callback", _external=True)
    return google.authorize_redirect(redirect_uri)


@app.get("/auth/google/callback")
def google_callback():
    try:
        token = google.authorize_access_token()
        profile = token.get("userinfo") or google.userinfo()
    except Exception:
        app.logger.exception("Google OAuth callback failed")
        return "Login Google gagal. Silakan kembali dan coba lagi.", 401
    if not profile or not profile.get("email") or not profile.get("email_verified") or not profile.get("sub"):
        return "Google tidak mengembalikan email terverifikasi.", 401
    email = profile["email"].strip().lower()
    user = User.query.filter_by(google_sub=profile["sub"]).first() or User.query.filter_by(email=email).first()
    if not user:
        user = User(google_sub=profile["sub"], email=email, name=profile.get("name") or email.split("@")[0])
        db.session.add(user)
    user.google_sub = profile["sub"]
    user.email = email
    user.name = (profile.get("name") or user.name or email.split("@")[0])[:120]
    user.picture = profile.get("picture")
    user.role = "admin" if email in admin_emails() else "user"
    user.last_login_at = now_utc()
    db.session.commit()
    session.clear()
    session.permanent = True
    session["user_id"] = user.id
    return redirect("/admin" if user.role == "admin" else "/account")


@app.post("/auth/logout")
def logout():
    session.clear()
    return redirect("/")


@app.get("/api/me")
def me():
    if not g.user:
        return jsonify(authenticated=False, user=None, login_url="/auth/google")
    return jsonify(authenticated=True, user={"id": g.user.id, "name": g.user.name, "email": g.user.email,
                                             "picture": g.user.picture, "role": current_role()})


@app.get("/api/my/bookings")
@login_required
def my_bookings():
    expire_holds()
    rows = Booking.query.filter_by(email=g.user.email).order_by(Booking.created_at.desc()).all()
    return jsonify([booking_detail(row) for row in rows])


@app.get("/api/movies")
def movies():
    return jsonify([{"id": m.id, "title": m.title, "genre": m.genre, "duration": m.duration,
                     "rating": m.rating, "synopsis": m.synopsis, "poster": m.poster,
                     "screenings": [screening_json(s) for s in Screening.query.filter_by(movie_id=m.id).filter(Screening.starts_at > now_utc()).order_by(Screening.starts_at)]}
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
@login_required
def create_booking():
    body = request.get_json(silent=True) or {}
    seat_list, screening_id = body.get("seats"), body.get("screening_id")
    if not isinstance(seat_list, list) or not 1 <= len(seat_list) <= 8:
        return jsonify(error="Pilih 1–8 kursi."), 400
    if any(not isinstance(x, str) for x in seat_list) or len(set(seat_list)) != len(seat_list) or any(len(x) < 2 or x[0] not in "ABCDEFGH" or not x[1:].isdigit() or not 1 <= int(x[1:]) <= 10 for x in seat_list):
        return jsonify(error="Daftar kursi tidak valid."), 400
    screening = db.session.get(Screening, screening_id)
    if not screening or dt(screening.starts_at) <= now_utc():
        return jsonify(error="Jadwal tidak tersedia."), 404
    expire_holds()
    booking = Booking(customer_name=g.user.name, email=g.user.email, screening=screening, status="held", expires_at=now_utc() + timedelta(minutes=5))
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
@login_required
def get_booking(booking_id):
    expire_holds()
    b = db.session.get(Booking, booking_id)
    if not b:
        return jsonify(error="Booking tidak ditemukan atau sudah kedaluwarsa."), 404
    if not can_view_booking(b):
        return jsonify(error="Kamu tidak memiliki akses ke pesanan ini."), 403
    return jsonify(booking_detail(b))


@app.post("/api/bookings/<booking_id>/checkout")
@login_required
def checkout(booking_id):
    expire_holds()
    b = db.session.get(Booking, booking_id)
    if b and not can_view_booking(b):
        return jsonify(error="Kamu tidak memiliki akses ke pesanan ini."), 403
    if not b or b.status != "held":
        return jsonify(error="Booking tidak aktif. Buat booking baru."), 409
    b.status = "confirmed"
    db.session.commit()
    return jsonify(booking_detail(b) | {"ticket_code": b.id[:8].upper(), "payment": "simulated"})


@app.get("/api/health")
def health():
    return jsonify(status="ok")


@app.post("/api/bookings/<booking_id>/cancel")
@login_required
def cancel_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking:
        return jsonify(error="Pesanan tidak ditemukan."), 404
    if not can_view_booking(booking):
        return jsonify(error="Kamu tidak memiliki akses ke pesanan ini."), 403
    if booking.status != "held":
        return jsonify(error="Hanya pesanan yang belum dikonfirmasi yang dapat dibatalkan."), 409
    booking.status = "cancelled"
    for seat in list(booking.seats):
        db.session.delete(seat)
    db.session.commit()
    return jsonify(booking_detail(booking))


@app.get("/api/admin/overview")
@admin_required
def admin_overview():
    return jsonify(movies=Movie.query.count(), screenings=Screening.query.count(), bookings=Booking.query.count(),
                   confirmed=Booking.query.filter_by(status="confirmed").count(), held=Booking.query.filter_by(status="held").count())


@app.get("/api/admin/movies")
@admin_required
def admin_movies():
    return jsonify([{"id": m.id, "title": m.title, "genre": m.genre, "duration": m.duration,
                     "rating": m.rating, "synopsis": m.synopsis, "poster": m.poster,
                     "screenings": [screening_json(s) for s in Screening.query.filter_by(movie_id=m.id).order_by(Screening.starts_at)]}
                    for m in Movie.query.order_by(Movie.id.desc()).all()])


@app.get("/api/admin/bookings")
@admin_required
def admin_bookings():
    rows = Booking.query.order_by(Booking.created_at.desc()).limit(200).all()
    return jsonify([booking_detail(row) for row in rows])


@app.post("/api/admin/movies")
@admin_required
def admin_create_movie():
    body = request.get_json(silent=True) or {}
    required = ["title", "genre", "duration", "rating", "synopsis", "poster"]
    if any(not str(body.get(key, "")).strip() for key in required):
        return jsonify(error="Lengkapi semua data film."), 400
    if not valid_poster(body.get("poster")):
        return jsonify(error="Poster harus berupa URL HTTPS atau path di /static/.") , 400
    try:
        duration = int(body["duration"])
        if duration < 1 or duration > 600:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify(error="Durasi harus antara 1 dan 600 menit."), 400
    movie = Movie(title=str(body["title"]).strip()[:120], genre=str(body["genre"]).strip()[:80], duration=duration,
                  rating=str(body["rating"]).strip()[:12], synopsis=str(body["synopsis"]).strip(), poster=str(body["poster"]).strip()[:500])
    db.session.add(movie)
    db.session.commit()
    return jsonify(id=movie.id, title=movie.title), 201


@app.patch("/api/admin/movies/<int:movie_id>")
@admin_required
def admin_update_movie(movie_id):
    movie = db.get_or_404(Movie, movie_id)
    body = request.get_json(silent=True) or {}
    for key, limit in (("title", 120), ("genre", 80), ("rating", 12), ("synopsis", None), ("poster", 500)):
        if key in body:
            value = str(body[key]).strip()
            if not value:
                return jsonify(error=f"Data {key} tidak boleh kosong."), 400
            if key == "poster" and not valid_poster(value):
                return jsonify(error="Poster harus berupa URL HTTPS atau path di /static/."), 400
            setattr(movie, key, value[:limit] if limit else value)
    if "duration" in body:
        try:
            movie.duration = int(body["duration"])
            if not 1 <= movie.duration <= 600:
                raise ValueError
        except (TypeError, ValueError):
            return jsonify(error="Durasi tidak valid."), 400
    db.session.commit()
    return jsonify(id=movie.id, title=movie.title)


@app.delete("/api/admin/movies/<int:movie_id>")
@admin_required
def admin_delete_movie(movie_id):
    movie = db.get_or_404(Movie, movie_id)
    if Screening.query.filter_by(movie_id=movie.id).first():
        return jsonify(error="Film masih memiliki jadwal. Hapus jadwal yang tidak memiliki transaksi terlebih dahulu."), 409
    db.session.delete(movie)
    db.session.commit()
    return jsonify(deleted=True)


@app.post("/api/admin/screenings")
@admin_required
def admin_create_screening():
    body = request.get_json(silent=True) or {}
    try:
        movie = db.session.get(Movie, int(body.get("movie_id")))
        starts_at = datetime.fromisoformat(str(body.get("starts_at", "")).replace("Z", "+00:00"))
        if starts_at.tzinfo is None:
            starts_at = starts_at.replace(tzinfo=ZoneInfo("Asia/Jakarta"))
        starts_at = starts_at.astimezone(timezone.utc)
        price = int(body.get("price"))
        cinema = str(body.get("cinema", "")).strip()[:80]
        auditorium = str(body.get("auditorium", "")).strip()[:40]
        if not movie or starts_at <= now_utc() or price < 1 or not cinema or not auditorium:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify(error="Isi film, bioskop, studio, waktu mendatang, dan harga yang valid."), 400
    buffer = timedelta(minutes=15)
    candidates = Screening.query.filter_by(cinema=cinema, auditorium=auditorium).all()
    for existing in candidates:
        existing_start = dt(existing.starts_at)
        existing_end = existing_start + timedelta(minutes=existing.movie.duration) + buffer
        new_end = starts_at + timedelta(minutes=movie.duration) + buffer
        if starts_at < existing_end and existing_start < new_end:
            return jsonify(error="Studio memiliki jadwal lain pada rentang waktu tersebut. Sisakan 15 menit antarfilm."), 409
    screening = Screening(movie=movie, cinema=cinema, auditorium=auditorium, starts_at=starts_at, price=price)
    db.session.add(screening)
    db.session.commit()
    return jsonify(id=screening.id), 201


@app.delete("/api/admin/screenings/<int:screening_id>")
@admin_required
def admin_delete_screening(screening_id):
    screening = db.get_or_404(Screening, screening_id)
    if Booking.query.filter_by(screening_id=screening.id).first():
        return jsonify(error="Jadwal memiliki riwayat pesanan dan tidak dapat dihapus."), 409
    db.session.delete(screening)
    db.session.commit()
    return jsonify(deleted=True)


@app.post("/api/admin/bookings/<booking_id>/cancel")
@admin_required
def admin_cancel_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking:
        return jsonify(error="Pesanan tidak ditemukan."), 404
    if booking.status not in {"held", "confirmed"}:
        return jsonify(error="Pesanan sudah berakhir."), 409
    booking.status = "cancelled"
    for seat in list(booking.seats):
        db.session.delete(seat)
    db.session.commit()
    return jsonify(booking_detail(booking))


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
