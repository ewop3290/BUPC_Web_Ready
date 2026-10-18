"""Run with: python -m streamlit run app.py"""
import hmac
import json
import os
import uuid
import streamlit as st
import engine
import storage
from display import render_clock, render_seats, busy_guard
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


def admin_login():
    if st.session_state.get('admin'):
        return True
    with st.form('admin_login'):
        pin = st.text_input('Admin password', type='password')
        submitted = st.form_submit_button('Unlock admin controls')
    if submitted:
        if hmac.compare_digest(pin.encode(), os.environ.get('BUPC_ADMIN_PASSWORD', 'bupc').encode()):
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
        for key in ('clock_last_marker', 'clock_audio_event', 'clock_test_event', 'sound_test_requested'):
            st.session_state.pop(key, None)
        st.session_state.sound_screen = screen
        st.session_state.clock_screen_id = uuid.uuid4().hex


@st.fragment(run_every='5s')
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

    clock_area = st.empty()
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
    if test_requested:
        st.session_state.clock_test_event = uuid.uuid4().hex
    if enabled and (advanced or test_requested):
        st.session_state.clock_audio_event = uuid.uuid4().hex
    with clock_area.container():
        render_clock(t, view, sound_enabled=enabled,
                     audio_event=st.session_state.get('clock_test_event'),
                     screen_id=st.session_state.clock_screen_id)
    if voice_warning():
        st.warning(voice_warning())


@st.fragment(run_every='5s')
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
                st.session_state.has_tournament = True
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


def submit_registration(tid, ask_eboard, request_id):
    """Save before the page redraws, without starting a second full rerun."""
    name = st.session_state.get('registration_name')
    amount = st.session_state.get('registration_amount')
    # A queued event from an unmounted form must not submit an empty record.
    if name is None or amount is None:
        return
    eboard = st.session_state.get('registration_eboard', False) if ask_eboard else False
    try:
        with st.spinner('Registering…'):
            storage.mutate(tid, lambda current: engine.register_once(current, name, amount, eboard, request_id))
        st.session_state.registration_request = uuid.uuid4().hex
        st.session_state.flash = f'{name.strip()} registered for ${amount:.2f}.'
    except ValueError as error:
        st.session_state.registration_error = str(error)


def registration(t, admin):
    st.title(t['name'])
    st.subheader('Player sign-in')
    if st.session_state.get('flash'):
        st.success(st.session_state.pop('flash'))
    if st.session_state.get('registration_error'):
        st.error(st.session_state.pop('registration_error'))
    if t['registration_open']:
        if 'registration_request' not in st.session_state:
            st.session_state.registration_request = uuid.uuid4().hex
        with st.form('sign_in', clear_on_submit=True):
            st.text_input('First and last name', key='registration_name')
            st.number_input('Buy-in amount ($)', min_value=0.0, value=float(t['config']['price']), step=1.0, key='registration_amount')
            if t['config']['ask_eboard']:
                st.checkbox('I am on the Poker Club E-Board', key='registration_eboard')
            st.caption('Use the same name for a rebuy. Rebuying also marks an eliminated player active again.')
            st.form_submit_button('Sign in / Rebuy', type='primary', width='stretch',
                                  on_click=submit_registration,
                                  args=(t['id'], t['config']['ask_eboard'], st.session_state.registration_request))
    else:
        st.info('Registration is closed.')
    if admin:
        st.divider()
        if st.button('End Registration' if t['registration_open'] else 'Reopen Registration'):
            storage.mutate(t['id'], lambda current: current.update(registration_open=not current['registration_open']))
            if t['registration_open']: st.session_state.pending_page = 'Players'
            st.rerun()
        st.caption('Ending registration does not stop the blind clock. Use Pause on the Clock page.')
    busy_guard('registration_busy', ['Sign in / Rebuy'])


def update_player_count(pid, prefix, field, default_price):
    row = dict(st.session_state.player_draft[pid])
    row['Paid ($)'] = st.session_state.get(prefix+'paid', row['Paid ($)'])
    count = st.session_state[prefix+field] + (1 if field == 'rebuys' else 0)
    updated = engine.update_entry_count(row, count, default_price)
    st.session_state.player_draft[pid] = updated
    for column, key in [('Entries', 'entries'), ('Rebuys', 'rebuys'), ('Paid ($)', 'paid')]:
        st.session_state[prefix+key] = updated[column]


def redraw_players():
    try:
        st.rerun(scope='fragment')
    except st.errors.StreamlitAPIException:
        # Streamlit can also process a widget event during a full app run.
        st.rerun()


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
        redraw_players()
    if save:
        try:
            removed = {p['id'] for p in t['players']} - set(draft)
            with st.spinner('Saving player changes…'):
                saved = storage.mutate(t['id'], lambda current: engine.save_player_table(current, draft, removed), t['revision'])
            st.session_state.players_snapshot = saved
            st.session_state.players_saved = True
            redraw_players()
        except ValueError as error:
            st.error(str(error))
    st.download_button('Export tournament backup (JSON)', json.dumps(t, indent=2),
                       file_name='tournament_backup.json', mime='application/json')
    busy_guard('players_busy', ['Save'])


def seating(t, admin):
    st.title('Random seats')
    if admin:
        capacity = st.radio('Maximum players per table', [8,9], horizontal=True,
                            help='8 is standard. Choose 9 when you need to accommodate nine-handed tables.')
        include_eboard = st.checkbox('Include E-Board players', value=False,
            help='E-Board players are excluded by default. Enable this to include them in the next draw.')
        if st.button('Randomize seats', type='primary'):
            apply(t, lambda current: engine.randomize_seats(current, capacity, replace=True,
                                                            include_eboard=include_eboard))
    live_seats()


def latest_tournament():
    try:
        return storage.current()
    except ValueError as error:
        st.error(str(error))
        st.stop()


@st.fragment
def registration_screen(admin):
    t = latest_tournament()
    if t is None:
        st.info('Start a tournament from Setup.')
    else:
        registration(t, admin)


@st.fragment
def players_screen(admin):
    if 'players_snapshot' not in st.session_state:
        st.session_state.players_snapshot = latest_tournament()
    t = st.session_state.players_snapshot
    if t is None:
        st.info('Start a tournament from Setup.')
    elif admin:
        if st.button('Refresh players', help='Load the latest saved records and discard unsaved edits.'):
            st.session_state.players_snapshot = latest_tournament()
            st.session_state.pop('player_draft_key', None)
            redraw_players()
        players_page(t)


def screen_changed():
    st.session_state.pop('players_snapshot', None)
    st.session_state.pop('has_tournament', None)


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
    page = st.radio('Screen', ['Registration','Clock','Seating','Players','Setup'], key='page', on_change=screen_changed)
    st.link_button('Open clock display ↗', '?view=display')
    st.link_button('Open seating display ↗', '?view=seats')
    st.caption('Local operator app · records save automatically')

set_sound_screen(page)
page_area = st.empty()
with page_area.container():
    if page == 'Clock':
        live_clock(allow_controls=admin)
    elif page == 'Players':
        if admin: players_screen(admin)
        else: st.info('Unlock admin controls to view and edit player records.')
    elif page == 'Registration':
        # Preserve the first-launch setup screen when there is no tournament.
        if 'has_tournament' not in st.session_state:
            t = latest_tournament()
            st.session_state.has_tournament = t is not None
        if st.session_state.has_tournament:
            registration_screen(admin)
        elif admin:
            setup(None)
    elif page == 'Setup':
        t = latest_tournament()
        if admin: setup(t)
        else: st.info('Unlock admin controls in the sidebar to set up a tournament.')
    elif page == 'Seating':
        t = latest_tournament()
        if t: seating(t, admin)
        else: st.info('Start a tournament from Setup.')
