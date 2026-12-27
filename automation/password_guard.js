el => {
    if (el.tagName !== 'INPUT' || el.type !== 'password') return null;
    if (!el.__xtudioSealed) {
        Object.defineProperty(el, '__xtudioSealed', {value: true});
        let held = '';
        const root = el.getRootNode();
        const keep = () => { if (el.type === 'password' && el.value) held = el.value; };
        const wipe = field => {
            const own = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field), 'value');
            own ? own.set.call(field, '') : field.value = '';
            field.dispatchEvent(new Event('input', {bubbles: true}));
        };
        const look = () => {
            if (!held) return;
            for (const place of new Set([document, root]))
                for (const field of place.querySelectorAll('input, textarea'))
                    if (field.type !== 'password' && field.value.includes(held)) wipe(field);
        };
        el.addEventListener('input', keep, true);
        const watch = new MutationObserver(look);
        for (const place of new Set([document, root]))
            watch.observe(place, {subtree: true, childList: true, attributes: true, attributeFilter: ['type']});
    }
    return location.origin && location.origin !== 'null' && location.protocol !== 'file:' ? location.origin : location.href;
}
