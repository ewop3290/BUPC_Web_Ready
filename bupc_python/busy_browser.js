// Capture repeated clicks while Streamlit is saving this screen.
export default function(component) {
    const {data, parentElement} = component;
    const labels = data.labels;
    const message = document.createElement('span');
    message.style.cssText = 'font:14px Arial;color:#9eabbc';
    parentElement.replaceChildren(message);
    let busy = false;
    let activeButton = null;
    function restore() {
        if (activeButton) activeButton.disabled = false;
    }
    function click(event) {
        const button = event.target.closest('button');
        if (!button || !labels.includes(button.textContent.trim())) return;
        if (busy) {
            event.preventDefault();
            event.stopImmediatePropagation();
            return;
        }
        busy = true;
        activeButton = button;
        message.textContent = labels.includes('Save') ? 'Saving…' : 'Registering…';
        // Allow the first event to reach Streamlit before disabling the button.
        queueMicrotask(() => { if (busy) button.disabled = true; });
    }
    function keydown(event) {
        if (busy && event.key === 'Enter' && event.target.closest('[data-testid="stForm"]')) {
            event.preventDefault();
            event.stopImmediatePropagation();
        }
    }
    document.addEventListener('click', click, true);
    document.addEventListener('keydown', keydown, true);
    return () => {
        busy = false;
        restore();
        document.removeEventListener('click', click, true);
        document.removeEventListener('keydown', keydown, true);
    };
}
