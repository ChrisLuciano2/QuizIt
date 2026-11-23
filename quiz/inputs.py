# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Where answers come from. Add new subclasses for buttons or a web page."""
from . import config, powerups


class InputSource:
    def get_answer(self, player, question, shown):
        """Return the chosen choice index (0 based) from the shown indices."""
        raise NotImplementedError

    def get_purchases(self, player, game):
        """Return the power-up kinds this player wants to buy now."""
        return []


class ConsoleInput(InputSource):
    def get_answer(self, player, question, shown):
        while True:
            try:
                pick = int(input(f"{player.name} pick one of "
                                 f"{[i + 1 for i in shown]}: ")) - 1
                if pick in shown:
                    return pick
            except ValueError:
                pass

    def get_purchases(self, player, game):
        kinds = list(config.POWERUP_BASE_PRICES)
        rank = powerups.rank_of(player, game.players)
        menu = ", ".join(
            f"{i + 1}={k} ({powerups.price(k, rank, len(game.players))})"
            for i, k in enumerate(kinds))
        raw = input(f"{player.name} ({player.score} pts) power-ups [{menu}] "
                    "or Enter to skip: ").strip()
        return [kinds[int(c) - 1] for c in raw.split()
                if c.isdigit() and 1 <= int(c) <= len(kinds)]
