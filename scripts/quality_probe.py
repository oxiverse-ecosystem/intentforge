"""Serial GET probe. Redirect JSON lines to a private local file for analysis."""
import argparse
from datetime import datetime, timezone
import json
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

QUERIES = ('ajio jeans', 'buy boat earbuds under 2000', 'nike vs ultraboost',
           'boat vs noise', 'iphone 15', 'running shoes', 'iphone 15 vs pixel 9',
           'boat under 2000', 'myntra kurta', 'nike running shoes', 'wireless earbuds')


def redact(value):
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items() if k != 'affiliate'}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str) and value.startswith(('http:', 'https:')):
        return value.split('?')[0].split('#')[0]
    return value


def fields(value, path=''):
    if isinstance(value, dict):
        for key, child in value.items():
            name = path + '.' + key
            if re.search('shop|block|price|compar|deal|source|review', key, re.I):
                yield name, child
            else:
                yield from fields(child, name)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from fields(child, f'{path}[{i}]')


def probe(base, route, query):
    url = base.rstrip('/') + '/' + route + '?' + urlencode(dict(q=query, limit=10))
    row = dict(route=route, query=query, status=None)
    row['started'] = datetime.now(timezone.utc).isoformat()
    start = time.perf_counter()
    try:
        with urlopen(url, timeout=18) as response:
            row['status'] = response.status
            row['cache'] = response.getheader('X-Cache')
            row['market_headers'] = {k: v for k, v in response.getheaders()
                                     if re.search('country|market|geo|locale', k, re.I)}
            body = response.read()
        row['seconds'] = round(time.perf_counter() - start, 5)
        data = json.loads(body)
        results = data.get('results', [])
        links = [item.get('url') or item.get('link') or '' for item in results]
        row.update(keys=list(data), count=len(results), links=links,
                   warnings=data.get('warnings'),
                   market={k: v for k, v in data.items() if re.search('country|geo|market|locale|region', k, re.I)},
                   domains=[urlsplit(link).hostname for link in links],
                   fields=dict(fields(data)), titles=[r.get('title') for r in results],
                   shape={k: len(v) for k, v in data.items() if isinstance(v, list)})
    except (OSError, ValueError, AttributeError, TypeError) as error:
        if isinstance(error, HTTPError):
            row['status'] = error.code
        row['error'] = str(error)
    row.setdefault('seconds', round(time.perf_counter() - start, 5))
    row['ended'] = datetime.now(timezone.utc).isoformat()
    return row


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://localhost:4001')
    parser.add_argument('--fresh', action='store_true', help='Use distinct natural modifiers per route')
    parser.add_argument('--suffixes', nargs=3, default=('online india', 'india 2027', 'online deals india'))
    args = parser.parse_args()
    for route in ('search/fast', 'search', 'shopping'):
        for query in QUERIES[:11 if route == 'shopping' else 7]:
            if args.fresh:
                query += ' ' + args.suffixes[('search/fast', 'search', 'shopping').index(route)]
            print(json.dumps(redact(probe(args.base_url, route, query))), flush=True)
