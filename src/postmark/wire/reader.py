from codecs import getincrementaldecoder

from .records import LEADER, MAX_CELL, MAX_GLYPHS, Record, TapeFault


class Reader:
    operations = (ord('I'), ord('R'), ord('Z'))

    def __init__(self):
        self.position = 0
        self.phase = 'leader'
        self.mark = None
        self.operation = None
        self.decimal = bytearray()
        self.cell = None
        self.want = 0
        self.payload_start = None
        self.text = []
        self.decoder = None
        self.records = []
        self.fault = None

    def fail(self, message):
        self.fault = TapeFault(self.position, message)
        raise self.fault

    def push(self, parcel):
        if self.fault is not None:
            raise self.fault
        if not isinstance(parcel, (bytes, bytearray, memoryview)):
            raise TypeError('parcel needs bytes')
        begin = len(self.records)
        for byte in parcel:
            self.consume(byte)
            self.position += 1
        return self.records[begin:]

    def consume(self, byte):
        if self.phase == 'leader':
            if byte != LEADER[self.position]:
                self.fail('incorrect tape leader')
            if self.position + 1 == len(LEADER):
                self.phase = 'verb'
            return
        if self.phase == 'sealed':
            self.fail('data after seal marker')
        if self.phase == 'verb':
            if byte not in self.operations:
                self.fail('unknown operation')
            self.operation = chr(byte)
            self.mark = self.position
            self.phase = 'index'
            return
        if self.phase == 'index':
            delimiter = 10 if self.operation == 'Z' else ord(',')
            if byte == delimiter:
                self.cell = self.take_decimal(MAX_CELL)
                if self.operation == 'Z':
                    self.emit(None)
                    self.phase = 'sealed'
                else:
                    self.phase = 'length'
            else:
                self.append_decimal(byte)
            return
        if self.phase == 'length':
            if byte == ord(':'):
                self.want = self.take_decimal(MAX_GLYPHS)
                self.payload_start = self.position + 1
                self.decoder = getincrementaldecoder('utf-8')('strict')
                self.text = []
                self.phase = 'glyphs'
            else:
                self.append_decimal(byte)
            return
        if self.phase == 'glyphs':
            self.glyph(byte)
            return
        if byte != 10:
            self.fail('expected terminator after the declared glyph count')
        self.emit(''.join(self.text))
        self.phase = 'verb'

    def append_decimal(self, byte):
        if not ord('0') <= byte <= ord('9') or len(self.decimal) == 2:
            self.fail('invalid decimal field')
        self.decimal.append(byte)

    def take_decimal(self, ceiling):
        if not self.decimal or self.decimal[0] == ord('0'):
            self.fail('decimal field is empty, zero or has leading zeros')
        value = int(self.decimal)
        self.decimal.clear()
        if value > ceiling:
            self.fail('decimal field is beyond the plate limit')
        return value

    def glyph(self, byte):
        try:
            part = self.decoder.decode(bytes((byte,)), final=False)
        except UnicodeError:
            self.fail('invalid UTF-8 in glyph field')
        if part:
            self.text.append(part)
            if len(self.text) == self.want:
                self.phase = 'terminator'

    def emit(self, text):
        payload = (self.payload_start, self.position) if text is not None else None
        self.records.append(Record(self.operation, self.cell, text, (self.mark, self.position + 1), payload))

    def finish(self):
        if self.fault is not None:
            raise self.fault
        if self.phase != 'sealed':
            self.fail(f'incomplete tape in {self.phase} state')
        return [row.export() for row in self.records]

    def progress(self):
        return {'bytes': self.position, 'phase': self.phase, 'records': len(self.records),
                'waiting_for_glyphs': self.want - len(self.text) if self.phase == 'glyphs' else 0}
