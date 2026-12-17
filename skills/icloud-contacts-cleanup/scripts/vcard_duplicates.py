#!/usr/bin/env python3
"""Audit local Mac Contacts vCard 3.0 exports; emit selected review copies only."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import sys


FIELDS = {b'TEL', b'EMAIL', b'ADR', b'URL', b'IMPP',
          b'X-SOCIALPROFILE', b'X-ABRELATEDNAMES'}
GROUP_METADATA = {b'X-ABLABEL', b'X-ABADR'}


@dataclass
class Line:
    raw: bytes
    logical: bytes


def logical_lines(data):
    """Unfold for comparison while retaining every original physical byte."""
    lines = []
    for raw in data.splitlines(keepends=True):
        content = raw.rstrip(b'\r\n')
        if content.startswith((b' ', b'\t')):
            if not lines:
                raise ValueError('Orphan vCard continuation line')
            lines[-1].raw += raw
            lines[-1].logical += content[1:]
        else:
            lines.append(Line(raw, content))
    return lines


def property_parts(line):
    key, colon, value = line.logical.partition(b':')
    if not colon:
        raise ValueError('Malformed vCard property (missing colon)')
    head = key.split(b';', 1)[0]
    if b'.' in head:
        group, _ = head.split(b'.', 1)
        ungrouped = key[len(group) + 1:]
    else:
        group, ungrouped = b'', key
    base = ungrouped.split(b';', 1)[0].upper()
    if b'ENCODING=QUOTED-PRINTABLE' in key.upper():
        raise ValueError('Quoted-printable vCards are unsupported; export UTF-8 vCard 3.0')
    return group, ungrouped, base, value


def read_cards(path):
    data = Path(path).read_bytes()
    try:
        data.decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError('Only UTF-8 vCards are supported') from None
    cards, current = [], None
    for line in logical_lines(data):
        if line.logical.upper() == b'BEGIN:VCARD':
            if current is not None:
                raise ValueError('Nested vCards are unsupported')
            current = [line]
        elif line.logical.upper() == b'END:VCARD':
            if current is None:
                raise ValueError('Unexpected END:VCARD')
            current.append(line)
            versions = [property_parts(p)[3] for p in current
                        if property_parts(p)[2] == b'VERSION']
            names = [property_parts(p)[3] for p in current
                     if property_parts(p)[2] == b'FN']
            if versions != [b'3.0']:
                raise ValueError('Only vCard 3.0 is supported')
            if len(names) != 1:
                raise ValueError('Each card must have exactly one FN property')
            cards.append(current)
            current = None
        elif current is not None:
            if line.logical:
                property_parts(line)
            else:
                raise ValueError('Blank property inside a vCard')
            current.append(line)
        elif line.logical.strip():
            raise ValueError('Unexpected content outside vCards')
    if current is not None or not cards:
        raise ValueError('Incomplete or empty vCard file')
    return cards


def card_name(card):
    value = next(property_parts(p)[3] for p in card
                 if property_parts(p)[2] == b'FN')
    text, result, index = value.decode('utf-8'), [], 0
    while index < len(text):
        char = text[index]
        if char == '\\' and index + 1 < len(text):
            following = text[index + 1]
            if following in 'nN,;\\':
                result.append('\n' if following in 'nN' else following)
                index += 2
                continue
        result.append(char)
        index += 1
    return ''.join(result)


def duplicate_indices(card):
    """Return only complete exact duplicates, never normalized-value matches."""
    groups = defaultdict(list)
    remove, seen = set(), set()
    for index, line in enumerate(card):
        group, key, base, value = property_parts(line)
        if group:
            groups[group].append((index, key, base, value))
        elif base in FIELDS:
            signature = (key, value)
            if signature in seen:
                remove.add(index)
            else:
                seen.add(signature)
    seen_groups = set()
    for items in groups.values():
        bases = {base for _, _, base, _ in items}
        if not (bases & FIELDS) or not bases <= FIELDS | GROUP_METADATA:
            continue
        signature = tuple(sorted((key, value) for _, key, _, value in items))
        if signature in seen_groups:
            remove.update(index for index, _, _, _ in items)
        else:
            seen_groups.add(signature)
    return remove


def report(card):
    remove = duplicate_indices(card)
    fields = Counter(property_parts(card[i])[2].decode('ascii')
                     for i in remove if property_parts(card[i])[2] in FIELDS)
    return {'name': card_name(card), 'duplicate_fields': dict(sorted(fields.items())),
            'removable_property_lines': len(remove)}


def clean_selected(cards, names):
    if len(names) != len(set(names)):
        raise ValueError('Repeated --name selection')
    for name in names:
        count = sum(card_name(card) == name for card in cards)
        if count != 1:
            raise ValueError('Each selected FN must match exactly one card; found %d' % count)
    selected = [card for card in cards if card_name(card) in names]
    output = bytearray()
    for card in selected:
        remove = duplicate_indices(card)
        raw = b''.join(line.raw for i, line in enumerate(card) if i not in remove)
        output.extend(raw)
        if not raw.endswith((b'\r', b'\n')):
            output.extend(b'\r\n')
    return bytes(output), [report(card) for card in selected]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    audit = sub.add_parser('audit', help='Read-only exact-field audit; no phone values printed')
    audit.add_argument('input', type=Path)
    clean = sub.add_parser('clean', help='Generate selected review cards; never writes to Contacts')
    clean.add_argument('input', type=Path)
    clean.add_argument('--name', action='append', required=True, help='Exact decoded FN; repeatable')
    clean.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        cards = read_cards(args.input)
        if args.command == 'audit':
            affected = [report(card) for card in cards if duplicate_indices(card)]
            result = {'cards': len(cards), 'cards_with_exact_duplicates': len(affected),
                      'affected_cards': affected}
        else:
            data, reports = clean_selected(cards, args.name)
            # Exclusive creation also refuses symlinks and the source path.
            with args.output.open('xb') as handle:
                handle.write(data)
            result = {'review_cards': len(reports), 'output': str(args.output),
                      'selected_cards': reports, 'live_contacts_modified': False}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as error:
        print('Error: %s' % error, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
