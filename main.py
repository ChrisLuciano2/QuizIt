from quiz import ConsoleInput, Game, Player, Question, WrongAnswerGenerator

questions = [
    Question("What is the capital of France?", "Paris"),
    Question("What planet is known as the Red Planet?", "Mars"),
]
players = [Player("Chris"), Player("Sam")]

Game(questions, players, WrongAnswerGenerator(), ConsoleInput()).run()
