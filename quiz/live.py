"""A single live lobby: one device, one game, players join with a code or QR.

This is deliberately separate from the logged-in account system (auth.py) so a
guest can join a live game on a phone with just a name, no sign-up. A host
starts one lobby at a time; starting a new one replaces whatever was there.
"""
import secrets
import socket
import threading
import time

from . import config, outfits

CODE_CHARS = "ACDEFGHJKLMNPQRTUVWXY346789"  # no 0/O/1/I, easy to read off a screen
JOIN_WINDOW = 3 * 3600  # a stale lobby nobody ended is dropped after 3 hours


class LiveError(Exception):
    pass


class Lobby:
    def __init__(self, code):
        self.code = code
        self.host_token = secrets.token_urlsafe(16)
        self.status = "lobby"  # lobby -> ended
        self.players = {}      # token -> {"name", "outfit", "joined", "score"}
        self.created = time.time()
        self.ended_at = None

    def player_list(self):
        return [{"name": p["name"], "outfit": p["outfit"], "score": p["score"]}
                for p in self.players.values()]

    def results(self):
        ranked = sorted(self.player_list(), key=lambda p: p["score"], reverse=True)
        return [{"rank": i + 1, **p} for i, p in enumerate(ranked)]


_lock = threading.RLock()  # reentrant: end_game() calls state() while still holding it
_lobby = None  # type: Lobby | None


def _new_code():
    return "".join(secrets.choice(CODE_CHARS) for _ in range(6))


def normalize_code(code):
    return (code or "").strip().upper().replace(" ", "").replace("-", "")


def host_new():
    """Start a fresh lobby, replacing any previous one."""
    global _lobby
    with _lock:
        _lobby = Lobby(_new_code())
        return {"code": _lobby.code, "host_token": _lobby.host_token}


def _get(code):
    if _lobby is None or normalize_code(code) != _lobby.code:
        raise LiveError("No lobby with that code. Ask the host for a new one.")
    if time.time() - _lobby.created > JOIN_WINDOW:
        raise LiveError("That lobby has expired.")
    return _lobby


def state(code):
    lobby = _get(code)
    with _lock:
        return {"code": lobby.code, "status": lobby.status,
                "players": lobby.player_list(),
                "results": lobby.results() if lobby.status == "ended" else None}


def join(code, name):
    name = (name or "").strip()[:16]
    if not name:
        raise LiveError("Enter a name.")
    lobby = _get(code)
    with _lock:
        if lobby.status != "lobby":
            raise LiveError("This game already started.")
        if any(p["name"].lower() == name.lower() for p in lobby.players.values()):
            raise LiveError("That name is taken in this lobby. Try another.")
        token = secrets.token_urlsafe(16)
        lobby.players[token] = {"name": name, "outfit": outfits.STARTER,
                                "joined": time.time(), "score": 0}
        return {"player_token": token, "name": name, "code": lobby.code}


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
    return {"ok": True}


def end_game(code, host_token, demo_scores=True):
    """Host ends the game. Demo scores stand in until real Play scoring exists."""
    lobby = _get(code)
    with _lock:
        if host_token != lobby.host_token:
            raise LiveError("Only the host can end this game.")
        if demo_scores:
            rng = secrets.SystemRandom()
            for p in lobby.players.values():
                if p["score"] == 0:
                    p["score"] = rng.randint(400, 1000)
        lobby.status = "ended"
        lobby.ended_at = time.time()
        return state(code)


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
