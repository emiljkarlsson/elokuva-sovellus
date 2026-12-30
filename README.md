# Elokuvasovellus

Sovelluksessa käyttäjät voivat lisätä elokuvia ja arvostella niitä.

## Toiminnot

- Tunnuksen luominen ja kirjautuminen
- Omien elokuvien lisääminen, muokkaaminen ja poistaminen
- Elokuvien haku hakusanalla
- Elokuville valitaan luokitteluja (genre ja kieli), joista voi valita useita
- Arvostelut (arvosana 1-10 ja kommentti) ja arvostelujen keskiarvo
- Käyttäjäsivu, jolla näkyy tilastoja ja käyttäjän lisäämät elokuvat

## Testaus

1. Luo virtuaaliympäristö ja asenna Flask:

   ```
   python3 -m venv venv
   source venv/bin/activate
   pip install flask
   ```

2. Luo tiedosto `config.py`:

   ```
   python3 -c "import secrets; print('secret_key = ' + repr(secrets.token_hex(16)))" > config.py
   ```

3. Luo tietokanta:

   ```
   sqlite3 database.db < schema.sql
   sqlite3 database.db < init.sql
   ```

4. Käynnistä sovellus ja avaa http://127.0.0.1:5000

   ```
   flask run
   ```

   ##Tekoäly


   Sovelluksen luomisessa on käytetty tekoälyä
