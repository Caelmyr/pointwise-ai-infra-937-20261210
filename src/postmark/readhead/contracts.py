from ..inkroom import decode
from ..printshop import impression
from ..rules import BenchFault, exact, identifier


def sample(body):
    exact(body, 'scan', 'operator', 'image')
    name = identifier(body['scan'], 'scan')
    operator = identifier(body['operator'], 'scan operator')
    document = decode(body['image'])
    entries = {}
    for row in document['impressions']:
        mark = impression(row['rail'], row['cell'], row['style'], row['text'])
        key = location(mark)
        if key in entries:
            raise BenchFault('scanner has two impressions for the same die location')
        entries[key] = mark
    return {'scan': name, 'operator': operator, 'serial': document['serial'],
            'impressions': [entries[key] for key in sorted(entries)]}


def findings(rows):
    from csv import writer
    from io import StringIO

    file = StringIO(newline='')
    output = writer(file, lineterminator='\r\n')
    fields = ('rail', 'cell', 'style', 'reason', 'expected', 'found')
    output.writerow(fields)
    for item in rows:
        output.writerow('' if item[key] is None else item[key] for key in fields)
    return file.getvalue()


def location(row):
    return row['rail'], row['cell'], row['style']


def scan_locations(report):
    return {location(row): row['text'] for row in report['observed']['impressions']}


def observation_at(report, cell):
    return {'scan': report['scan'], 'cell': cell,
            'marks': [row for row in report['observed']['impressions'] if row['cell'] == cell],
            'findings': [row for row in report['mismatches'] if row['cell'] == cell]}
