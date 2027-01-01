"""Zweiter Faktor in Tests: Codes werden wie in einer Authenticator-App aus dem Geheimnis berechnet."""
import sqlite3
from contextlib import closing

from api_client import request
from backend.auth import service as auth
from backend.auth import totp


def current_code(secret, username=None, steps=0):
    """Code, den die App als Nächstes annimmt. Ein schon verwendeter Zeitschritt wird übersprungen."""
    step = int(auth._now().timestamp()) // totp.STEP_SECONDS + steps
    if username:
        with closing(sqlite3.connect(auth.auth_path())) as db:
            row = db.execute("SELECT last_step FROM second_factors WHERE username = ?", (username,)).fetchone()
            if row and row[0] >= step:
                step = row[0] + 1
    return totp.code(secret, step)


def stored_secret(username):
    with closing(sqlite3.connect(auth.auth_path())) as db:
        return db.execute("SELECT secret FROM second_factors WHERE username = ?", (username,)).fetchone()[0]


def confirmed(token):
    """Richtet für die Sitzung den zweiten Faktor ein und liefert das Token der bestätigten Sitzung."""
    return auth.confirm_second_factor(token, current_code(auth.begin_second_factor(token)["secret"]))


def confirm_cookie(cookie):
    """Dasselbe über die Schnittstelle. Kundenkonten behalten ihre Sitzung."""
    user = request("/api/auth/session", headers=cookie).json()["user"]
    if not user["second_factor"]:
        return cookie
    if user["second_factor"] == "setup":
        code = current_code(request("/api/auth/second-factor-setup", {}, headers=cookie).json()["setup"]["secret"])
    else:
        code = current_code(stored_secret(user["username"]), user["username"])
    done = request("/api/auth/second-factor", {"code": code}, headers=cookie)
    assert done.status == 200, done.wfile.getvalue()
    return {"Cookie": dict(done.sent)["Set-Cookie"].split(";")[0]}
