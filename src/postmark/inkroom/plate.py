from csv import DictReader, writer
from io import StringIO

from ..rules import BenchFault, identifier


def print_scan(serial, pulls):
    file = StringIO(newline='')
    marks = writer(file, lineterminator='\r\n')
    marks.writerow(('serial', 'rail', 'cell', 'style', 'text'))
    for row in pulls:
        marks.writerow((serial, row['rail'], row['cell'], row['style'], row['text']))
    return file.getvalue()


def scan_document(document):
    if not isinstance(document, str) or len(document.encode('utf-8', errors='surrogatepass')) > 16384 or any(
            0xD800 <= ord(char) <= 0xDFFF for char in document):
        raise BenchFault('optical scan needs a bounded UTF-8 document')
    reader = DictReader(StringIO(document, newline=''), strict=True)
    fields = ['serial', 'rail', 'cell', 'style', 'text']
    if reader.fieldnames != fields:
        raise BenchFault('optical scan header is not recognized')
    marks = []
    serial = None
    for row in reader:
        if len(marks) >= 96 or None in row or None in row.values():
            raise BenchFault('optical scan row is malformed')
        key = identifier(row['serial'], 'scanned serial')
        if serial is None:
            serial = key
        if serial != key:
            raise BenchFault('optical scan document mixed two different cards')
        cell = row['cell']
        if not cell.isascii() or not cell.isdecimal() or len(cell) > 2:
            raise BenchFault('optical scan cell must be a short number')
        marks.append({'rail': row['rail'], 'cell': int(cell), 'style': row['style'], 'text': row['text']})
    if not marks:
        raise BenchFault('optical scan has no strokes')
    return {'serial': serial, 'impressions': marks}


def optical_copy(serial, pulls):
    from ..rules import exact

    key = identifier(serial, 'serial')
    if not isinstance(pulls, list) or not 1 <= len(pulls) <= 96:
        raise BenchFault('image requires between one and 96 marks')
    for row in pulls:
        exact(row, 'rail', 'cell', 'style', 'text')
        if type(row['cell']) is not int or not 1 <= row['cell'] <= 32:
            raise BenchFault('optical die cell is outside the plate')
        if row['rail'] not in ('face', 'review') or row['style'] not in ('letter', 'cancel'):
            raise BenchFault('optical die has an unrecognized rail or style')
        if not isinstance(row['text'], str) or any(0xD800 <= ord(char) <= 0xDFFF for char in row['text']):
            raise BenchFault('scanner needs decoded Unicode text')
    document = print_scan(key, pulls)
    scan_document(document)
    return document
