"""Run with: python -m streamlit run app.py"""
import hmac
import json
import os
import uuid
import streamlit as st
import engine
import points_sync
import storage
from display import render_clock, render_seats
from sounds import alert_wav, level_advanced, voice_warning

st.set_page_config(page_title='BUPC Tournament Kiosk', page_icon='♠', layout='wide')
st.set_option('client.toolbarMode', 'minimal')
# Hide Streamlit's developer toolbar while keeping the sidebar toggle available.
st.markdown('''<style>
[data-testid="stAppDeployButton"],
[data-testid="stStatusWidget"], #MainMenu {display:none !important;}
</style>''', unsafe_allow_html=True)


# One online password grants E-Board access to all controls.
access_password = os.environ.get('BUPC_ACCESS_PASSWORD')
if access_password and not st.session_state.get('access_granted'):
    st.title('BUPC Kiosk')
    with st.form('access_login'):
        password = st.text_input('Kiosk access password', type='password')
        enter = st.form_submit_button('Open kiosk')
    if enter:
        if hmac.compare_digest(password.encode(), access_password.encode()):
            st.session_state.access_granted = True
            st.rerun()
        else:
            st.error('Incorrect password.')
    st.stop()

if access_password:
    st.session_state.admin = True


def apply(t, operation, check_revision=False):
    try:
        storage.mutate(t['id'], operation, t['revision'] if check_revision else None)
        st.rerun()
    except ValueError as error:
        st.error(str(error))


def admin_password():
    """Admin password from the environment or .streamlit/secrets.toml (no default)."""
    value = os.environ.get('BUPC_ADMIN_PASSWORD')
    if not value:
        try:
            value = st.secrets.get('BUPC_ADMIN_PASSWORD')
        except Exception:
            value = None
    return str(value) if value and 'CHANGE_ME' not in str(value) else None


def admin_login():
    if st.session_state.get('admin'):
        return True
    expected = admin_password()
    if not expected:
        st.warning('Admin controls are locked. Set BUPC_ADMIN_PASSWORD in '
                   '.streamlit/secrets.toml or as an environment variable, then restart the kiosk.')
        return False
    with st.form('admin_login'):
        pin = st.text_input('Admin password', type='password')
        submitted = st.form_submit_button('Unlock admin controls')
    if submitted:
        if hmac.compare_digest(pin.encode(), expected.encode()):
            st.session_state.admin = True
            st.rerun()
        else:
            st.error('Incorrect password.')
    return False


def control_clock(tid, action):
    """Update storage before redrawing; do not interrupt rendering with st.rerun."""
    if not st.session_state.get('admin'):
        return
    try:
        storage.mutate(tid, lambda current: engine.clock_command(current, action))
    except ValueError as error:
        st.session_state.clock_error = str(error)


def request_sound_test():
    st.session_state.sound_test_requested = True


def set_sound_screen(screen):
    """A newly opened clock starts silently at the current level."""
    if st.session_state.get('sound_screen') != screen:
        for key in ('clock_last_marker', 'clock_audio_event', 'sound_test_requested'):
            st.session_state.pop(key, None)
        st.session_state.sound_screen = screen


@st.fragment(run_every='1s')
def live_clock(allow_controls=False):
    t = storage.current()
    if not t:
        st.info('Start a tournament from Setup.')
        return

    view = engine.clock_view(t)
    marker = (t['id'], view['index'])
    previous = st.session_state.get('clock_last_marker')
    advanced = level_advanced(previous, *marker)
    if previous is None or previous[0] != t['id']:
        st.session_state.pop('clock_audio_event', None)
    st.session_state.clock_last_marker = marker

    render_clock(t, view)
    if allow_controls:
        columns = st.columns(5)
        for col, label, action in zip(
            columns,
            ['▶ Start / Resume', 'Ⅱ Pause', '← Previous level', 'Next level →', 'Restart level'],
            ['start', 'pause', 'previous', 'next', 'restart'],
        ):
            col.button(label, key='clock_'+action, width='stretch',
                       on_click=control_clock, args=(t['id'], action))
    if 'clock_error' in st.session_state:
        st.error(st.session_state.pop('clock_error'))

    enabled = st.checkbox('Enable level-up sound on this screen', value=True, key='clock_sound_enabled')
    st.button('Test sound', on_click=request_sound_test, disabled=not enabled, key='clock_sound_test')
    test_requested = st.session_state.pop('sound_test_requested', False)
    if enabled and (advanced or test_requested):
        st.session_state.clock_audio_event = uuid.uuid4().hex
    if enabled and st.session_state.get('clock_audio_event'):
        # Keep the same media source between ticks; only a new event changes it.
        st.audio(alert_wav(st.session_state.clock_audio_event), format='audio/wav', autoplay=True)
        if voice_warning():
            st.warning(voice_warning())
    else:
        st.empty()


@st.fragment(run_every='3s')
def live_seats():
    t = storage.current()
    if t: render_seats(t)


def setup(t):
    st.title('Tournament setup')
    st.caption('Your last saved stack size, buy-in price, and blind structure are prefilled for the next event.')
    config = storage.defaults()
    with st.container():
        name = st.text_input('New tournament name', placeholder='BUPC Friday Main Event')
        c1,c2 = st.columns(2)
        stack = c1.number_input('Chips per buy-in / rebuy', min_value=1, value=config['stack_size'], step=1000)
        price = c2.number_input('Default buy-in price ($)', min_value=0.0, value=float(config['price']), step=1.0)
        eboard = st.checkbox('Ask whether player is E-Board', value=config['ask_eboard'])
        st.subheader('Blind structure')
        st.caption('Edit each level below. Use × to remove a level or Add new level at the bottom.')
        if 'setup_levels' not in st.session_state:
            st.session_state.setup_levels = config['levels']
            st.session_state.level_editor_version = 0
        widths = [0.7, 1.5, 1.5, 1.5, 1.5, 0.5]
        headings = st.columns(widths)
        for col, label in zip(headings, ['Level', 'Small blind', 'Big blind', 'Ante', 'Minutes', '']):
            col.markdown('**'+label+'**' if label else '')
        rows = []
        delete_index = None
        version = st.session_state.level_editor_version
        for index, level in enumerate(st.session_state.setup_levels):
            cols = st.columns(widths, vertical_alignment='center')
            cols[0].write(str(index + 1))
            row = {}
            for col, field, minimum, step in zip(cols[1:5],
                    ['small', 'big', 'ante', 'minutes'], [0, 1, 0, 1], [25, 50, 25, 1]):
                row[field] = col.number_input(f'Level {index+1} {field}', min_value=minimum,
                    value=int(level[field]), step=step, label_visibility='collapsed',
                    key=f'blind_{version}_{index}_{field}')
            rows.append(row)
            if cols[5].button('×', key=f'delete_level_{index}',
                              help=f'Delete level {index+1}', disabled=len(st.session_state.setup_levels) <= 1):
                delete_index = index
        add_level = st.button('Add new level', width='stretch')
        st.session_state.setup_levels = rows
        if add_level or delete_index is not None:
            updated = [dict(row) for row in rows]
            if add_level:
                updated.append(dict(updated[-1]))
            else:
                updated.pop(delete_index)
            st.session_state.setup_levels = updated
            st.session_state.level_editor_version += 1
            st.rerun()
        confirmed = st.checkbox('Archive the current tournament and start a new one') if t else True
        start = st.button('Start new tournament', type='primary')
    if start:
        if not confirmed:
            st.error('Confirm archiving the current tournament first.')
        else:
            try:
                saved = engine.settings(stack, price, eboard, rows)
                storage.create(name, saved)
                st.session_state.pop('setup_levels', None)
                st.session_state.pending_page = 'Registration'
                st.rerun()
            except (ValueError, KeyError, TypeError) as error:
                st.error(f'Check your settings: {error}')
    archives = storage.archives()
    if archives:
        st.subheader('Resume a saved tournament')
        choices = {a['id']: a['name'] + ' · ' + a['id'][:6] for a in archives if not t or a['id'] != t['id']}
        if choices:
            selected = st.selectbox('Saved tournament', list(choices), format_func=choices.get)
            if st.button('Resume selected tournament'):
                if t: storage.mutate(t['id'], lambda old: engine.clock_command(old, 'pause'))
                storage.resume(selected)
                st.rerun()
    eboard_list(t)


def eboard_list(t):
    st.subheader('E-Board list')
    st.caption('Players on this list are marked E-Board automatically when they register, '
               'in every tournament. Spelling must match the name they sign in with '
               '(capitals and spaces don\'t matter).')
    roster = storage.eboard_roster()
    text = st.text_area('One name per line', value='\n'.join(roster), height=200,
                        key=f'eboard_roster_{len(roster)}_{hash(tuple(roster))}')
    if st.button('Save E-Board list'):
        names = engine.clean_roster(text)
        try:
            storage.save_eboard_roster(names)
            marked = []
            if t:
                storage.mutate(t['id'], lambda current: marked.extend(engine.mark_roster(current, names)))
            st.session_state.flash_roster = (f'Saved {len(names)} E-Board names.'
                + (' Also marked in this tournament: ' + ', '.join(marked) if marked else ''))
            st.rerun()
        except ValueError as error:
            st.error(str(error))
    if st.session_state.get('flash_roster'):
        st.success(st.session_state.pop('flash_roster'))


def registration(t, admin):
    st.title(t['name'])
    st.subheader('Player sign-in')
    if st.session_state.get('flash'):
        st.success(st.session_state.pop('flash'))
    if t['registration_open']:
        with st.form('sign_in', clear_on_submit=True):
            name = st.text_input('First and last name')
            amount = st.number_input('Buy-in amount ($)', min_value=0.0, value=float(t['config']['price']), step=1.0)
            eboard = st.checkbox('I am on the Poker Club E-Board') if t['config']['ask_eboard'] else False
            st.caption('Use the same name for a rebuy. Rebuying also marks an eliminated player active again.')
            submit = st.form_submit_button('Sign in / Rebuy', type='primary', width='stretch')
        if submit:
            try:
                roster = storage.eboard_roster()
                storage.mutate(t['id'], lambda current: engine.register(current, name, amount, eboard, roster))
                st.session_state.flash = f'{name.strip()} registered for ${amount:.2f}.'
                st.rerun()
            except ValueError as error:
                st.error(str(error))
    else:
        st.info('Registration is closed.')
    if admin:
        st.divider()
        if st.button('End Registration' if t['registration_open'] else 'Reopen Registration'):
            storage.mutate(t['id'], lambda current: current.update(registration_open=not current['registration_open']))
            if t['registration_open']: st.session_state.pending_page = 'Players'
            st.rerun()
        st.caption('Ending registration does not stop the blind clock. Use Pause on the Clock page.')


def update_player_count(pid, prefix, field, default_price):
    row = dict(st.session_state.player_draft[pid])
    row['Paid ($)'] = st.session_state.get(prefix+'paid', row['Paid ($)'])
    count = st.session_state[prefix+field] + (1 if field == 'rebuys' else 0)
    updated = engine.update_entry_count(row, count, default_price)
    st.session_state.player_draft[pid] = updated
    for column, key in [('Entries', 'entries'), ('Rebuys', 'rebuys'), ('Paid ($)', 'paid')]:
        st.session_state[prefix+key] = updated[column]


def players_page(t):
    st.title('Players & final log')
    stats = engine.totals(t)
    cols = st.columns(4)
    for col, label, value in zip(cols, ['Players', 'Remaining', 'Entries incl. rebuys', 'Total pool'],
                                  [stats['players'], stats['remaining'], stats['entries'], f"${stats['pool']:.2f}"]):
        col.metric(label, value)
    if not t['players']:
        st.info('Register players first.')
        return
    if st.session_state.pop('players_saved', False):
        st.success('Player changes saved.')
    # Keep a draft when searching so unsaved edits remain available.
    draft_key = (t['id'], t['revision'])
    if st.session_state.get('player_draft_key') != draft_key:
        st.session_state.player_draft_key = draft_key
        st.session_state.player_draft = {
            p['id']: {'Name': p['name'], 'Entries': p['entries'], 'Rebuys': p['entries']-1,
                      'Paid ($)': p['spent_cents']/100, 'Remaining': p['active'],
                      'E-Board': p['eboard']} for p in t['players']}
    draft = st.session_state.player_draft
    query = st.text_input('Search', placeholder='Search player names').strip().casefold()
    widths = [2.5, 1, 1, 1.3, 1, 1, 0.5]
    headers = ['Name', 'Entries', 'Rebuys', 'Paid ($)', 'Remaining', 'E-Board', '']
    visible_ids = [pid for pid, row in draft.items() if query in row['Name'].casefold()]
    deleted_id = None
    with st.container():
        for col, label in zip(st.columns(widths), headers):
            col.markdown('**' + label + '**' if label else '')
        rows = {}
        for pid in visible_ids:
            row = draft[pid]
            cols = st.columns(widths, vertical_alignment='center')
            prefix = f"player_{t['revision']}_{pid}_"
            rows[pid] = {
                'Name': cols[0].text_input('Name', value=row['Name'],
                    key=prefix+'name', label_visibility='collapsed'),
                'Entries': cols[1].number_input('Entries', min_value=1, value=row['Entries'],
                    step=1, key=prefix+'entries', label_visibility='collapsed',
                    on_change=update_player_count, args=(pid, prefix, 'entries', t['config']['price'])),
                'Rebuys': cols[2].number_input('Rebuys', min_value=0, value=row['Rebuys'],
                    step=1, key=prefix+'rebuys', label_visibility='collapsed',
                    on_change=update_player_count, args=(pid, prefix, 'rebuys', t['config']['price'])),
                'Paid ($)': cols[3].number_input('Paid ($)', min_value=0.0, value=float(row['Paid ($)']),
                    step=1.0, format='%.2f', key=prefix+'paid', label_visibility='collapsed'),
                'Remaining': cols[4].checkbox('Remaining', value=row['Remaining'],
                    key=prefix+'remaining', label_visibility='collapsed'),
                'E-Board': cols[5].checkbox('E-Board', value=row['E-Board'],
                    key=prefix+'eboard', label_visibility='collapsed'),
            }
            if cols[6].button('×', key=prefix+'delete', help='Remove player; click Save to apply'):
                deleted_id = pid
        if not visible_ids:
            st.info('No players match your search.' if draft else 'No players left. Click Save to apply.')
        save = st.button('Save', type='primary')
    # Preserve edits when searching or removing another row.
    draft.update(rows)
    if deleted_id is not None:
        draft.pop(deleted_id)
        st.rerun()
    if save:
        try:
            removed = {p['id'] for p in t['players']} - set(draft)
            storage.mutate(t['id'], lambda current: engine.save_player_table(current, draft, removed), t['revision'])
            st.session_state.players_saved = True
            st.rerun()
        except ValueError as error:
            st.error(str(error))
    st.download_button('Export tournament backup (JSON)', json.dumps(t, indent=2),
                       file_name='tournament_backup.json', mime='application/json')


def seating(t, admin):
    st.title('Random seats')
    if admin:
        capacity = st.radio('Maximum players per table', [7,8,9], index=1, horizontal=True,
                            help='8 is standard. Choose 7 for shorter-handed tables, or 9 to fit more players per table.')
        include_eboard = st.checkbox('Include E-Board players', value=True,
            help='E-Board players are spread evenly and randomly across tables '
                 '(2 per table when there are enough). Each table\'s E-Board member sits in seat 1, '
                 'and a second one in seat 5 (the last seat at tables under 5). Untick to leave them out of the draw.')
        if st.button('Randomize seats', type='primary'):
            apply(t, lambda current: engine.randomize_seats(current, capacity, replace=True,
                                                            include_eboard=include_eboard))
        if t['seats'] and t['seats'].get('include_eboard'):
            board = {p['id'] for p in t['players'] if p.get('eboard')}
            spread = [sum(pid in board for pid in table) for table in t['seats']['tables']]
            if any(spread):
                st.caption('E-Board per table: ' + ' · '.join(
                    f'Table {i} – {n}' for i, n in enumerate(spread, 1)))
    live_seats()


def keep_player_draft(tid, old_revision, saved):
    """After an automatic knockout sync, keep unsaved Players-page edits."""
    if (st.session_state.get('player_draft_key') != (tid, old_revision)
            or saved['revision'] != old_revision + 1):
        return
    draft = st.session_state.player_draft
    for p in saved['players']:
        if p['id'] in draft:
            draft[p['id']]['Remaining'] = p['active']
    st.session_state.player_draft_key = (tid, saved['revision'])


def link_points_tournament(tid, choice, names):
    link = {'id': choice or None, 'name': names.get(choice, '')}
    try:
        storage.mutate(tid, lambda current: current.update(points_link=link))
    except ValueError as error:
        st.session_state.points_error = str(error)


@st.fragment(run_every='10s')
def points_panel(admin):
    """Uncheck Remaining when a knockout is recorded on the points website."""
    t = storage.current()
    if not t or not points_sync.enabled():
        return
    st.divider()
    st.markdown('**Points website sync**')
    try:
        active = points_sync.active_tournaments()
    except ValueError as error:
        st.caption('⚠ ' + str(error))
        return
    names = {a['id']: f"{a['name']} ({a['type']})" if a['type'] else a['name'] for a in active}
    link = t.get('points_link')
    if link is None and len(active) == 1:
        # Only one tournament is running on the points website: link it.
        link = {'id': active[0]['id'], 'name': names[active[0]['id']]}
    linked = next((a for a in active if link and a['id'] == link['id']), None)

    if admin:
        options = [''] + list(names)
        if link and link['id'] and link['id'] not in names:
            options.append(link['id'])
            names[link['id']] = (link.get('name') or 'Linked tournament') + ' (finished)'
        current = link['id'] if link and link['id'] else ''
        st.selectbox('Linked points-site tournament', options, index=options.index(current),
                     format_func=lambda i: names.get(i, 'Not linked'), key=f"points_link_{t['id']}_{current}",
                     on_change=lambda: link_points_tournament(
                         t['id'], st.session_state[f"points_link_{t['id']}_{current}"], names))
    if 'points_error' in st.session_state:
        st.error(st.session_state.pop('points_error'))

    if linked:
        changed = {}

        def sync(current):
            if current.get('points_link') != link:
                current['points_link'] = link
            changed['result'] = engine.apply_knockouts(current, linked['eliminated'])

        needs_link = t.get('points_link') != link
        if needs_link or engine.knockouts_pending(t, linked['eliminated']):
            try:
                saved = storage.mutate(t['id'], sync)
            except ValueError as error:
                st.caption('⚠ ' + str(error))
                return
            keep_player_draft(t['id'], t['revision'], saved)
            unchecked, rechecked, _ = changed['result']
            if unchecked or rechecked:
                st.session_state.points_flash = (
                    ('Knocked out: ' + ', '.join(unchecked) if unchecked else '')
                    + (' · Back in: ' + ', '.join(rechecked) if rechecked else '')).strip(' ·')
                st.rerun()
            t = saved
        unmatched = engine.apply_knockouts(json.loads(json.dumps(t)), linked['eliminated'])[2]
        st.caption(f"Linked to {names[linked['id']]} · {len(linked['eliminated'])} out · "
                   "checks every 10 seconds")
        if unmatched:
            st.warning('Not found in kiosk: ' + ', '.join(unmatched)
                       + '. Make the names match on the Players page.')
    elif link and link['id']:
        st.caption('The linked tournament is no longer active on the points website.')
    elif active:
        st.caption('Choose which points-site tournament this kiosk follows.')
    else:
        st.caption('No active tournament on the points website yet.')
    if st.session_state.get('points_flash'):
        st.success(st.session_state.pop('points_flash'))


# A separate read-only browser window is useful for a projector or TV.
if st.query_params.get('view') in ('display','seats'):
    st.markdown('<style>[data-testid="stSidebar"]{display:none;}</style>', unsafe_allow_html=True)
    set_sound_screen(st.query_params.get('view'))
    if st.query_params.get('view') == 'display': live_clock()
    else: live_seats()
    st.stop()

if 'pending_page' in st.session_state:
    st.session_state.page = st.session_state.pop('pending_page')

with st.sidebar:
    st.title('♠ BUPC Kiosk')
    admin = admin_login()
    if access_password and st.button('Sign out'):
        st.session_state.access_granted = False
        st.session_state.admin = False
        st.rerun()
    if not access_password and admin and st.button('Lock admin controls'):
        st.session_state.admin = False
        st.rerun()
    page = st.radio('Screen', ['Registration','Clock','Seating','Players','Setup'], key='page')
    st.link_button('Open clock display ↗', '?view=display')
    st.link_button('Open seating display ↗', '?view=seats')
    st.caption('Local operator app · records save automatically')

set_sound_screen(page)
t = storage.current()
page_area = st.empty()
with page_area.container():
    if page == 'Setup' or t is None:
        if admin: setup(t)
        else: st.info('Unlock admin controls in the sidebar to set up a tournament.')
    elif page == 'Registration': registration(t, admin)
    elif page == 'Seating': seating(t, admin)
    elif page == 'Players':
        if admin: players_page(t)
        else: st.info('Unlock admin controls to view and edit player records.')
    elif page == 'Clock':
        live_clock(allow_controls=admin)

with st.sidebar:
    points_panel(admin)
