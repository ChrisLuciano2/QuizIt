"""Web server: static front end plus a small JSON API. Standard library only."""
import json
import mimetypes
import re
import sys
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import auth, classes, config, db, leaderboard, live, outfits, powerups

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
COOKIE = "quizit_session"
MAX_BODY = 4096


def public_user(conn, row):
    owned = [r["outfit_id"] for r in conn.execute(
        "SELECT outfit_id FROM inventory WHERE user_id = ?", (row["id"],))]
    return {"name": row["name"], "role": row["role"], "points": row["points"],
            "lifetime": row["lifetime"], "outfit": row["outfit"],
            "owned": owned}


def make_handler(conn):
    class Handler(BaseHTTPRequestHandler):
        server_version = "QuizIt"

        # -- helpers ------------------------------------------------------
        def token(self):
            jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            return jar[COOKIE].value if COOKIE in jar else None

        def user(self):
            return auth.user_for_token(conn, self.token())

        def send_csv(self, text, filename):
            data = text.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition",
                             f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def send_json(self, status, body, cookie=None):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(data)

        def read_json(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                return {}
            try:
                data = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return {}
            return data if isinstance(data, dict) else {}

        def session_cookie(self, token, max_age):
            return (f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; "
                    f"Max-Age={max_age}")

        # -- routes -------------------------------------------------------
        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/api/me":
                row = self.user()
                return self.send_json(200, {"user": public_user(conn, row)
                                            if row else None})
            if path == "/api/leaderboard":
                return self.send_json(200, {"rows": leaderboard.top(conn, 10)})
            if path == "/api/outfits":
                return self.send_json(200, {
                    "outfits": outfits.OUTFITS, "cost": config.GACHA_COST,
                    "odds": outfits.RARITY_WEIGHTS})
            if path == "/api/powerups":
                return self.send_json(200, {
                    "base": config.POWERUP_BASE_PRICES,
                    "min_mult": config.PRICE_MIN_MULT,
                    "max_mult": config.PRICE_MAX_MULT})
            if path.startswith("/api/classes"):
                return self.class_get(path)
            if path == "/api/live/state":
                code = parse_qs(urlparse(self.path).query).get("code", [""])[0]
                try:
                    return self.send_json(200, live.state(code))
                except live.LiveError as e:
                    return self.send_json(400, {"error": str(e)})
            if path == "/api/live/host-info":
                return self.send_json(200, live.host_info())
            self.serve_static(path)

        def class_get(self, path):
            row = self.user()
            if not row:
                return self.send_json(401, {"error": "Log in first."})
            try:
                if path == "/api/classes":
                    return self.send_json(
                        200, {"classes": classes.list_for(conn, row)})
                if path == "/api/classes/preview":
                    code = parse_qs(urlparse(self.path).query).get("code", [""])[0]
                    return self.send_json(200, classes.preview(conn, code))
                m = re.fullmatch(r"/api/classes/(\d+)/report(\.csv)?", path)
                if m:
                    cid = int(m.group(1))
                    if m.group(2):
                        return self.send_csv(classes.report_csv(conn, row, cid),
                                             f"class-{cid}-report.csv")
                    return self.send_json(200, classes.report(conn, row, cid))
                self.send_json(404, {"error": "Not found."})
            except classes.ClassError as e:
                self.send_json(400, {"error": str(e)})

        def do_POST(self):
            path = self.path.split("?")[0]
            body = self.read_json()
            try:
                if path in ("/api/register", "/api/login"):
                    name, pw = body.get("name"), body.get("password")
                    uid = (auth.register(conn, name, pw,
                                         body.get("role") or "student")
                           if path == "/api/register"
                           else auth.login(conn, name, pw))
                    token = auth.start_session(conn, uid)
                    row = auth.user_for_token(conn, token)
                    return self.send_json(
                        200, {"user": public_user(conn, row)},
                        self.session_cookie(
                            token, config.SESSION_DAYS * 86400))
                if path == "/api/logout":
                    if self.token():
                        auth.end_session(conn, self.token())
                    return self.send_json(200, {"ok": True},
                                          self.session_cookie("", 0))
                if path in ("/api/live/host", "/api/live/join",
                           "/api/live/avatar", "/api/live/end"):
                    return self.live_post(path, body)
                row = self.user()
                if not row:
                    return self.send_json(401, {"error": "Log in first."})
                if path == "/api/gacha":
                    result = outfits.open_box(conn, row["id"])
                elif path == "/api/classes":
                    made = classes.create_class(conn, row, body.get("name"))
                    result = {"class": {"id": made["id"], "name": made["name"],
                                        "code": made["code"]}}
                elif path == "/api/classes/join":
                    result = {"class": classes.join(conn, row, body.get("code"))}
                elif path == "/api/classes/powerups":
                    if not isinstance(body.get("enabled"), bool):
                        raise ValueError("enabled must be true or false.")
                    classes.set_powerups(conn, row, int(body.get("id") or 0),
                                         body["enabled"])
                    result = {}
                elif path == "/api/equip":
                    outfits.equip(conn, row["id"], body.get("outfit"))
                    result = {}
                else:
                    return self.send_json(404, {"error": "Not found."})
                fresh = auth.user_for_token(conn, self.token())
                return self.send_json(200, {**result,
                                            "user": public_user(conn, fresh)})
            except (auth.AuthError, classes.ClassError, ValueError) as e:
                self.send_json(400, {"error": str(e)})

        def live_post(self, path, body):
            """Guest-facing live lobby: no account needed to host or join."""
            try:
                if path == "/api/live/host":
                    return self.send_json(200, live.host_new())
                if path == "/api/live/join":
                    return self.send_json(
                        200, live.join(body.get("code"), body.get("name")))
                if path == "/api/live/avatar":
                    return self.send_json(200, live.set_avatar(
                        body.get("code"), body.get("player_token"),
                        body.get("outfit")))
                if path == "/api/live/end":
                    return self.send_json(200, live.end_game(
                        body.get("code"), body.get("host_token")))
            except live.LiveError as e:
                self.send_json(400, {"error": str(e)})

        def serve_static(self, path):
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            target = (WEB_DIR / rel).resolve()
            if WEB_DIR not in target.parents or not target.is_file():
                self.send_response(404)
                self.end_headers()
                return
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(target.name)[0]
                             or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    return Handler


def main():
    conn = db.connect()
    server = ThreadingHTTPServer(("0.0.0.0", config.PORT), make_handler(conn))
    print(f"QuizIt running on http://localhost:{config.PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
