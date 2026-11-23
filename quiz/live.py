# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Live games: many lobbies at once, each joined by code or QR.

A lobby is one hosted game. Players join from their phones with a name (no sign-up
needed); a logged-in player is linked to their account so their score is banked and,
in a class game, their answers feed the teacher's dashboard.

Power-ups (50/50, time freeze, double points) exist only in a game whose class has
them switched on; they are bought with in-game score at a price set by rank.

A game runs  lobby -> playing -> ended.  While playing, every question has two phases:
    question   everyone can answer until the timer runs out or all have answered
    reveal     the correct answer, who picked what, and the leaderboard

The correct answer stays on the server until the reveal. Phase changes happen when
the host presses the button, and also on their own when the timer runs out or every
player has answered (checked lazily whenever anyone asks for the state).
"""
import random
import secrets
import socket
import sys
import threading
import time

from . import config, outfits, powerups
from .game import FREEZE_SECONDS, score_for

CODE_CHARS = "ACDEFGHJKLMNPQRTUVWXY346789"  # no 0/O/1/I, easy to read off a screen

AWARD_TITLES = {"mvp": "MVP", "sharpshooter": "Sharpshooter",
                "speedster": "Speedster", "streak": "Streak master"}


class LiveError(Exception):
    pass


class Lobby:
    def __init__(self, code, class_id=None, host_user_id=None):
        self.code = code
        self.class_id = class_id           # set when a teacher hosts for a class
        self.host_user_id = host_user_id   # the logged-in host, if any
        self.session_id = secrets.token_hex(8)   # opaque id of this game
        self.host_token = secrets.token_urlsafe(16)
        self.status = "lobby"              # lobby -> playing -> ended
        self.phase = "question"            # while playing: question -> reveal
        self.players = {}                  # token -> player dict, see _new_player
        self.created = time.time()
        self.started_at = None
        self.ended_at = None
        self.quiz_name = None
        self.questions = []                # [{"id","text","choices","correct","seconds"}]
        self.q_index = -1
        self.q_started = None
        self.reveal = None                 # {"correct_index", "counts"} once revealed
        self.answered = set()              # tokens that answered the current question
        self.played = False                # True once a game was started
        self.persisted = False
        self.version = 0
        self.powerups = False              # fixed when the lobby opens (class setting)
        self.q_extra = 0.0                 # extra seconds this question if someone froze time
        self.powerup_log = []              # [{"name","kind"}] used for the current question


_lock = threading.RLock()
_lobbies = {}    # code -> Lobby


def _new_player(name, outfit, user_id, class_member):
    return {"name": name, "outfit": outfit, "joined": time.time(), "score": 0,
            "user_id": user_id,              # logged-in account, or None for a guest
            "class_member": class_member,    # logged-in member of the lobby's class
            "answered": 0, "correct": 0, "streak": 0, "best_streak": 0,
            "correct_time": 0.0, "correct_ontime": 0,
            "choice": None, "last": None, "rank_before": None,
            "active": set(), "hidden": [], "spent": 0}


def _new_code():
    return "".join(secrets.choice(CODE_CHARS) for _ in range(6))


def normalize_code(code):
    return (code or "").strip().upper().replace(" ", "").replace("-", "")


def _prune(now=None):
    """Drop lobbies nobody ended, and ended ones past their keep time."""
    now = now or time.time()
    for code in [c for c, lb in _lobbies.items()
                 if now - lb.created > config.LOBBY_LIFETIME
                 or (lb.ended_at and now - lb.ended_at > config.ENDED_KEEP)]:
        del _lobbies[code]


def host_new(class_id=None, host_user_id=None, powerups_on=False):
    """Open a new lobby. Other lobbies keep running. `powerups_on` is the class's
    setting (or the default for a guest game); it can't change once the lobby is open."""
    with _lock:
        _prune()
        if len(_lobbies) >= config.MAX_LOBBIES:
            raise LiveError("Too many games are running on this device. "
                            "Ask an admin to end one.")
        code = _new_code()
        while code in _lobbies:
            code = _new_code()
        lobby = Lobby(code, class_id, host_user_id)
        lobby.powerups = bool(powerups_on)
        _lobbies[code] = lobby
        return {"code": code, "host_token": lobby.host_token}


def _get(code):
    lobby = _lobbies.get(normalize_code(code))
    if lobby is None:
        raise LiveError("No lobby with that code. Ask the host for a new one.")
    if time.time() - lobby.created > config.LOBBY_LIFETIME:
        _lobbies.pop(lobby.code, None)
        raise LiveError("That lobby has expired.")
    return lobby


def class_id_of(code):
    """The class a lobby was hosted for, or None for a guest lobby."""
    return _get(code).class_id


def _bump(lobby):
    lobby.version += 1


# -- ranking and awards -----------------------------------------------------

def _avg_correct(p):
    return round(p["correct_time"] / p["correct_ontime"], 2) if p["correct_ontime"] else None


def _ranked(lobby):
    """Players best first. Equal scores share a rank (1, 2, 2, 4)."""
    def key(item):
        p = item[1]
        avg = _avg_correct(p)
        return (-p["score"], -p["correct"], avg if avg is not None else 1e9,
                p["name"].lower())
    rows, prev_score, prev_rank = [], None, 0
    for i, (token, p) in enumerate(sorted(lobby.players.items(), key=key)):
        rank = prev_rank if p["score"] == prev_score else i + 1
        prev_score, prev_rank = p["score"], rank
        rows.append({"token": token, "rank": rank, "name": p["name"],
                     "outfit": p["outfit"], "score": p["score"],
                     "answered": p["answered"], "correct": p["correct"],
                     "accuracy": round(p["correct"] / p["answered"], 4) if p["answered"] else None,
                     "best_streak": p["best_streak"], "avg_correct_seconds": _avg_correct(p),
                     "user_id": p["user_id"], "class_member": p["class_member"]})
    return rows


def awards(rows):
    """MVP and the other awards, from ranked rows. At most one winner each."""
    out = _awards(rows)
    for a in out:
        a["title"] = AWARD_TITLES[a["key"]]
    return out


def _awards(rows):
    out = []
    if not rows:
        return out
    top = rows[0]
    if top["score"] > 0:
        out.append({"key": "mvp", "name": top["name"],
                    "detail": f"{top['score']:,} points"})
    if len(rows) < 2:
        return out
    acc = [r for r in rows if r["answered"] >= config.AWARD_MIN_ANSWERED
           and r["accuracy"]]
    if acc:
        best = max(acc, key=lambda r: (r["accuracy"], r["score"]))
        out.append({"key": "sharpshooter", "name": best["name"],
                    "detail": f"{round(best['accuracy'] * 100)}% correct"})
    fast = [r for r in rows if r["correct"] >= config.AWARD_MIN_CORRECT
            and r["avg_correct_seconds"] is not None]
    if fast:
        best = min(fast, key=lambda r: (r["avg_correct_seconds"], -r["score"]))
        out.append({"key": "speedster", "name": best["name"],
                    "detail": f"{best['avg_correct_seconds']} s average on right answers"})
    streak = [r for r in rows if r["best_streak"] >= config.STREAK_FOR_AWARD]
    if streak:
        best = max(streak, key=lambda r: (r["best_streak"], r["score"]))
        out.append({"key": "streak", "name": best["name"],
                    "detail": f"{best['best_streak']} right in a row"})
    return out


def _public_row(r, delta=None):
    row = {"rank": r["rank"], "name": r["name"], "outfit": r["outfit"],
           "score": r["score"]}
    if delta is not None:
        row["delta"] = delta
    return row


# -- phases -----------------------------------------------------------------

def _begin_question(lobby, index):
    lobby.q_index = index
    lobby.q_started = time.time()
    lobby.phase = "question"
    lobby.reveal = None
    lobby.answered = set()
    for row in _ranked(lobby):
        lobby.players[row["token"]]["rank_before"] = row["rank"]
    q = lobby.questions[index]
    lobby.q_extra, lobby.powerup_log = 0.0, []
    for p in lobby.players.values():
        p["choice"], p["last"] = None, None
        p["hidden"] = _fifty(q) if "fifty_fifty" in p["active"] else []
        if "time_freeze" in p["active"]:
            lobby.q_extra = float(FREEZE_SECONDS)
        for kind in sorted(p["active"]):           # bought during the last reveal
            lobby.powerup_log.append({"name": p["name"], "kind": kind})
    _bump(lobby)


def _fifty(q):
    """Indices to hide for 50/50: every wrong answer but one."""
    wrong = [i for i, c in enumerate(q["choices"]) if c != q["correct"]]
    if len(wrong) < 2:
        return []
    keep = random.choice(wrong)
    return [i for i in wrong if i != keep]


def _reveal(lobby):
    q = lobby.questions[lobby.q_index]
    counts = [0] * len(q["choices"])
    for p in lobby.players.values():
        p["active"], p["hidden"] = set(), []      # power-ups last one question
        if p["choice"] is not None:
            counts[p["choice"]] += 1
        else:                              # no answer: not right, streak broken
            p["streak"] = 0
            p["last"] = {"answered": False, "right": False, "earned": 0,
                         "late": False, "choice": None}
    lobby.reveal = {"correct_index": q["choices"].index(q["correct"]),
                    "counts": counts}
    lobby.phase = "reveal"
    _bump(lobby)


def _tick(lobby):
    """Move a question on by itself when time is up or everyone has answered."""
    if lobby.status != "playing" or lobby.phase != "question":
        return
    q = lobby.questions[lobby.q_index]
    over = (time.time() - lobby.q_started
            >= q["seconds"] + lobby.q_extra + config.ANSWER_GRACE)
    everyone = bool(lobby.players) and len(lobby.answered) >= len(lobby.players)
    if over or everyone:
        _reveal(lobby)


def _finish(lobby, finisher=None):
    """End the game, then hand the final standings to `finisher` exactly once.

    A failing finisher (database trouble) never undoes or blocks the game.
    """
    if lobby.status == "ended":
        return
    lobby.status = "ended"
    lobby.ended_at = time.time()
    _bump(lobby)
    if finisher and lobby.played and not lobby.persisted:
        lobby.persisted = True
        rows = _ranked(lobby)
        by_name = {a["name"]: [] for a in awards(rows)}
        for a in awards(rows):
            by_name[a["name"]].append(a["key"])
        summary = {"session_id": lobby.session_id, "host_user_id": lobby.host_user_id,
                   "class_id": lobby.class_id, "quiz_name": lobby.quiz_name,
                   "question_count": len(lobby.questions), "players": len(rows),
                   "started": lobby.started_at, "ended": lobby.ended_at,
                   "rows": [dict(r, awards=by_name.get(r["name"], [])) for r in rows]}
        try:
            finisher(summary)
        except Exception as e:
            sys.stderr.write("game results not saved: %r\n" % (e,))


# -- reading state ----------------------------------------------------------

_POLL = {"lobby": 2000, "question": 1000, "reveal": 1500, "ended": 4000}


def _state(lobby):
    _tick(lobby)
    rows = _ranked(lobby)
    out = {"code": lobby.code, "status": lobby.status, "v": lobby.version,
           "phase": lobby.phase if lobby.status == "playing" else None,
           "class_game": lobby.class_id is not None, "quiz": lobby.quiz_name,
           "powerups": lobby.powerups,
           "max_players": config.MAX_PLAYERS,
           "poll_ms": _POLL[lobby.status if lobby.status != "playing"
                            else lobby.phase],
           "players": [{"name": p["name"], "outfit": p["outfit"], "score": p["score"]}
                       for p in lobby.players.values()],
           "question": None, "results": None, "awards": None}
    reveal = lobby.status == "playing" and lobby.phase == "reveal"
    moves = reveal and lobby.q_index > 0        # everyone starts tied, so no arrows after Q1
    out["leaderboard"] = [
        _public_row(r, (lobby.players[r["token"]]["rank_before"] or r["rank"]) - r["rank"]
                    if moves else None) for r in rows[:10]]
    if lobby.status == "playing":
        q = lobby.questions[lobby.q_index]
        total = q["seconds"] + lobby.q_extra
        left = max(0.0, total - (time.time() - lobby.q_started))
        out["question"] = {"index": lobby.q_index, "total": len(lobby.questions),
                           "text": q["text"], "choices": q["choices"],
                           "seconds": total, "seconds_left": round(left, 1),
                           "answered": len(lobby.answered), "phase": lobby.phase,
                           "powerups": list(lobby.powerup_log)}
        if reveal:
            out["question"].update(correct_index=lobby.reveal["correct_index"],
                                   correct=q["correct"], counts=lobby.reveal["counts"])
    if lobby.status == "ended":
        out["results"] = [{k: v for k, v in r.items()
                           if k not in ("token", "user_id", "class_member")}
                          for r in rows]
        keyed = {}
        for a in awards(rows):
            keyed.setdefault(a["name"], []).append(a["key"])
        for r in out["results"]:
            r["awards"] = keyed.get(r["name"], [])
        out["awards"] = awards(rows)
    return out


def state(code):
    lobby = _get(code)
    with _lock:
        return _state(lobby)


def player_state(code, player_token):
    """The public state plus what this one player needs: their rank and result."""
    lobby = _get(code)
    with _lock:
        player = _find_player(lobby, player_token)
        out = _state(lobby)
        rows = _ranked(lobby)
        mine = next(r for r in rows if r["token"] == player_token)
        revealed = lobby.status == "ended" or (
            lobby.status == "playing" and lobby.phase == "reveal")
        you = {"name": player["name"], "outfit": player["outfit"],
               "score": player["score"], "rank": mine["rank"], "of": len(rows),
               "streak": player["streak"], "best_streak": player["best_streak"],
               "answered": player_token in lobby.answered,
               "choice": player["choice"],
               "counts_for_class": bool(player["class_member"]),
               "result": player["last"] if revealed else None}
        if revealed and lobby.status == "playing" and lobby.q_index > 0:
            you["moved"] = (player["rank_before"] or mine["rank"]) - mine["rank"]
        you["active"] = sorted(player["active"])
        you["hidden"] = list(player["hidden"])
        you["shop"] = _shop(lobby, player_token, player)
        if lobby.status == "playing" and lobby.phase == "question":
            q = lobby.questions[lobby.q_index]
            total = q["seconds"] + (FREEZE_SECONDS if "time_freeze" in player["active"] else 0)
            out["question"]["seconds"] = total
            out["question"]["seconds_left"] = round(
                max(0.0, total - (time.time() - lobby.q_started)), 1)
        out["you"] = you
        return out


def _shop(lobby, token, player):
    """What this player can buy right now, with prices, or None when nothing can be."""
    if not lobby.powerups or lobby.status != "playing":
        return None
    if lobby.phase == "question":
        if token in lobby.answered:
            return None
        target, when = lobby.questions[lobby.q_index], "now"
    else:
        if lobby.q_index + 1 >= len(lobby.questions):
            return None
        target, when = lobby.questions[lobby.q_index + 1], "next"
    n, rank = len(lobby.players), _rank0(lobby, player)
    shop = {}
    for kind in config.POWERUP_BASE_PRICES:
        price = powerups.price(kind, rank, n)
        reason = None
        if kind in player["active"]:
            reason = "ready"
        elif kind == "fifty_fifty" and len(target["choices"]) < 3:
            reason = "two_choices"
        elif player["score"] < price:
            reason = "points"
        shop[kind] = {"price": price, "reason": reason, "when": when}
    return shop


def _rank0(lobby, player):
    """0-based rank by score for pricing: the leader is 0, ties share the better rank."""
    return sum(1 for o in lobby.players.values() if o["score"] > player["score"])


def snapshot_all():
    """Admin view of every lobby (never includes tokens), newest first."""
    with _lock:
        _prune()
        return [{"code": lb.code, "status": lb.status, "players": len(lb.players),
                 "class_id": lb.class_id, "host_user_id": lb.host_user_id,
                 "quiz": lb.quiz_name, "powerups": lb.powerups,
                 "question": lb.q_index if lb.status == "playing" else None,
                 "questions": len(lb.questions), "created": lb.created}
                for lb in sorted(_lobbies.values(), key=lambda x: -x.created)]


# -- players ----------------------------------------------------------------

def join(code, name, user_id=None, class_member=False, outfit=None):
    """Join a lobby. `user_id` links a logged-in account; `class_member` marks one
    who belongs to the lobby's class, which is what lets their answers count for
    that class's dashboard."""
    name = (name or "").strip()[:16]
    if not name:
        raise LiveError("Enter a name.")
    lobby = _get(code)
    with _lock:
        if user_id is not None:       # refresh or second device: same player again
            for tok, p in lobby.players.items():
                if p.get("user_id") == user_id:
                    return {"player_token": tok, "name": p["name"],
                            "code": lobby.code, "rejoined": True}
        if lobby.status != "lobby":
            raise LiveError("This game already started.")
        if len(lobby.players) >= config.MAX_PLAYERS:
            raise LiveError(f"This game is full ({config.MAX_PLAYERS} players).")
        if any(p["name"].lower() == name.lower() for p in lobby.players.values()):
            raise LiveError("That name is taken in this lobby. Try another.")
        token = secrets.token_urlsafe(16)
        lobby.players[token] = _new_player(
            name, outfit if outfit in outfits.OUTFITS else outfits.STARTER,
            user_id, bool(class_member and lobby.class_id is not None))
        _bump(lobby)
        return {"player_token": token, "name": name, "code": lobby.code,
                "rejoined": False}


def _find_player(lobby, player_token):
    player = lobby.players.get(player_token)
    if not player:
        raise LiveError("You're not in this lobby. Rejoin with the code.")
    return player


def set_avatar(code, player_token, outfit):
    if outfit not in outfits.OUTFITS:
        raise LiveError("Not a real outfit.")
    lobby = _get(code)
    with _lock:
        player = _find_player(lobby, player_token)
        player["outfit"] = outfit
        _bump(lobby)
    return {"ok": True}


def kick(code, host_token, name):
    """Host removes a player from the lobby (before the game starts)."""
    lobby = _host_lobby(code, host_token)
    with _lock:
        if lobby.status != "lobby":
            raise LiveError("Players can only be removed before the game starts.")
        for tok, p in list(lobby.players.items()):
            if p["name"].lower() == str(name or "").strip().lower():
                del lobby.players[tok]
                _bump(lobby)
                return _state(lobby)
        raise LiveError("No player with that name.")


# -- host controls ----------------------------------------------------------

def _host_lobby(code, host_token):
    lobby = _get(code)
    if not secrets.compare_digest(str(host_token or ""), lobby.host_token):
        raise LiveError("Only the host can do that.")
    return lobby


def start_game(code, host_token, questions, quiz_name=None, shuffle=False, limit=None):
    """Host starts play. `questions` are bank dicts: text, correct, wrong, seconds."""
    lobby = _host_lobby(code, host_token)
    with _lock:
        if lobby.status != "lobby":
            raise LiveError("This game already started.")
        if not lobby.players:
            raise LiveError("Wait for at least one player to join.")
        questions = list(questions or [])
        if not questions:
            raise LiveError("No questions to play.")
        if shuffle:
            random.shuffle(questions)
        if limit is not None:
            if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
                raise LiveError("Question count must be a whole number of 1 or more.")
            questions = questions[:limit]
        lobby.questions = []
        for q in questions:
            choices = [q["correct"]] + list(q["wrong"])
            random.shuffle(choices)
            lobby.questions.append({"id": q.get("id"), "text": q["text"],
                                    "choices": choices, "correct": q["correct"],
                                    "seconds": q["seconds"]})
        lobby.quiz_name = quiz_name
        lobby.status, lobby.played = "playing", True
        lobby.started_at = time.time()
        _begin_question(lobby, 0)
        return _state(lobby)


def answer(code, player_token, choice, recorder=None):
    """A player locks in a choice. One answer per question.

    Right and on time scores by speed. Right but within the grace second after the
    timer is "late" and scores 0 (but still counts as correct for accuracy).
    `recorder(record)` is called after scoring, for logged-in members of the lobby's
    class only. If it raises, the game carries on and the score stands.
    """
    record = None
    lobby = _get(code)
    with _lock:
        player = _find_player(lobby, player_token)
        _tick(lobby)
        if lobby.status != "playing" or lobby.phase != "question":
            raise LiveError("Answers are closed for this question.")
        q = lobby.questions[lobby.q_index]
        if not isinstance(choice, int) or isinstance(choice, bool) \
                or not 0 <= choice < len(q["choices"]):
            raise LiveError("Pick one of the answers shown.")
        if player_token in lobby.answered:
            raise LiveError("You already answered this question.")
        if choice in player["hidden"]:
            raise LiveError("Your 50/50 removed that answer.")
        lobby.answered.add(player_token)
        player["choice"] = choice
        elapsed = time.time() - lobby.q_started
        allowed = q["seconds"] + (FREEZE_SECONDS if "time_freeze" in player["active"] else 0)
        late = elapsed > allowed
        right = q["choices"][choice] == q["correct"]
        earned, doubled = 0, False
        player["answered"] += 1
        if right:
            player["correct"] += 1
            player["streak"] += 1
            player["best_streak"] = max(player["best_streak"], player["streak"])
            if not late:
                earned = score_for(allowed, elapsed)
                if "double_points" in player["active"]:
                    earned, doubled = earned * 2, True
                player["score"] += earned
                player["correct_time"] += elapsed
                player["correct_ontime"] += 1
        else:
            player["streak"] = 0
        player["last"] = {"answered": True, "right": right, "earned": earned,
                          "late": late, "choice": choice, "doubled": doubled}
        _bump(lobby)
        if (recorder and player.get("class_member") and player.get("user_id") is not None
                and lobby.class_id is not None and q.get("id") is not None):
            record = {"session_id": lobby.session_id, "user_id": player["user_id"],
                      "class_id": lobby.class_id, "question_id": q["id"],
                      "chosen": q["choices"][choice], "correct": right,
                      "elapsed": round(elapsed, 2), "late": late, "ts": time.time()}
        _tick(lobby)        # last answer in? show the reveal straight away
    if record is not None:
        try:
            recorder(record)
        except Exception as e:      # never lose the score over a logging fault
            sys.stderr.write("response not recorded: %r\n" % (e,))
    return {"locked": True}


def buy(code, player_token, kind):
    """Spend in-game score on a power-up.

    During a question (before answering) it works on this question. During the reveal
    it is for the next one. One of each kind at a time. Refused outright when the game's
    class has power-ups off: this check is here, in the engine, not just in the buttons.
    """
    lobby = _get(code)
    with _lock:
        player = _find_player(lobby, player_token)
        _tick(lobby)
        if not lobby.powerups:
            raise LiveError("Power-ups are turned off for this game.")
        if kind not in config.POWERUP_BASE_PRICES:
            raise LiveError("Unknown power-up.")
        if lobby.status != "playing":
            raise LiveError("Power-ups can only be bought while the game is running.")
        if lobby.phase == "question":
            if player_token in lobby.answered:
                raise LiveError("You already answered. Buy for the next question after the reveal.")
            target, now = lobby.questions[lobby.q_index], True
        else:
            if lobby.q_index + 1 >= len(lobby.questions):
                raise LiveError("That was the last question.")
            target, now = lobby.questions[lobby.q_index + 1], False
        if kind in player["active"]:
            raise LiveError("You already have that one ready.")
        if kind == "fifty_fifty" and len(target["choices"]) < 3:
            raise LiveError("50/50 does nothing on a question with two choices.")
        price = powerups.price(kind, _rank0(lobby, player), len(lobby.players))
        if player["score"] < price:
            raise LiveError(f"You need {price} points for that.")
        player["score"] -= price
        player["spent"] += price
        player["active"].add(kind)
        if now:
            if kind == "fifty_fifty":
                player["hidden"] = _fifty(target)
            elif kind == "time_freeze":
                lobby.q_extra = float(FREEZE_SECONDS)
            lobby.powerup_log.append({"name": player["name"], "kind": kind})
        _bump(lobby)
        return {"kind": kind, "price": price, "score": player["score"],
                "applies": "now" if now else "next"}


def next_question(code, host_token, finisher=None):
    """Host moves on: show the answer, then the next question, then the end."""
    lobby = _host_lobby(code, host_token)
    with _lock:
        _tick(lobby)
        if lobby.status != "playing":
            raise LiveError("The game is not in play.")
        if lobby.phase == "question":
            _reveal(lobby)
        elif lobby.q_index + 1 >= len(lobby.questions):
            _finish(lobby, finisher)
        else:
            _begin_question(lobby, lobby.q_index + 1)
        return _state(lobby)


def end_game(code, host_token, demo_scores=False, finisher=None):
    """Host ends the game early or after play. Scores are real (0 if nothing was played).

    demo_scores=True keeps the old placeholder scores for a demo with no questions.
    """
    lobby = _host_lobby(code, host_token)
    with _lock:
        _tick(lobby)
        if demo_scores and not lobby.played:
            rng = secrets.SystemRandom()
            for p in lobby.players.values():
                if p["score"] == 0:
                    p["score"] = rng.randint(400, 1000)
        _finish(lobby, finisher)
        return _state(lobby)


def delete_game(code, host_token):
    """Host deletes the lobby and everything in it. The code stops working."""
    lobby = _host_lobby(code, host_token)
    with _lock:
        _lobbies.pop(lobby.code, None)
    return {"ok": True}


def force_end(code, finisher=None):
    """Admin override: end any lobby without its host token."""
    lobby = _get(code)
    with _lock:
        _tick(lobby)
        _finish(lobby, finisher)
        return _state(lobby)


def force_delete(code):
    """Admin override: remove any lobby without its host token."""
    lobby = _get(code)
    with _lock:
        _lobbies.pop(lobby.code, None)
    return {"ok": True}


def _detect_ip(out):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))  # no packet actually sent, just picks a route
            ip = s.getsockname()[0]
        finally:
            s.close()
        if ip and not ip.startswith("127."):
            return out.append(ip)
    except OSError:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return out.append(ip)
    except OSError:
        pass


def local_ip(timeout=1.0):
    """Best-guess LAN IP so a QR code points somewhere a phone can reach.

    Some environments (firewalled, sandboxed, no network) block the socket
    call itself without raising, which would hang the request handler.
    Running it in a daemon thread with a hard join timeout means this
    function always returns, even if that detection thread never finishes.
    """
    out = []
    t = threading.Thread(target=_detect_ip, args=(out,), daemon=True)
    t.start()
    t.join(timeout)
    return out[0] if out else "127.0.0.1"


def host_info():
    return {"ip": local_ip(), "port": config.PORT}
