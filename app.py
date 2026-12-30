from flask import Flask
from flask import render_template, request, redirect, session, abort, make_response
import sqlite3
import math
from werkzeug.security import generate_password_hash, check_password_hash
import config
import secrets
from datetime import date

app = Flask(__name__)
app.secret_key = config.secret_key

PAGE_SIZE = 10
MAX_IMAGE_SIZE = 100 * 1024

GENRES = ["Draama", "Komedia", "Toiminta", "Jännitys", "Kauhu",
          "Tieteiselokuva", "Dokumentti"]

MOVIE_COLUMNS = """m.id, m.name, m.year,
                   COALESCE(GROUP_CONCAT(g.name, ', '), ''), m.description"""
MOVIE_JOINS = """FROM movies m
                 LEFT JOIN movie_genres mg ON mg.movie_id = m.id
                 LEFT JOIN genres g ON g.id = mg.genre_id"""
SEARCH_FILTER = """(m.name LIKE ? OR m.description LIKE ? OR m.id IN (
                      SELECT mg2.movie_id FROM movie_genres mg2
                      JOIN genres g2 ON g2.id = mg2.genre_id
                      WHERE g2.name LIKE ?))"""


def require_login():
    if "user_id" not in session:
        abort(403)


def check_csrf():
    if "csrf_token" not in session:
        abort(403)
    if request.form.get("csrf_token") != session["csrf_token"]:
        abort(403)

def render_error(message):
    return render_template("error.html", message=message), 400


def validate_movie_form():
    name = request.form.get("name", "").strip()
    year = request.form.get("year", "").strip()
    description = request.form.get("description", "").strip()

    if not name or len(name) > 100:
        return None, "Elokuvan nimen pituuden pitää olla 1-100 merkkiä"
    if not (year.isascii() and year.isdigit()):
        return None, "Vuoden pitää olla kokonaisluku"
    if not 1888 <= int(year) <= date.today().year + 5:
        return None, "Vuoden pitää olla väliltä 1888-%d" % (date.today().year + 5)
    if not description or len(description) > 2000:
        return None, "Kuvauksen pituuden pitää olla 1-2000 merkkiä"

    return (name, int(year), description), None


def read_image():
    file = request.files.get("image")
    if not file or not file.filename:
        return None, None
    if not file.filename.lower().endswith(".jpg"):
        return None, "Kuvan pitää olla jpg-tiedosto"
    image = file.read(MAX_IMAGE_SIZE + 1)
    if len(image) > MAX_IMAGE_SIZE:
        return None, "Kuva on liian suuri (enintään 100 kB)"
    if not image.startswith(b"\xff\xd8\xff"):
        return None, "Tiedosto ei ole kelvollinen jpg-kuva"
    return image, None

def get_genres():
    db = sqlite3.connect("database.db")
    genres = db.execute("SELECT id, name FROM genres ORDER BY name").fetchall()
    db.close()
    return genres


def parse_genre_ids(genres):
    valid = {str(g[0]) for g in genres}
    selected = request.form.getlist("genre")
    if any(g not in valid for g in selected):
        abort(403)
    return sorted({int(g) for g in selected})


db = sqlite3.connect("database.db")

db.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        image BLOB
    )
""")

db.execute("""
    CREATE TABLE IF NOT EXISTS movies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        year INTEGER NOT NULL,
        description TEXT NOT NULL,
        user_id INTEGER NOT NULL REFERENCES users(id)
    )
""")

db.execute("""
    CREATE TABLE IF NOT EXISTS genres (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )
""")

db.execute("""
    CREATE TABLE IF NOT EXISTS movie_genres (
        movie_id INTEGER NOT NULL REFERENCES movies(id),
        genre_id INTEGER NOT NULL REFERENCES genres(id),
        PRIMARY KEY (movie_id, genre_id)
    )
""")

db.execute("""
    CREATE TABLE IF NOT EXISTS movie_images (
        movie_id INTEGER PRIMARY KEY REFERENCES movies(id),
        image BLOB NOT NULL
    )
""")

db.execute("""
    CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        movie_id INTEGER NOT NULL REFERENCES movies(id),
        user_id INTEGER NOT NULL REFERENCES users(id),
        rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 10),
        comment TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
""")

db.execute("CREATE INDEX IF NOT EXISTS idx_movies_user ON movies(user_id)")
db.execute("CREATE INDEX IF NOT EXISTS idx_reviews_movie ON reviews(movie_id)")
db.execute("CREATE INDEX IF NOT EXISTS idx_reviews_user ON reviews(user_id)")
db.execute("CREATE INDEX IF NOT EXISTS idx_movie_genres_genre ON movie_genres(genre_id)")

for genre_name in GENRES:
    db.execute("INSERT OR IGNORE INTO genres (name) VALUES (?)", [genre_name])

db.commit()
db.close()


@app.route("/")
def index():
    page = request.args.get("page", 1, type=int)

    db = sqlite3.connect("database.db")
    movie_count = db.execute("SELECT COUNT(*) FROM movies").fetchone()[0]
    page_count = max(1, math.ceil(movie_count / PAGE_SIZE))
    page = max(1, min(page, page_count))

    movies = db.execute(
        f"""SELECT {MOVIE_COLUMNS}
            {MOVIE_JOINS}
            GROUP BY m.id
            ORDER BY m.id DESC
            LIMIT ? OFFSET ?""",
        [PAGE_SIZE, PAGE_SIZE * (page - 1)]
    ).fetchall()
    db.close()

    return render_template("index.html", movies=movies,
                           page=page, page_count=page_count)


@app.route("/add_movie", methods=["GET", "POST"])
def add():
    require_login()

    genres = get_genres()

    if request.method == "POST":
        check_csrf()

        movie_data, error = validate_movie_form()
        if error:
            return render_error(error)
        name, year, description = movie_data

        genre_ids = parse_genre_ids(genres)

        image, error = read_image()
        if error:
            return render_error(error)

        db = sqlite3.connect("database.db")

        cursor = db.execute(
            """INSERT INTO movies (name, year, description, user_id)
               VALUES (?, ?, ?, ?)""",
            [name, year, description, session["user_id"]]
        )
        movie_id = cursor.lastrowid

        for genre_id in genre_ids:
            db.execute(
                "INSERT INTO movie_genres (movie_id, genre_id) VALUES (?, ?)",
                [movie_id, genre_id]
            )

        if image:
            db.execute(
                "INSERT INTO movie_images (movie_id, image) VALUES (?, ?)",
                [movie_id, image]
            )

        db.commit()
        db.close()

        return redirect("/")

    return render_template("add.html", genres=genres)

@app.route("/edit_movie/<int:movie_id>", methods=["GET", "POST"])
def edit_movie(movie_id):
    require_login()

    db = sqlite3.connect("database.db")
    movie = db.execute(
        "SELECT id, name, year, description, user_id FROM movies WHERE id = ?",
        [movie_id]
    ).fetchone()
    selected = {row[0] for row in db.execute(
        "SELECT genre_id FROM movie_genres WHERE movie_id = ?",
        [movie_id]
    ).fetchall()}
    db.close()

    if not movie:
        abort(404)
    if movie[4] != session["user_id"]:
        abort(403)

    genres = get_genres()

    if request.method == "GET":
        return render_template("edit.html", movie=movie, genres=genres,
                               selected=selected)

    check_csrf()

    movie_data, error = validate_movie_form()
    if error:
        return render_error(error)
    name, year, description = movie_data

    genre_ids = parse_genre_ids(genres)

    image, error = read_image()
    if error:
        return render_error(error)

    db = sqlite3.connect("database.db")

    db.execute(
        "UPDATE movies SET name = ?, year = ?, description = ? WHERE id = ?",
        [name, year, description, movie_id]
    )

    db.execute("DELETE FROM movie_genres WHERE movie_id = ?", [movie_id])
    for genre_id in genre_ids:
        db.execute(
            "INSERT INTO movie_genres (movie_id, genre_id) VALUES (?, ?)",
            [movie_id, genre_id]
        )

    if image:
        db.execute(
            "INSERT OR REPLACE INTO movie_images (movie_id, image) VALUES (?, ?)",
            [movie_id, image]
        )

    db.commit()
    db.close()

    return redirect("/movie/" + str(movie_id))


@app.route("/delete_movie/<int:movie_id>", methods=["GET", "POST"])
def delete_movie(movie_id):
    require_login()

    db = sqlite3.connect("database.db")
    movie = db.execute(
        "SELECT id, name, user_id FROM movies WHERE id = ?",
        [movie_id]
    ).fetchone()
    db.close()

    if not movie:
        abort(404)
    if movie[2] != session["user_id"]:
        abort(403)

    if request.method == "GET":
        return render_template("delete_movie.html", movie=movie)

    check_csrf()

    db = sqlite3.connect("database.db")
    db.execute("DELETE FROM reviews WHERE movie_id = ?", [movie_id])
    db.execute("DELETE FROM movie_images WHERE movie_id = ?", [movie_id])
    db.execute("DELETE FROM movie_genres WHERE movie_id = ?", [movie_id])
    db.execute("DELETE FROM movies WHERE id = ?", [movie_id])
    db.commit()
    db.close()

    return redirect("/")


@app.route("/movie/<int:movie_id>")
def movie(movie_id):
    db = sqlite3.connect("database.db")
    movie = db.execute(
        f"""SELECT {MOVIE_COLUMNS}, m.user_id
            {MOVIE_JOINS}
            WHERE m.id = ?
            GROUP BY m.id""",
        [movie_id]
    ).fetchone()
    has_image = db.execute(
        "SELECT 1 FROM movie_images WHERE movie_id = ?",
        [movie_id]
    ).fetchone() is not None
    reviews = db.execute(
        """SELECT r.rating, r.comment, r.created_at, u.username, r.id, r.user_id
           FROM reviews r, users u
           WHERE r.user_id = u.id AND r.movie_id = ?
           ORDER BY r.created_at DESC""",
        [movie_id]
    ).fetchall()
    db.close()

    if not movie:
        abort(404)

    average = None
    if reviews:
        average = round(sum(r[0] for r in reviews) / len(reviews), 1)

    return render_template("movie.html", movie=movie, has_image=has_image,
                           reviews=reviews, average=average)


@app.route("/movie/<int:movie_id>/image")
def movie_image(movie_id):
    db = sqlite3.connect("database.db")
    result = db.execute(
        "SELECT image FROM movie_images WHERE movie_id = ?",
        [movie_id]
    ).fetchone()
    db.close()

    if not result:
        abort(404)

    response = make_response(bytes(result[0]))
    response.headers.set("Content-Type", "image/jpeg")
    return response


@app.route("/movie/<int:movie_id>/add_review", methods=["POST"])
def add_review(movie_id):
    require_login()
    check_csrf()

    rating = request.form.get("rating", "")
    comment = request.form.get("comment", "").strip()

    if not (rating.isascii() and rating.isdigit()) or not 1 <= int(rating) <= 10:
        return render_error("Arvosanan pitää olla luku 1-10")
    if not comment or len(comment) > 1000:
        return render_error("Arvostelun pituuden pitää olla 1-1000 merkkiä")

    db = sqlite3.connect("database.db")
    movie = db.execute(
        "SELECT 1 FROM movies WHERE id = ?",
        [movie_id]
    ).fetchone()
    if not movie:
        db.close()
        abort(404)

    db.execute(
        "INSERT INTO reviews (movie_id, user_id, rating, comment) VALUES (?, ?, ?, ?)",
        [movie_id, session["user_id"], int(rating), comment]
    )
    db.commit()
    db.close()

    return redirect("/movie/" + str(movie_id))

@app.route("/delete_review/<int:review_id>", methods=["POST"])
def delete_review(review_id):
    require_login()
    check_csrf()

    db = sqlite3.connect("database.db")
    review = db.execute(
        "SELECT movie_id, user_id FROM reviews WHERE id = ?",
        [review_id]
    ).fetchone()

    if not review:
        db.close()
        abort(404)
    if review[1] != session["user_id"]:
        db.close()
        abort(403)

    db.execute("DELETE FROM reviews WHERE id = ?", [review_id])
    db.commit()
    db.close()

    return redirect("/movie/" + str(review[0]))


@app.route("/user/<int:user_id>")
def user_page(user_id):
    db = sqlite3.connect("database.db")
    user = db.execute(
        "SELECT id, username FROM users WHERE id = ?", [user_id]
    ).fetchone()
    if not user:
        db.close()
        abort(404)

    movie_count = db.execute(
        "SELECT COUNT(*) FROM movies WHERE user_id = ?", [user_id]
    ).fetchone()[0]
    review_count, avg_rating = db.execute(
        "SELECT COUNT(*), AVG(rating) FROM reviews WHERE user_id = ?", [user_id]
    ).fetchone()
    movies = db.execute(
        "SELECT id, name, year FROM movies WHERE user_id = ? ORDER BY name",
        [user_id]
    ).fetchall()
    db.close()

    if avg_rating is not None:
        avg_rating = round(avg_rating, 1)

    return render_template("user.html", user=user, movie_count=movie_count,
                           review_count=review_count, average=avg_rating,
                           movies=movies)


@app.route("/search")
def search():
    query = request.args.get("query")
    if not query:
        return redirect("/")

    page = request.args.get("page", 1, type=int)
    like = "%" + query + "%"

    db = sqlite3.connect("database.db")
    result_count = db.execute(
        f"SELECT COUNT(*) FROM movies m WHERE {SEARCH_FILTER}",
        [like, like, like]
    ).fetchone()[0]
    page_count = max(1, math.ceil(result_count / PAGE_SIZE))
    page = max(1, min(page, page_count))

    results = db.execute(
        f"""SELECT {MOVIE_COLUMNS}
            {MOVIE_JOINS}
            WHERE {SEARCH_FILTER}
            GROUP BY m.id
            ORDER BY m.name
            LIMIT ? OFFSET ?""",
        [like, like, like, PAGE_SIZE, PAGE_SIZE * (page - 1)]
    ).fetchall()
    db.close()

    return render_template("index.html", query=query, results=results,
                           page=page, page_count=page_count)


@app.route("/register")
def register():
    return render_template("register.html")


@app.route("/create", methods=["POST"])
def create():
    username = request.form.get("username", "").strip()
    password1 = request.form.get("password1", "")
    password2 = request.form.get("password2", "")

    if not 3 <= len(username) <= 30:
        return render_error("Tunnuksen pituuden pitää olla 3-30 merkkiä")
    if not 8 <= len(password1) <= 100:
        return render_error("Salasanan pituuden pitää olla 8-100 merkkiä")
    if password1 != password2:
        return render_error("Salasanat eivät ole samat")

    password_hash = generate_password_hash(password1)

    db = sqlite3.connect("database.db")
    try:
        db.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            [username, password_hash]
        )
        db.commit()
    except sqlite3.IntegrityError:
        return render_error("Tunnus on jo varattu")
    finally:
        db.close()

    return render_template("login.html", message="Tunnus luotu. Voit nyt kirjautua sisään.")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    username = request.form["username"].strip()
    password = request.form["password"]

    db = sqlite3.connect("database.db")
    result = db.execute(
        "SELECT id, password_hash FROM users WHERE username = ?",
        [username]
    ).fetchone()
    db.close()

    if result and check_password_hash(result[1], password):
        session["user_id"] = result[0]
        session["username"] = username
        session["csrf_token"] = secrets.token_hex(16)
        return redirect("/")

    return render_template("login.html", error="Väärä tunnus tai salasana")


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    session.pop("username", None)
    session.pop("csrf_token", None)
    return redirect("/")