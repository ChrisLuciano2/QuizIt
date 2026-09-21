"""Where answers come from. Add new subclasses for buttons or a web page."""


class InputSource:
    def get_answer(self, player, question):
        """Return the chosen choice index (0 based)."""
        raise NotImplementedError


class ConsoleInput(InputSource):
    def get_answer(self, player, question):
        n = len(question.choices)
        while True:
            try:
                pick = int(input(f"{player.name} pick 1-{n}: ")) - 1
                if 0 <= pick < n:
                    return pick
            except ValueError:
                pass
