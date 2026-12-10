from ..inkroom import image
from ..printshop import job
from ..rules import BenchFault, identifier, keyed
from .contracts import observation_at, sample


def die_key(row):
    return row['rail'], row['cell'], row['style']


def compare_faces(reference, report):
    expected = {die_key(row): row for row in reference}
    observed = {die_key(row): row for row in report}
    output = []
    for key in sorted(set(expected) | set(observed)):
        wanted = expected.get(key)
        found = observed.get(key)
        if wanted != found:
            reason = 'missing' if found is None else 'unexpected' if wanted is None else 'different-text'
            output.append({'rail': key[0], 'cell': key[1], 'style': key[2], 'reason': reason,
                           'expected': wanted['text'] if wanted else None, 'found': found['text'] if found else None})
    return output


def append_scan(state, name, body, acceptance):
    produced = image(state, name)
    observed = sample(body)
    tag = observed['scan']
    history = state.setdefault('inspections', {})
    earlier = history.get(tag)
    if earlier is not None:
        if earlier['observed'] != observed or earlier['job'] != name:
            raise BenchFault('scan identifier already records a different impression', 409)
        return earlier
    if observed['serial'] != produced['serial']:
        raise BenchFault('readhead is scanning a different physical card', 409)
    mismatches = acceptance(observed)
    record = {'scan': tag, 'job': name, 'image_digest': produced['image_digest'], 'observed': observed,
              'accepted': not mismatches, 'mismatches': mismatches}
    history[tag] = record
    return record


def inspect(state, name, body):
    expected = job(state, name)

    def compare(report):
        ordinary = [row for row in expected['impressions'] if row['rail'] == 'face' and row['style'] == 'letter']
        return compare_faces(ordinary, report['impressions'])

    return append_scan(state, name, body, compare)


def scan_view(state, name):
    return keyed(state, 'inspections', name)


def attempts(state, name):
    image(state, identifier(name, 'job'))
    return [row for _, row in sorted(state.get('inspections', {}).items()) if row['job'] == name]


def findings_sheet(state, name):
    from .contracts import findings

    scan = scan_view(state, name)
    return {'scan': name, 'job': scan['job'], 'accepted': scan['accepted'],
            'mismatches': len(scan['mismatches']), 'findings': findings(scan['mismatches'])}


def compare_attempts(state, first, second):
    from .contracts import scan_locations

    before = scan_view(state, first)
    after = scan_view(state, second)
    if before['job'] != after['job'] or before['image_digest'] != after['image_digest']:
        raise BenchFault('comparison requires two scans of the same physical print', 409)
    prior = scan_locations(before)
    latest = scan_locations(after)
    changes = []
    for loc in sorted(prior.keys() | latest.keys()):
        left = prior.get(loc)
        right = latest.get(loc)
        if left != right:
            changes.append({'rail': loc[0], 'cell': loc[1], 'style': loc[2], 'before': left, 'after': right})
    return {'job': before['job'], 'first': first, 'second': second, 'changes': changes,
            'first_accepted': before['accepted'], 'second_accepted': after['accepted']}


def operator_log(state, who):
    user = identifier(who, 'operator')
    working = []
    for name, record in sorted(state.get('inspections', {}).items()):
        if record['observed']['operator'] != user:
            continue
        working.append({'scan': name, 'job': record['job'], 'accepted': record['accepted'],
                        'serial': record['observed']['serial'], 'mismatches': len(record['mismatches'])})
    return {'operator': user, 'attempts': working, 'accepted': sum(row['accepted'] for row in working)}


def readiness(state, name):
    printed = image(state, name)
    outcomes = []
    grades = {'missing': 0, 'unexpected': 0, 'different-text': 0}
    for row in attempts(state, name):
        same_print = row['image_digest'] == printed['image_digest']
        if same_print:
            for issue in row['mismatches']:
                grades[issue['reason']] += 1
        outcomes.append({'scan': row['scan'], 'operator': row['observed']['operator'], 'same_print': same_print,
                         'eligible': same_print and row['accepted']})
    return {'job': name, 'image_digest': printed['image_digest'], 'checks': outcomes,
            'problem_counts': grades, 'verified': any(row['eligible'] for row in outcomes)}


def issues_at(state, name, cell):
    if not isinstance(cell, str) or not cell.isascii() or not cell.isdecimal() or not 1 <= len(cell) <= 2:
        raise BenchFault('scan location requires a two-digit cell number')
    target = int(cell)
    if not 1 <= target <= 32:
        raise BenchFault('scan cell is outside the plate')
    reports = [observation_at(row, target) for row in attempts(state, name)]
    return {'job': name, 'cell': target, 'observations': reports,
            'issues': [item for report in reports for item in report['findings']]}


def scan_index(state, name):
    printout = image(state, name)
    relevant = [row for row in state.get('inspections', {}).values()
                if row['job'] == name and row['image_digest'] == printout['image_digest']]
    # The archive is serialized by key; the scan names need not represent time.
    return {'job': name, 'scans_by_name': [row['scan'] for row in sorted(relevant, key=lambda row: row['scan'])],
            'review_needed': bool(relevant) and not any(row['accepted'] for row in relevant)}
