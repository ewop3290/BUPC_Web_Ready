"""Tournament rules. Pure Python; no UI or database dependencies."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math
import random
import time
import uuid

DEFAULTS = {
    'stack_size': 10000, 'price': 10.0, 'ask_eboard': True,
    'levels': [
        {'small': s, 'big': b, 'ante': a, 'minutes': 15}
        for s, b, a in [(25,50,0),(50,100,0),(75,150,0),(100,200,200),
                        (150,300,300),(200,400,400),(300,600,600),(400,800,800),
                        (500,1000,1000),(1000,2000,2000)]
    ],
}


def integer(value, label, minimum=0):
    try:
        n = float(value)
        if not math.isfinite(n) or not n.is_integer() or not minimum <= n <= 10**9:
            raise ValueError
        return int(n)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f'{label}: enter a whole number between {minimum} and 1,000,000,000.')


def cents(value):
    try:
        n = Decimal(str(value))
        if not n.is_finite() or not 0 <= n <= 10000000:
            raise ValueError
        return int((n * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    except (ValueError, InvalidOperation):
        raise ValueError('Enter a valid nonnegative dollar amount.')


def settings(stack_size, price, ask_eboard, levels):
    result = {'stack_size': integer(stack_size, 'Stack', 1),
              'price': cents(price)/100, 'ask_eboard': bool(ask_eboard), 'levels': []}
    if not levels:
        raise ValueError('Add at least one blind level.')
    for row in levels:
        level = {k: integer(row[k], k, 1 if k in ('big','minutes') else 0)
                 for k in ('small','big','ante','minutes')}
        if level['small'] > level['big']:
            raise ValueError('Small blind cannot exceed big blind.')
        result['levels'].append(level)
    return result


def new_tournament(name, config):
    name = name.strip()
    if not name:
        raise ValueError('Enter a tournament name.')
    return {'id': uuid.uuid4().hex, 'name': name, 'config': deepcopy(config),
            'players': [], 'seats': None, 'registration_open': True,
            'clock': {'elapsed': 0.0, 'started_at': None}, 'revision': 0}


def register(t, name, amount, eboard=False, roster=()):
    if not t['registration_open']:
        raise ValueError('Registration is closed. Reopen it in Registration controls.')
    name = ' '.join(name.split())
    if not name:
        raise ValueError('Enter the player name.')
    charge = cents(amount)
    eboard = bool(eboard) or on_roster(name, roster)
    player = next((p for p in t['players'] if p['name'].casefold() == name.casefold()), None)
    if player:
        player['entries'] += 1
        player['spent_cents'] += charge
        player['active'] = True
        player['eboard'] = player.get('eboard', False) or bool(eboard)
    else:
        t['players'].append({'id': uuid.uuid4().hex, 'name': name, 'entries': 1,
                             'spent_cents': charge, 'active': True, 'eboard': bool(eboard)})


def edit_player(t, pid, name, entries, price, active, eboard):
    p = next(p for p in t['players'] if p['id'] == pid)
    name = ' '.join(name.split())
    if not name:
        raise ValueError('Enter a name.')
    if any(q['id'] != pid and q['name'].casefold() == name.casefold() for q in t['players']):
        raise ValueError('Another player already has that name.')
    count = integer(entries, 'Entries', 1)
    per_entry = cents(price)
    # Preserve exact mixed-price totals if only name/status is edited.
    old_average = cents(Decimal(p['spent_cents']) / 100 / p['entries'])
    if count != p['entries'] or per_entry != old_average:
        p['spent_cents'] = per_entry * count
    p.update(name=name, entries=count, active=bool(active), eboard=bool(eboard))


def name_key(name):
    """Match names the way the points website does: ignore spaces and case."""
    return ''.join(str(name).split()).casefold()


def apply_knockouts(t, eliminated_names):
    """Uncheck Remaining for players knocked out on the points website.

    eliminated_names is the full results list of the linked points-site
    tournament (a name can appear more than once). Each knockout is applied
    only once, so a player who rebuys at the kiosk stays checked until they
    are knocked out again. If a knockout is deleted on the points website,
    the player is checked again. Returns (unchecked, rechecked, unmatched).
    """
    counts = {}
    for name in eliminated_names:
        key = name_key(name)
        if key:
            counts[key] = counts.get(key, 0) + 1
    unchecked, rechecked = [], []
    for p in t['players']:
        seen = counts.get(name_key(p['name']), 0)
        done = p.get('ko_synced', 0)
        if seen > done and p['active']:
            p['active'] = False
            unchecked.append(p['name'])
        elif seen < done and not p['active']:
            p['active'] = True
            rechecked.append(p['name'])
        if seen:
            p['ko_synced'] = seen
        else:
            p.pop('ko_synced', None)
    known = {name_key(p['name']) for p in t['players']}
    unmatched = sorted({' '.join(n.split()) for n in eliminated_names
                        if name_key(n) and name_key(n) not in known}, key=str.casefold)
    return unchecked, rechecked, unmatched


def knockouts_pending(t, eliminated_names):
    """True when apply_knockouts would change anything (avoids empty writes)."""
    trial = deepcopy(t)
    unchecked, rechecked, _ = apply_knockouts(trial, eliminated_names)
    return bool(unchecked or rechecked) or trial['players'] != t['players']


def totals(t):
    players = t['players']
    entries = sum(p['entries'] for p in players)
    remaining = sum(p['active'] for p in players)
    chips = entries * t['config']['stack_size']
    return {'players': len(players), 'entries': entries, 'rebuys': entries-len(players),
            'remaining': remaining, 'chips': chips,
            'average': chips/remaining if remaining else 0,
            'pool': sum(p['spent_cents'] for p in players)/100}


def clean_roster(text):
    """One name per line (commas also work). Duplicates and blanks are dropped."""
    names, seen = [], set()
    for raw in str(text).replace(',', '\n').splitlines():
        name = ' '.join(raw.split())
        if name and name_key(name) not in seen:
            seen.add(name_key(name))
            names.append(name)
    return names


def on_roster(name, roster):
    return name_key(name) in {name_key(n) for n in roster or ()}


def mark_roster(t, roster):
    """Mark players already registered in t who are on the E-Board list."""
    marked = []
    for p in t['players']:
        if on_roster(p['name'], roster) and not p.get('eboard'):
            p['eboard'] = True
            marked.append(p['name'])
    return marked


EBOARD_SEATS = (1, 5)  # seat numbers for two E-Board members at a table


def deal_tables(ids, eboard_ids, capacity, rng):
    """Split players into balanced tables, spreading E-Board members evenly.

    Table sizes differ by at most one. E-Board members are dealt one per table
    in turn (so 2 per table when there are enough of them), the remaining
    seats are filled randomly, and seat order and table order are shuffled.
    An E-Board member always sits in seat 1; at a table with two or more,
    a second random one sits in seat 5.
    """
    count = math.ceil(len(ids) / capacity)
    board = [pid for pid in ids if pid in eboard_ids]
    others = [pid for pid in ids if pid not in eboard_ids]
    rng.shuffle(board)
    rng.shuffle(others)
    split = lambda n: [n // count + (1 if i < n % count else 0) for i in range(count)]
    # Larger E-Board shares go to larger tables, so no table overflows.
    sizes, shares = split(len(ids)), split(len(board))
    tables = []
    for size, share in zip(sizes, shares):
        members = [board.pop() for _ in range(share)]
        table = members + [others.pop() for _ in range(size - share)]
        rng.shuffle(table)
        if share == 1:
            # A lone E-Board member takes seat 1.
            table = members + [pid for pid in table if pid not in members]
        elif share >= 2:
            # Two random E-Board members take seat 1 and seat 5
            # (the last seat when the table has fewer than 5).
            first, second = rng.sample(members, 2)
            rest = [pid for pid in table if pid not in (first, second)]
            last = min(EBOARD_SEATS[1], size) - 1
            table = [first] + rest[:last - 1] + [second] + rest[last - 1:]
        tables.append(table)
    rng.shuffle(tables)
    return tables


def randomize_seats(t, capacity=8, replace=False, rng=None, include_eboard=False, selected_ids=None):
    if capacity not in (7, 8, 9):
        raise ValueError('Choose 7, 8 or 9 seats.')
    if t['seats'] is not None and not replace:
        raise ValueError('Confirm replacement of the existing seating chart.')
    active = {p['id']: p for p in t['players'] if p['active']}
    if selected_ids is None:
        ids = [pid for pid, p in active.items() if include_eboard or not p.get('eboard', False)]
    else:
        ids = list(selected_ids)
        if len(ids) != len(set(ids)) or any(pid not in active for pid in ids):
            raise ValueError('The player list changed. Refresh and select active players again.')
    if not ids:
        raise ValueError('Select at least one active player for the seating draw.')
    t['seats'] = {'tables': deal_tables(ids, {pid for pid in ids if active[pid].get('eboard')},
                                        capacity, rng or random.SystemRandom()),
                  'created_at': time.time(), 'capacity': capacity,
                  'include_eboard': bool(include_eboard), 'selected_ids': list(ids),
                  'excluded_ids': [pid for pid in active if pid not in ids]}


def elapsed(t, now=None):
    now = time.time() if now is None else now
    clock = t['clock']
    return clock['elapsed'] + (max(0, now-clock['started_at']) if clock['started_at'] is not None else 0)


def clock_view(t, now=None):
    durations = [l['minutes']*60 for l in t['config']['levels']]
    seconds = elapsed(t, now)
    for i, duration in enumerate(durations):
        if seconds < duration:
            return {'index': i, 'remaining': math.ceil(duration-seconds),
                    'duration': duration, 'finished': False,
                    'running': t['clock']['started_at'] is not None}
        seconds -= duration
    return {'index': len(durations)-1, 'remaining': 0, 'duration': durations[-1],
            'finished': True, 'running': False}


def clock_command(t, action, now=None):
    now = time.time() if now is None else now
    clock = t['clock']
    view = clock_view(t, now)
    if action == 'pause':
        clock['elapsed'] = min(elapsed(t, now), sum(l['minutes']*60 for l in t['config']['levels']))
        clock['started_at'] = None
    elif action == 'start':
        if not view['finished'] and clock['started_at'] is None:
            clock['started_at'] = now
    elif action in ('next', 'previous', 'restart'):
        index = view['index']
        if action == 'next': index = min(index+1, len(t['config']['levels']))
        if action == 'previous': index = max(index-1, 0)
        clock['elapsed'] = sum(l['minutes']*60 for l in t['config']['levels'][:index])
        clock['started_at'] = now if view['running'] else None
    else:
        raise ValueError('Unknown clock action.')


def save_player_table(t, rows, removed_ids=None):
    """Validate every row before replacing the saved player list."""
    removed_ids = set(removed_ids or [])
    players = [deepcopy(p) for p in t['players'] if p['id'] not in removed_ids]
    names = set()
    for player in players:
        row = rows[player['id']]
        name = ' '.join(str(row.get('Name') or '').split())
        if not name:
            raise ValueError('Every player needs a name.')
        if name.casefold() in names:
            raise ValueError(f'Duplicate player name: {name}')
        names.add(name.casefold())
        entries = integer(row['Entries'], 'Entries', 1)
        rebuys = integer(row['Rebuys'], 'Rebuys', 0)
        old_entries = player['entries']
        if entries != old_entries and rebuys == old_entries - 1:
            rebuys = entries - 1
        elif rebuys != old_entries - 1 and entries == old_entries:
            entries = integer(rebuys + 1, 'Entries', 1)
        if entries != rebuys + 1:
            raise ValueError(f'{name}: Entries must equal Rebuys + 1.')
        paid = cents(row['Paid ($)'])
        if not isinstance(row['Remaining'], bool) or not isinstance(row['E-Board'], bool):
            raise ValueError('Remaining and E-Board must be checked or unchecked.')
        player.update(name=name, entries=entries, spent_cents=paid,
                      active=row['Remaining'], eboard=row['E-Board'])
    t['players'] = players

    # Remove deleted records from the draw without shuffling other players.
    if removed_ids and t['seats']:
        seats = t['seats']
        seats['tables'] = [[pid for pid in table if pid not in removed_ids]
                           for table in seats['tables']]
        for field in ('selected_ids', 'excluded_ids'):
            seats[field] = [pid for pid in seats.get(field, []) if pid not in removed_ids]
        if not any(seats['tables']):
            t['seats'] = None


def update_entry_count(row, entries, default_price):
    """Adjust a draft's counts and paid amount by the change in entries."""
    updated = dict(row)
    entries = integer(entries, 'Entries', 1)
    difference = entries - row['Entries']
    paid = cents(row['Paid ($)']) + difference * cents(default_price)
    updated.update(Entries=entries, Rebuys=entries-1)
    updated['Paid ($)'] = max(0, paid) / 100
    return updated
