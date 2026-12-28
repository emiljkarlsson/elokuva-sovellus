import random
import sqlite3
from werkzeug.security import generate_password_hash

import app  # luo taulut, indeksit ja genret, jos niitä ei vielä ole

USER_COUNT = 1000
MOVIE_COUNT = 100000
REVIEW_COUNT = 1000000

db = sqlite3.connect("database.db")

# Sama salasana kaikille testikäyttäjille ("salasana"), koska hashaus on hidasta
password_hash = generate_password_hash("salasana")
db.executemany(
    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
    [("user%d" % i, password_hash) for i in range(1, USER_COUNT + 1)]
)

db.executemany(
    "INSERT INTO movies (name, year, description, user_id) VALUES (?, ?, ?, ?)",
    ((f"Elokuva {i}", random.randint(1950, 2025), f"Kuvaus elokuvalle {i}",
      random.randint(1, USER_COUNT))
     for i in range(1, MOVIE_COUNT + 1))
)

genre_ids = [row[0] for row in db.execute("SELECT id FROM genres")]
db.executemany(
    "INSERT INTO movie_genres (movie_id, genre_id) VALUES (?, ?)",
    ((movie_id, genre_id)
     for movie_id in range(1, MOVIE_COUNT + 1)
     for genre_id in random.sample(genre_ids, random.randint(1, 3)))
)

db.executemany(
    "INSERT INTO reviews (movie_id, user_id, rating, comment) VALUES (?, ?, ?, ?)",
    ((random.randint(1, MOVIE_COUNT), random.randint(1, USER_COUNT),
      random.randint(1, 10), "Testiarvostelu")
     for i in range(REVIEW_COUNT))
)

db.commit()
db.close()
print("Valmis")