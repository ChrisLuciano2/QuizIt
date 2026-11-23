# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Power-ups bought with in-game score, priced by how far ahead you are.

Leaders pay more and trailing players pay less, so an early lead can't snowball
into an unbeatable stack of power-ups. Price is linear in rank:
    rank 0 (leader) -> PRICE_MAX_MULT x base
    last place      -> PRICE_MIN_MULT x base
"""
import random

from . import config


def price_multiplier(rank, n_players):
    if n_players <= 1:
        return 1.0
    behind = rank / (n_players - 1)      # 0 = leader, 1 = last
    return config.PRICE_MAX_MULT - behind * (config.PRICE_MAX_MULT
                                             - config.PRICE_MIN_MULT)


def price(kind, rank, n_players):
    base = config.POWERUP_BASE_PRICES[kind]
    # Half-up to the nearest 10 (round() would use banker's rounding).
    return int(base * price_multiplier(rank, n_players) / 10 + 0.5) * 10


def rank_of(player, players):
    """0-based rank by score; ties share the better rank."""
    return sum(1 for p in players if p.score > player.score)


def buy(player, kind, players, enabled=True):
    """Charge the player and queue the power-up. Returns the price paid."""
    if not enabled:
        raise ValueError("Power-ups are turned off for this class.")
    if kind not in config.POWERUP_BASE_PRICES:
        raise ValueError(f"Unknown power-up: {kind}")
    cost = price(kind, rank_of(player, players), len(players))
    if player.score < cost:
        raise ValueError(f"Need {cost} points for {kind}.")
    player.score -= cost
    player.active.add(kind)
    return cost


def apply_fifty_fifty(question):
    """Return the choice indices left after removing two wrong answers."""
    wrong = [i for i, c in enumerate(question.choices) if c != question.correct]
    keep = random.choice(wrong)
    return sorted(i for i, c in enumerate(question.choices)
                  if c == question.correct or i == keep)
