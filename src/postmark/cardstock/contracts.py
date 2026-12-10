from dataclasses import dataclass

from ..rules import BenchFault, exact, identifier, number


@dataclass(frozen=True)
class Stock:
    serial: str
    counter: str
    cells: int
    rails: tuple

    @classmethod
    def read(cls, record):
        exact(record, 'serial', 'counter', 'cells', 'rails')
        rails = record['rails']
        if not isinstance(rails, list) or tuple(rails) not in (('face',), ('face', 'review')):
            raise BenchFault('card rails must be face or face and review in that order')
        return cls(identifier(record['serial'], 'card serial'), identifier(record['counter'], 'counter'),
                   number(record['cells'], 'available cells', 1, 32), tuple(rails))

    def export(self):
        return {'serial': self.serial, 'counter': self.counter, 'cells': self.cells, 'rails': list(self.rails)}


def stock_forms(counter, text):
    import csv
    from io import StringIO

    if not isinstance(text, str) or len(text) > 8192:
        raise BenchFault('delivery sheet must be a short CSV document')
    sheet = csv.DictReader(StringIO(text, newline=''), strict=True)
    output = []
    used = set()
    try:
        if sheet.fieldnames != ['serial', 'cells', 'tracks']:
            raise BenchFault('delivery sheet has an unrecognized heading')
        for row in sheet:
            if len(output) >= 100 or None in row or None in row.values():
                raise BenchFault('delivery sheet has malformed lines or too many cards')
            length = row['cells']
            if not length.isascii() or not length.isdecimal() or len(length) > 2:
                raise BenchFault('cell count in a delivery sheet must be a short decimal')
            form = Stock.read({'serial': row['serial'], 'counter': counter, 'cells': int(length),
                               'rails': row['tracks'].split('+')})
            if form.serial in used:
                raise BenchFault('serial is printed twice on the delivery sheet')
            used.add(form.serial)
            output.append(form)
    except csv.Error as exc:
        raise BenchFault(f'malformed delivery sheet: {exc}') from exc
    if not output:
        raise BenchFault('delivery sheet has no stock')
    return output
