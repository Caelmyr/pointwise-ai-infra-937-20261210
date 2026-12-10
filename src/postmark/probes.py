from pathlib import Path
import random
from statistics import quantiles
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import tracemalloc

from .desk import ingest
from .editions.source import receive
from .ledger import Ledger
from .rules import number
from .wire import TapeFault
from .samplebook import chunks, tape


def measured(size):
    number(size, 'editions', 1, 500)
    source = tape('ordinary')
    values = []
    tracemalloc.start()
    try:
        for _ in range(size):
            before = perf_counter_ns()
            assert len(receive(chunks(source, 3))['records']) == 5
            values.append((perf_counter_ns() - before) / 1_000_000)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    p95 = values[0] if size == 1 else quantiles(values, n=20, method='inclusive')[-1]
    return {'editions': size, 'p95_ms': p95, 'bytes_per_second': size * len(source) * 1000 / sum(values),
            'peak_bytes': peak}


def replay(trials, seed):
    number(trials, 'trials', 1, 16000)
    raw = tape('ordinary')
    faults = (raw[:-1], raw.replace(b'Z4', b'Z44'), b'PP1\nI1,1:\xff\nZ1\n')
    expected = receive((raw,))
    source = random.Random(seed)
    pieces = 0
    for _ in range(trials):
        packets = [b'']
        index = 0
        while index < len(raw):
            stop = index + source.randint(1, 9)
            packets.append(raw[index:stop])
            index = stop
        pieces += len(packets) - 1
        if receive(packets) != expected:
            raise RuntimeError('different piece lengths changed the tape')
    traces = []
    for defective in faults:
        positions = []
        for width in (1, 7, len(defective)):
            try:
                receive(chunks(defective, width))
            except TapeFault as error:
                positions.append(error.position)
            else:
                raise RuntimeError('defective tape unexpectedly decoded')
        if len(set(positions)) != 1:
            raise RuntimeError('failure offset changed under replay')
        traces.append(positions[0])
    with TemporaryDirectory() as temp:
        path = Path(temp) / 'comparison.db'
        archive = Ledger(path)
        left = ingest(archive, 'test-plate', (raw,))
        right = ingest(Ledger(path), 'test-plate', chunks(raw, 1))
        assert left == right and len(archive.audit()['snapshots']) == 1
    return {'trials': trials, 'seed': seed, 'packets': pieces, 'matched': True, 'defect_offsets': traces}
