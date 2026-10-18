// Only the display ticks here. Python and the database remain authoritative.
export function clockView(levels, elapsed, running) {
    let seconds = Math.max(0, elapsed);
    for (let index = 0; index < levels.length; index++) {
        const duration = levels[index].minutes * 60;
        if (seconds < duration) {
            return {index, remaining: Math.ceil(duration - seconds), duration,
                    finished: false, running};
        }
        seconds -= duration;
    }
    const index = levels.length - 1;
    return {index, remaining: 0, duration: levels[index].minutes * 60,
            finished: true, running: false};
}

export default function(component) {
    const {data, parentElement} = component;
    const identity = data.screen + ':' + data.tournament;
    let state = parentElement.bupcClock;
    const first = !state || state.identity !== identity;
    if (first) {
        state = {identity, index: clockView(data.levels, data.elapsed, data.running).index,
                 testEvent: data.testEvent, audio: new Audio(), blocked: false};
        parentElement.bupcClock = state;
    }
    const started = performance.now();
    const message = document.createElement('button');
    message.textContent = 'Enable sound';
    message.style.cssText = 'background:#24374b;color:white;border:1px solid #61758c;border-radius:6px;padding:5px 12px;cursor:pointer';
    parentElement.replaceChildren(message);
    message.hidden = !state.blocked || !data.sound;

    function play() {
        if (!data.sound) return;
        state.audio.src = 'data:audio/wav;base64,' + data.audio;
        state.audio.play().then(() => {
            state.blocked = false;
            message.hidden = true;
        }).catch(() => {
            state.blocked = true;
            message.hidden = false;
        });
    }
    message.onclick = play;
    if (!data.sound) state.audio.pause();
    if (!first && data.testEvent && state.testEvent !== data.testEvent) play();
    state.testEvent = data.testEvent;

    function tick() {
        const board = document.getElementById('bupc-clock');
        if (!board) return;
        const seconds = data.elapsed + (data.running ? (performance.now() - started) / 1000 : 0);
        const view = clockView(data.levels, seconds, data.running);
        if (view.index > state.index) play();
        state.index = view.index;
        const level = data.levels[view.index];
        const next = data.levels[view.index + 1];
        const number = n => Number(n).toLocaleString('en-US');
        function put(selector, text) {
            const element = board.querySelector(selector);
            if (element && element.textContent !== text) element.textContent = text;
        }
        put('.timer-digits', String(Math.floor(view.remaining / 60)).padStart(2, '0') + ':' + String(view.remaining % 60).padStart(2, '0'));
        put('.timer-level', 'LEVEL ' + (view.index + 1));
        put('.timer-status', view.finished ? 'STRUCTURE COMPLETE' : (view.running ? 'RUNNING' : 'PAUSED'));
        board.querySelector('.timer-ring').style.setProperty('--progress', (360 * view.remaining / view.duration) + 'deg');
        put('.blind-amount', number(level.small) + ' / ' + number(level.big));
        put('.ante-amount', 'ANTE ' + number(level.ante));
        const right = '.board-grid > div:last-child ';
        put(right + '.stat:nth-child(1) .sub', data.remainingPlayers ? (data.average / level.big).toFixed(1) + ' BB' : 'No active players');
        put(right + '.stat:nth-child(2) .value', next ? number(next.small) + ' / ' + number(next.big) : 'Final level');
        put(right + '.stat:nth-child(2) .sub', next ? 'Ante ' + number(next.ante) + ' · ' + next.minutes + ' min' : 'No automatic restart');
        put(right + '.stat:nth-child(3) .value', level.minutes + ' min');
        put('.board-footer', 'Current level ' + level.minutes + ' minutes · ' + data.levels.length + ' levels');
    }
    tick();
    const timer = setInterval(tick, 100);
    return () => {
        clearInterval(timer);
        // Stop a pending announcement when leaving the clock screen.
        queueMicrotask(() => {
            if (!parentElement.isConnected) state.audio.pause();
        });
    };
}
