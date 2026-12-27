(deny => {
    if (globalThis.__rpaStudioQuiet) return;
    Object.defineProperty(globalThis, '__rpaStudioQuiet', {value: true});
    if (globalThis === globalThis.top) {
        const mark = () => {
            const place = document.head || document.documentElement;
            if (!place) return false;
            const meta = document.createElement('meta');
            meta.name = 'google';
            meta.content = 'notranslate';
            place.append(meta);
            return true;
        };
        if (!mark()) new MutationObserver((_, watcher) => mark() && watcher.disconnect()).observe(document, {childList: true, subtree: true});
    }
    if (!deny) return;
    const asked = name => navigator.permissions.query({name}).then(state => state.state === 'prompt', () => false);
    if (globalThis.Notification) {
        const real = Notification.requestPermission.bind(Notification);
        Notification.requestPermission = done => {
            if (Notification.permission !== 'default') return real(done);
            if (done) done('denied');
            return Promise.resolve('denied');
        };
    }
    if (globalThis.PushManager) {
        const real = PushManager.prototype.subscribe;
        PushManager.prototype.subscribe = async function (...options) {
            if (Notification.permission === 'default') throw new DOMException('Registration failed - permission denied', 'NotAllowedError');
            return real.apply(this, options);
        };
    }
    if (navigator.geolocation && navigator.permissions) {
        const place = navigator.geolocation, watches = new Map();
        const find = place.getCurrentPosition.bind(place), follow = place.watchPosition.bind(place), leave = place.clearWatch.bind(place);
        const refuse = failed => failed && failed({code: 1, message: 'User denied Geolocation', PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3});
        let last = 0;
        place.getCurrentPosition = (done, failed, options) => { asked('geolocation').then(open => open ? refuse(failed) : find(done, failed, options)); };
        place.watchPosition = (done, failed, options) => {
            const number = ++last;
            watches.set(number, null);
            asked('geolocation').then(open => {
                if (open) refuse(failed);
                else if (watches.has(number)) watches.set(number, follow(done, failed, options));
            });
            return number;
        };
        place.clearWatch = number => {
            if (watches.get(number)) leave(watches.get(number));
            watches.delete(number);
        };
    }
})
