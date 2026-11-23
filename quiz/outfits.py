# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Outfit catalog and the loot-box roll. Play-points only, never real money."""
import random

from . import config

RARITY_WEIGHTS = {"common": 70, "rare": 25, "legendary": 5}
DUPLICATE_REFUND = {"common": 100, "rare": 250, "legendary": 500}

OUTFITS = {
    "classic":  {"name": "Classic",      "rarity": "common",    "shirt": "#522498", "hat": None},
    "midnight": {"name": "Midnight",     "rarity": "common",    "shirt": "#111111", "hat": None},
    "antelope": {"name": "Antelope Tee", "rarity": "common",    "shirt": "#ffffff", "hat": None},
    "cap":      {"name": "Lopes Cap",    "rarity": "rare",      "shirt": "#522498", "hat": "cap"},
    "grad":     {"name": "Grad Cap",     "rarity": "rare",      "shirt": "#111111", "hat": "grad"},
    "crown":    {"name": "Quiz Crown",   "rarity": "legendary", "shirt": "#f5c542", "hat": "crown"},
}
# Everyone starts with it, so it is not in the roll pool.
STARTER = "classic"


def roll(rng=random):
    """Pick a rarity by weight, then an outfit of that rarity (starter excluded)."""
    rarity = rng.choices(list(RARITY_WEIGHTS),
                         weights=list(RARITY_WEIGHTS.values()))[0]
    pool = [k for k, o in OUTFITS.items()
            if o["rarity"] == rarity and k != STARTER]
    return rng.choice(pool)


def open_box(conn, user_id, rng=random):
    """Spend GACHA_COST, roll, and grant the outfit (or refund on a duplicate)."""
    with conn:
        row = conn.execute("SELECT points FROM users WHERE id = ?",
                           (user_id,)).fetchone()
        if row["points"] < config.GACHA_COST:
            raise ValueError("Not enough points.")
        outfit = roll(rng)
        owned = conn.execute(
            "SELECT 1 FROM inventory WHERE user_id = ? AND outfit_id = ?",
            (user_id, outfit)).fetchone()
        refund = DUPLICATE_REFUND[OUTFITS[outfit]["rarity"]] if owned else 0
        if not owned:
            conn.execute("INSERT INTO inventory VALUES (?, ?)",
                         (user_id, outfit))
        conn.execute("UPDATE users SET points = points - ? + ? WHERE id = ?",
                     (config.GACHA_COST, refund, user_id))
    return {"outfit": outfit, "duplicate": bool(owned), "refund": refund}


def equip(conn, user_id, outfit):
    with conn:
        owned = conn.execute(
            "SELECT 1 FROM inventory WHERE user_id = ? AND outfit_id = ?",
            (user_id, outfit)).fetchone()
        if not owned:
            raise ValueError("You don't own that outfit.")
        conn.execute("UPDATE users SET outfit = ? WHERE id = ?",
                     (outfit, user_id))
