from ..rules import BenchFault, exact, identifier


def handoff(body):
    exact(body, 'ticket', 'scan', 'recipient', 'purpose')
    intended = body['purpose']
    if intended not in ('exchange', 'review'):
        raise BenchFault('recipient counter must be exchange or review')
    return {**{key: identifier(body[key], key) for key in ('ticket', 'scan', 'recipient')}, 'purpose': intended}


def check_envelope(value):
    import re

    exact(value, 'ticket', 'job', 'serial', 'request', 'kind', 'face', 'edition_digest', 'digest')
    for key in ('ticket', 'job', 'serial'):
        identifier(value[key], key)
    request = handoff(value['request'])
    if request['ticket'] != value['ticket'] or request['purpose'] != value['kind']:
        raise BenchFault('receipt heading disagrees with the request')
    for key in ('edition_digest', 'digest'):
        if not isinstance(value[key], str) or not re.fullmatch('[a-f0-9]{64}', value[key]):
            raise BenchFault('receipt envelope requires hexadecimal seals')
    if not isinstance(value['face'], list) or not 1 <= len(value['face']) <= 96:
        raise BenchFault('receipt requires a bounded list of impressions')
    for mark in value['face']:
        exact(mark, 'rail', 'cell', 'style', 'text')
    return value
