# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Web server: static front end plus a small JSON API. Standard library only."""
import base64
import json
import mimetypes
import re
import sys
import threading
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import (admin, analytics, auth, bank, classes, config, db, kahoot, leaderboard,
               live, outfits, powerups, quizzes, scores, transfer)

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
COOKIE = "quizit_session"
MAX_BODY = 4096
MAX_IMPORT = 4 * 1024 * 1024      # a Kahoot report, base64 encoded


def public_user(conn, row):
    owned = [r["outfit_id"] for r in conn.execute(
        "SELECT outfit_id FROM inventory WHERE user_id = ?", (row["id"],))]
    return {"name": row["name"], "role": row["role"], "points": row["points"],
            "lifetime": row["lifetime"], "outfit": row["outfit"],
            "owned": owned}


STAFF = ("teacher", "admin")
DB_LOCK = threading.RLock()


def make_handler(conn):
    bank.seed(conn)

    class Handler(BaseHTTPRequestHandler):
        server_version = "QuizIt"

        # -- helpers ------------------------------------------------------
        def token(self):
            jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            return jar[COOKIE].value if COOKIE in jar else None

        def user(self):
            return auth.user_for_token(conn, self.token())

        def send_csv(self, text, filename):
            self.send_download(text, "text/csv", filename)

        def send_download(self, text, ctype, filename):
            data = text.encode()
            self.send_response(200)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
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
            limit = {"/api/quizzes/import": transfer.MAX_BYTES,
                     "/api/quizzes/import-kahoot": MAX_IMPORT}.get(
                         self.path.split("?")[0], MAX_BODY)
            if n > limit:
                return {}
            try:
                data = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return {}
            return data if isinstance(data, dict) else {}

        def session_cookie(self, token, max_age):
            return (f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; "
                    f"Max-Age={max_age}")

        def require(self, roles):
            """The logged-in user if their role is allowed, else send the error."""
            row = self.user()
            if not row:
                self.send_json(401, {"error": "Log in first."})
            elif row["role"] not in roles:
                self.send_json(403, {"error": "That needs a teacher or admin account."
                                     if "teacher" in roles else
                                     "That needs the admin account."})
            else:
                return row
            return None

        # -- routes -------------------------------------------------------
        # One SQLite connection is shared by every handler thread, and SQLite
        # misuses its API when two threads drive it at once (seen as random 401s
        # and dropped connections when a page fires several requests together).
        # API calls run one at a time; static files do not touch the database.
        def do_GET(self):
            if self.path.startswith("/api/"):
                with DB_LOCK:
                    return self._get()
            return self._get()

        def do_POST(self):
            with DB_LOCK:
                return self._post()

        def _get(self):
            path = self.path.split("?")[0]
            if path == "/api/questions":
                if self.require(STAFF):
                    self.send_json(200, {"questions": bank.list_all(conn),
                                         "min_choices": config.MIN_CHOICES,
                                         "max_choices": config.MAX_CHOICES})
                return
            if path == "/api/quizzes":
                row = self.require(STAFF)
                if row:
                    self.send_json(200, {"quizzes": quizzes.list_quizzes(conn, row)})
                return
            if path == "/api/quizzes/export":
                return self.quiz_export()
            if path == "/api/games" or path.startswith("/api/games/"):
                return self.games_get(path)
            if path == "/api/admin/users":
                if self.require(("admin",)):
                    self.send_json(200, {"users": admin.list_users(conn)})
                return
            if path == "/api/admin/lobbies":
                if self.require(("admin",)):
                    self.send_json(200, {"lobbies": live.snapshot_all()})
                return
            if path == "/api/admin/settings":
                if self.require(("admin",)):
                    self.send_json(200, {"host_requires_login":
                                         admin.host_requires_login(conn)})
                return
            if path == "/api/settings":     # what a host page needs to know
                return self.send_json(200, {"host_requires_login":
                                            admin.host_requires_login(conn)})
            if path == "/api/admin/overview":
                if self.require(("admin",)):
                    roles = {r["role"]: r["n"] for r in conn.execute(
                        "SELECT role, COUNT(*) AS n FROM users GROUP BY role")}
                    self.send_json(200, {
                        "users": roles,
                        "classes": conn.execute(
                            "SELECT COUNT(*) FROM classes").fetchone()[0],
                        "questions": len(bank.list_all(conn)),
                        "games_banked": conn.execute(
                            "SELECT COUNT(*) FROM games").fetchone()[0],
                        "lobbies": live.snapshot_all(),
                        "live_games_saved": conn.execute(
                            "SELECT COUNT(*) FROM live_games").fetchone()[0],
                        "quizzes": conn.execute(
                            "SELECT COUNT(*) FROM quizzes").fetchone()[0],
                        "host_requires_login": admin.host_requires_login(conn),
                        "port": config.PORT})
                return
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

        def quiz_export(self):
            row = self.require(STAFF)
            if not row:
                return
            raw = parse_qs(urlparse(self.path).query).get("id", [""])[0]
            try:
                if not re.fullmatch(r"[0-9]{1,12}", raw):
                    raise quizzes.QuizError("Quiz not found.")
                data = transfer.export_quiz(conn, row, int(raw))
            except quizzes.QuizError as e:
                return self.send_json(400, {"error": str(e)})
            self.send_download(json.dumps(data, indent=2, ensure_ascii=False),
                               "application/json", transfer.filename(data["name"]))

        def games_get(self, path):
            row = self.require(STAFF)
            if not row:
                return
            try:
                if path == "/api/games":
                    return self.send_json(200, {"games": scores.list_games(conn, row)})
                m = re.fullmatch(r"/api/games/(\d+)(\.csv)?", path)
                if not m:
                    return self.send_json(404, {"error": "Not found."})
                gid = int(m.group(1))
                if m.group(2):
                    return self.send_csv(scores.game_csv(conn, row, gid),
                                         f"game-{gid}-scores.csv")
                return self.send_json(200, scores.get_game(conn, row, gid))
            except scores.ScoresError as e:
                self.send_json(400, {"error": str(e)})

        def class_get(self, path):
            row = self.user()
            if not row:
                return self.send_json(401, {"error": "Log in first."})
            try:
                if path == "/api/classes":
                    return self.send_json(
                        200, {"classes": classes.list_for(conn, row)})
                m = re.fullmatch(
                    r"/api/classes/(\d+)/analytics/"
                    r"(attention|questions|topics|growth|participation)"
                    r"(?:/(\d+))?", path)
                if m:
                    cid, view, qid = int(m.group(1)), m.group(2), m.group(3)
                    if view == "questions" and qid:
                        data = analytics.question_detail(conn, row, cid, int(qid))
                    elif qid:
                        return self.send_json(404, {"error": "Not found."})
                    else:
                        data = getattr(analytics, view)(conn, row, cid)
                    return self.send_json(200, data)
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

        def _post(self):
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
                           "/api/live/avatar", "/api/live/end",
                           "/api/live/start", "/api/live/answer",
                           "/api/live/next", "/api/live/delete",
                           "/api/live/me", "/api/live/kick", "/api/live/buy"):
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
                elif path in ("/api/questions", "/api/questions/update",
                              "/api/questions/delete"):
                    if row["role"] not in STAFF:
                        return self.send_json(
                            403, {"error": "That needs a teacher or admin account."})
                    result = self.bank_post(path, body)
                elif path == "/api/quizzes/import":
                    if row["role"] not in STAFF:
                        return self.send_json(
                            403, {"error": "That needs a teacher or admin account."})
                    result = transfer.import_quiz(conn, row, body.get("file"))
                elif path == "/api/quizzes/import-kahoot":
                    if row["role"] not in STAFF:
                        return self.send_json(
                            403, {"error": "That needs a teacher or admin account."})
                    result = self.kahoot_import(row, body)
                elif path in ("/api/quizzes", "/api/quizzes/update", "/api/quizzes/delete"):
                    if row["role"] not in STAFF:
                        return self.send_json(
                            403, {"error": "That needs a teacher or admin account."})
                    result = self.quiz_post(row, path, body)
                elif path.startswith("/api/admin/"):
                    if row["role"] != "admin":
                        return self.send_json(
                            403, {"error": "That needs the admin account."})
                    result = self.admin_post(row, path, body)
                else:
                    return self.send_json(404, {"error": "Not found."})
                fresh = auth.user_for_token(conn, self.token())
                return self.send_json(200, {**result,
                                            "user": public_user(conn, fresh)})
            except (auth.AuthError, classes.ClassError, bank.BankError, quizzes.QuizError,
                    admin.AdminError, live.LiveError, ValueError) as e:
                self.send_json(400, {"error": str(e)})

        def kahoot_import(self, row, body):
            try:
                data = base64.b64decode(body.get("xlsx") or "", validate=True)
            except (TypeError, ValueError):
                data = b""
            if not data:
                raise quizzes.QuizError("Choose a Kahoot .xlsx file under 3 MB.")
            name = body.get("name")
            quiz, skipped = kahoot.read(data, name if isinstance(name, str) else "")
            return {**transfer.import_quiz(conn, row, quiz), "skipped": skipped}

        def quiz_post(self, row, path, body):
            qid = body.get("id")
            if path == "/api/quizzes":
                return {"quiz": quizzes.create(conn, row, body.get("name"),
                                               body.get("question_ids"))}
            if not isinstance(qid, int) or isinstance(qid, bool):
                raise quizzes.QuizError("Give the quiz id.")
            if path == "/api/quizzes/update":
                return {"quiz": quizzes.update(conn, row, qid, body.get("name"),
                                               body.get("question_ids"))}
            quizzes.delete(conn, row, qid)
            return {}

        def admin_post(self, row, path, body):
            uid = body.get("id")
            if path == "/api/admin/users/role":
                admin.set_role(conn, row, uid, body.get("role"))
            elif path == "/api/admin/users/reset":
                admin.reset_password(conn, row, uid, body.get("password"))
            elif path == "/api/admin/users/delete":
                admin.delete_user(conn, row, uid)
            elif path == "/api/admin/lobbies/end":
                live.force_end(body.get("code"), self.finisher)
            elif path == "/api/admin/lobbies/delete":
                live.force_delete(body.get("code"))
            elif path == "/api/admin/settings":
                if not isinstance(body.get("host_requires_login"), bool):
                    raise admin.AdminError("That setting must be on or off.")
                admin.set_setting(conn, "host_requires_login",
                                  "1" if body["host_requires_login"] else "0")
            else:
                raise admin.AdminError("Not found.")
            return {}

        def finisher(self, summary):
            scores.save_game(conn, summary)

        def bank_post(self, path, body):
            qid = body.get("id")
            if path == "/api/questions":
                return {"question": bank.create(
                    conn, body.get("text"), body.get("correct"), body.get("wrong"),
                    body.get("topic"))}
            if not isinstance(qid, int) or isinstance(qid, bool):
                raise bank.BankError("Give the question id.")
            if path == "/api/questions/update":
                return {"question": bank.update(
                    conn, qid, body.get("text"), body.get("correct"),
                    body.get("wrong"), body.get("topic"))}
            bank.delete(conn, qid)
            return {}

        def live_post(self, path, body):
            """Live lobbies. Guests can host and join with no account (unless the admin
            turned that off). A logged-in teacher may host for one of their classes. A
            logged-in player is linked to their account so the score is banked, and a
            member of the lobby's class also has their answers recorded for the dashboard."""
            try:
                row = self.user()
                if path == "/api/live/host":
                    if admin.host_requires_login(conn) and (
                            not row or row["role"] not in STAFF):
                        return self.send_json(403, {
                            "error": "Only teachers and the admin can host games on this device."})
                    host_uid = row["id"] if row else None
                    class_id = body.get("class_id")
                    if class_id is None:    # a guest game: the default (off) applies
                        return self.send_json(200, live.host_new(
                            None, host_uid, config.POWERUPS_DEFAULT))
                    if not row:
                        return self.send_json(401, {"error": "Log in first."})
                    if not isinstance(class_id, int) or isinstance(class_id, bool):
                        raise classes.ClassError("Class not found.")
                    cls = classes._own(conn, row, class_id)
                    out = live.host_new(class_id, host_uid,
                                        classes.powerups_enabled(conn, class_id))
                    out["class"] = {"id": cls["id"], "name": cls["name"],
                                    "powerups": bool(cls["powerups_enabled"])}
                    return self.send_json(200, out)
                if path == "/api/live/join":
                    class_id = live.class_id_of(body.get("code"))
                    uid, member = None, False
                    if row:
                        uid = row["id"]
                        member = (class_id is not None and row["role"] == "student"
                                  and classes.is_member(conn, row["id"], class_id))
                    out = live.join(body.get("code"), body.get("name"), uid, member,
                                    row["outfit"] if row else None)
                    out["counts_for_class"] = member
                    out["class_game"] = class_id is not None
                    out["signed_in"] = row is not None
                    if member:
                        out["class_name"] = classes.get_class(conn, class_id)["name"]
                    return self.send_json(200, out)
                if path == "/api/live/me":
                    return self.send_json(200, live.player_state(
                        body.get("code"), body.get("player_token")))
                if path == "/api/live/buy":
                    return self.send_json(200, live.buy(
                        body.get("code"), body.get("player_token"), body.get("kind")))
                if path == "/api/live/avatar":
                    return self.send_json(200, live.set_avatar(
                        body.get("code"), body.get("player_token"),
                        body.get("outfit")))
                if path == "/api/live/kick":
                    return self.send_json(200, live.kick(
                        body.get("code"), body.get("host_token"), body.get("name")))
                if path == "/api/live/end":
                    return self.send_json(200, live.end_game(
                        body.get("code"), body.get("host_token"),
                        finisher=self.finisher))
                if path == "/api/live/start":
                    quiz_id = body.get("quiz_id")
                    quiz_name = None
                    if quiz_id is not None:
                        if not row or row["role"] not in STAFF:
                            return self.send_json(
                                403, {"error": "That needs a teacher or admin account."})
                        if not isinstance(quiz_id, int) or isinstance(quiz_id, bool):
                            raise quizzes.QuizError("Quiz not found.")
                        quiz_name, qs = quizzes.questions_for(conn, row, quiz_id)
                    else:
                        qs = bank.pick(conn, body.get("ids"))
                    return self.send_json(200, live.start_game(
                        body.get("code"), body.get("host_token"), qs, quiz_name,
                        bool(body.get("shuffle")), body.get("limit")))
                if path == "/api/live/answer":
                    return self.send_json(200, live.answer(
                        body.get("code"), body.get("player_token"),
                        body.get("choice"),
                        recorder=lambda rec: analytics.record(conn, rec)))
                if path == "/api/live/next":
                    return self.send_json(200, live.next_question(
                        body.get("code"), body.get("host_token"),
                        finisher=self.finisher))
                if path == "/api/live/delete":
                    return self.send_json(200, live.delete_game(
                        body.get("code"), body.get("host_token")))
            except (live.LiveError, bank.BankError, classes.ClassError,
                    quizzes.QuizError) as e:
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
