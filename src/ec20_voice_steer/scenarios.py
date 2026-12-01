"""Scripted talkers in a small example room, for dry runs, mock arrays and tests.

The room matches `config.example.yaml`: a lectern at the front, a board to its right, and seats at the back.
Positions are room meters. No scenario comes from a real room or a real recording.
"""

from dataclasses import dataclass

PERIOD_S = 0.2

LECTERN = (0.0, 0.8, 1.6)
BOARD = (2.5, 0.8, 1.6)
SEAT = (0.0, 5.0, 1.2)


@dataclass(frozen=True)
class Talker:
    talker_id: int
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class Step:
    t_s: float
    talkers: tuple[Talker, ...] = ()
    """Who is talking at this moment. Empty means the room is quiet."""


def _hold(start_s: float, seconds: float, *spots: tuple[float, float, float]) -> list[Step]:
    talkers = tuple(Talker(n, *spot) for n, spot in enumerate(spots, start=1))
    return [Step(round(start_s + i * PERIOD_S, 3), talkers) for i in range(round(seconds / PERIOD_S))]


def walk() -> list[Step]:
    """The instructor talks at the lectern, walks to the board while talking, and stays there."""
    steps = _hold(0.0, 3.0, LECTERN)
    count = round(3.0 / PERIOD_S)
    for i in range(count):
        x = LECTERN[0] + (BOARD[0] - LECTERN[0]) * (i + 1) / count
        steps.append(Step(round(3.0 + i * PERIOD_S, 3), (Talker(1, x, LECTERN[1], LECTERN[2]),)))
    return steps + _hold(6.0, 3.0, BOARD)


def question() -> list[Step]:
    """The instructor talks, a student asks a question from a seat, and the instructor answers."""
    return _hold(0.0, 3.0, LECTERN) + _hold(3.6, 3.0, SEAT) + _hold(7.2, 3.0, LECTERN)


def two_talkers() -> list[Step]:
    """The instructor talks alone, then the instructor and a student talk at the same time."""
    return _hold(0.0, 2.0, LECTERN) + _hold(2.0, 3.0, LECTERN, SEAT)


def silence() -> list[Step]:
    """The instructor talks, then the room is quiet."""
    return _hold(0.0, 2.0, LECTERN) + [Step(10.0)]


SCENARIOS = {"walk": walk, "question": question, "two-talkers": two_talkers, "silence": silence}
