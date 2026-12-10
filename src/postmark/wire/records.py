from dataclasses import dataclass

from ..rules import BenchFault

MAX_CELL = 32
MAX_GLYPHS = 64
LEADER = b'PP1\n'


class TapeFault(BenchFault):
    def __init__(self, position, problem):
        super().__init__(f'byte {position}: {problem}', 422)
        self.position = position


@dataclass(frozen=True)
class Record:
    command: str
    cell: int
    text: str | None
    source: tuple
    payload: tuple | None

    def export(self):
        return {'command': self.command, 'cell': self.cell, 'text': self.text,
                'source': list(self.source), 'payload': list(self.payload) if self.payload else None}
