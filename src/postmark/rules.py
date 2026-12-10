import re


class BenchFault(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def identifier(value, label):
    if not isinstance(value, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,35}', value) is None:
        raise BenchFault(f'{label} is not a printed identifier')
    return value


def number(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise BenchFault(f'{label} must be an integer from {low} to {high}')
    return value


def exact(data, *fields):
    if not isinstance(data, dict) or data.keys() != set(fields):
        raise BenchFault('expected fields: ' + ', '.join(fields))


def keyed(state, table, key):
    key = identifier(key, table)
    entry = state.get(table, {}).get(key)
    if entry is None:
        raise BenchFault(f'{table} has no item named {key}', 404)
    return entry
