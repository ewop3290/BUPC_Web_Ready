"""Python screen layouts with a small browser timer for smooth local ticking."""
import base64
from html import escape
from pathlib import Path
import uuid
import streamlit as st
import streamlit.components.v2 as components
from engine import clock_view, totals, elapsed
from sounds import alert_wav

ROOT = Path(__file__).resolve().parent
clock_browser = components.component('bupc_clock_tick', js=(ROOT/'clock_browser.js').read_text())
busy_browser = components.component('bupc_busy_guard', js=(ROOT/'busy_browser.js').read_text())


def busy_guard(key, labels):
    busy_browser(key=key, data={'labels': labels, 'render': uuid.uuid4().hex}, height=28)

CSS = '''
<style>
.block-container {max-width:1500px;padding-top:2rem;}
.board {background:#05080d;border:1px solid #655e34;border-radius:20px;
 padding:28px;color:#f5f7fb;font-family:Arial,sans-serif;}
.board h1 {text-align:center;font-size:clamp(26px,3vw,48px);margin:0 0 22px;}
.board-grid {display:grid;grid-template-columns:1fr 1.5fr 1fr;align-items:center;gap:25px;}
.stat {padding:18px 0;border-top:1px solid #4c482c;}
.label {color:#44b9ed;font-size:clamp(15px,1.5vw,22px);font-weight:600;}
.value {font-size:clamp(24px,3vw,46px);font-weight:700;margin-top:5px;}
.sub {color:#9eabbc;font-size:16px;margin-top:7px;}
.board-footer {text-align:center;color:#cfc58d;border-top:1px solid #4c482c;
 padding-top:18px;margin-top:20px;font-size:17px;}
.timer-ring {width:100%;max-width:440px;aspect-ratio:1;margin:auto;padding:10px;
 box-sizing:border-box;border-radius:50%;background:conic-gradient(#dbca6c var(--progress),#26313c 0);}
.timer-inner {height:100%;border-radius:50%;background:#080d14;display:flex;
 flex-direction:column;justify-content:center;align-items:center;gap:12px;}
.timer-level {font-size:clamp(20px,2.6vw,32px);font-weight:600;}
.timer-digits {font-size:clamp(52px,6.3vw,92px);font-weight:800;line-height:1.2;
 font-variant-numeric:tabular-nums;letter-spacing:-2px;}
.timer-status {font-size:clamp(11px,1.2vw,17px);letter-spacing:2px;color:#dbca6c;}
.current-blinds {text-align:center;margin:22px 0 4px;}
.current-blinds .blind-amount {font-size:clamp(38px,4.4vw,64px);font-weight:800;color:#fff;line-height:1.2;}
.current-blinds .ante-amount {font-size:clamp(20px,2vw,30px);color:#dbca6c;margin-top:8px;}
.seat-card {background:#111b28;border:1px solid #354456;border-radius:14px;padding:20px;margin-bottom:16px;}
.seat-card h3 {color:#dbca6c;margin-top:0;}
.seat-row {display:flex;gap:14px;padding:10px 0;border-bottom:1px solid #24303f;}
.seat-number {color:#48b9ed;width:30px;}
@media(max-width:800px){.board-grid{grid-template-columns:1fr 1fr;gap:10px;}
.clock-column{grid-column:1 / -1;grid-row:1;}.board{padding:18px;}.value{font-size:27px;}}
</style>
'''


def mmss(seconds):
    return f'{seconds//60:02d}:{seconds%60:02d}'


def clock_face(view):
    """HTML text avoids inline-SVG sanitization and stays visible on reruns."""
    degrees = 360 * view['remaining'] / view['duration']
    status = 'STRUCTURE COMPLETE' if view['finished'] else ('RUNNING' if view['running'] else 'PAUSED')
    return (
        f'<div class="timer-ring" style="--progress:{degrees:.2f}deg">'
        '<div class="timer-inner">'
        f'<div class="timer-level">LEVEL {view["index"]+1}</div>'
        f'<div class="timer-digits">{mmss(view["remaining"])}</div>'
        f'<div class="timer-status">{status}</div>'
        '</div></div>'
    )


def stat(label, value, sub=''):
    return f'<div class="stat"><div class="label">{escape(label)}</div><div class="value">{escape(str(value))}</div><div class="sub">{escape(sub)}</div></div>'


def render_clock(t, view=None, sound_enabled=False, audio_event=None, screen_id='preview'):
    v = view or clock_view(t)
    stats = totals(t)
    level = t['config']['levels'][v['index']]
    next_level = t['config']['levels'][v['index']+1] if v['index']+1 < len(t['config']['levels']) else None
    next_text = f"{next_level['small']:,} / {next_level['big']:,}" if next_level else 'Final level'
    next_ante = f"Ante {next_level['ante']:,} · {next_level['minutes']} min" if next_level else 'No automatic restart'
    avg = f"{stats['average']:,.0f}" if stats['remaining'] else '—'
    bb = f"{stats['average']/level['big']:.1f} BB" if stats['remaining'] else 'No active players'
    left = stat('Players remaining', f"{stats['remaining']} / {stats['players']}")
    left += stat('Entries / Rebuys', f"{stats['entries']} / {stats['rebuys']}")
    left += stat('Total chips', f"{stats['chips']:,}")
    right = stat('Average stack', avg, bb)
    right += stat('Next level', next_text, next_ante)
    right += stat('Level duration', f"{level['minutes']} min")
    blinds = (
        '<div class="current-blinds"><div class="label">SMALL BLIND / BIG BLIND</div>'
        f'<div class="blind-amount">{level["small"]:,} / {level["big"]:,}</div>'
        f'<div class="ante-amount">ANTE {level["ante"]:,}</div></div>'
    )
    board = (
        f'<div class="board" id="bupc-clock"><h1>{escape(t["name"])}</h1>'
        f'<div class="board-grid"><div>{left}</div>'
        f'<div class="clock-column">{clock_face(v)}{blinds}</div>'
        f'<div>{right}</div></div>'
        '<div class="board-footer">'
        f'Current level {level["minutes"]} minutes · {len(t["config"]["levels"])} levels'
        '</div></div>'
    )
    st.markdown(CSS + board, unsafe_allow_html=True)
    clock_browser(key='clock_browser', data={
        'screen': screen_id, 'tournament': t['id'],
        'elapsed': elapsed(t), 'running': t['clock']['started_at'] is not None,
        'levels': t['config']['levels'], 'average': stats['average'],
        'remainingPlayers': stats['remaining'], 'sound': sound_enabled,
        'testEvent': audio_event,
        'audio': base64.b64encode(alert_wav('browser')).decode('ascii') if sound_enabled else '',
    }, height=32)


def render_seats(t):
    if not t['seats']:
        st.info('No seating chart yet. Register players, then choose Randomize seats.')
        return
    players = {p['id']:p for p in t['players']}
    columns = st.columns(min(3, len(t['seats']['tables'])))
    for i, table in enumerate(t['seats']['tables']):
        rows = ''.join(f'<div class="seat-row"><span class="seat-number">{seat}</span><span>{escape(players[pid]["name"])}{ " · OUT" if not players[pid]["active"] else ""}</span></div>'
                       for seat, pid in enumerate(table, 1))
        with columns[i % len(columns)]:
            st.html(CSS + f'<div class="seat-card"><h3>Table {i+1} · {len(table)} seats</h3>{rows}</div>')
    seated = {pid for table in t['seats']['tables'] for pid in table}
    excluded = set(t['seats'].get('excluded_ids', []))
    skipped = [p['name'] for p in t['players'] if p['id'] in excluded]
    if skipped:
        st.caption('Excluded from this draw: ' + ', '.join(skipped))
    late = [p['name'] for p in t['players'] if p['id'] not in seated and p['id'] not in excluded and p['active']]
    if late:
        st.caption('Joined after seating / unassigned: ' + ', '.join(late))
