(els, controls) => {
    const clean = value => String(value || '').trim().replace(/\s+/g, ' ').slice(0, 300);
    const paint = document.createElement('canvas').getContext('2d', {willReadFrequently:true});
    paint.canvas.width = paint.canvas.height = 24;
    const mixed = new Map();
    const channels = color => {
        const plain = /^rgba?\(([\d.]+), ([\d.]+), ([\d.]+)(?:, ([\d.]+))?\)$/.exec(color);
        if (plain) return [+plain[1], +plain[2], +plain[3], Math.round((plain[4] ?? 1) * 255)];
        if (!mixed.has(color)) {
            paint.clearRect(0, 0, 1, 1); paint.fillStyle = '#000'; paint.fillStyle = color; paint.fillRect(0, 0, 1, 1);
            mixed.set(color, Array.from(paint.getImageData(0, 0, 1, 1).data));
        }
        return mixed.get(color);
    };
    const pictured = node => {
        try {
            paint.clearRect(0, 0, 24, 24); paint.drawImage(node, 0, 0, 24, 24);
            const seen = new Map(), data = paint.getImageData(0, 0, 24, 24).data;
            for (let at = 0; at < data.length; at += 4) {
                const parts = [data[at], data[at + 1], data[at + 2]];
                if (data[at + 3] < 128 || Math.max(...parts) - Math.min(...parts) < 60) continue;
                const key = parts.map(part => part >> 5).join();
                const kept = seen.get(key) || {total:0, parts};
                kept.total++;
                seen.set(key, kept);
            }
            const best = Array.from(seen.values()).sort((one, two) => two.total - one.total)[0];
            return best && best.total > 8 ? [...best.parts, 255] : null;
        } catch {
            return null;
        }
    };
    const shown = el => {
        const box = el.getBoundingClientRect();
        return box.width > 1 && box.height > 1 && (!el.checkVisibility || el.checkVisibility({checkOpacity:true, checkVisibilityCSS:true}));
    };
    const place = (node, top) => {
        const parts = [];
        for (let step = node; step !== top; step = step.parentElement)
            parts.unshift(step.localName + Array.from(step.parentElement.children).filter(item => item.localName === step.localName).indexOf(step));
        return parts.join('/');
    };
    const written = node => Array.from(node.childNodes).some(child => child.nodeType === 3 && child.data.trim());
    const slots = el => {
        const found = [];
        for (const node of [el, ...Array.from(el.querySelectorAll('*')).slice(0, 60)]) {
            const control = node.closest(controls);
            if (node !== el && control && control !== el && el.contains(control) || node.closest('defs,style,script') || !node.getClientRects().length) continue;
            const style = getComputedStyle(node), at = place(node, el), own = node === el;
            const add = (name, color, rank) => {
                const value = color && channels(color);
                if (value && value[3] > 25) found.push([at + '|' + name, value, rank]);
            };
            if (node instanceof SVGElement && node.localName !== 'svg') {
                if (!/^(?:g|title|use)$/.test(node.localName)) {
                    if (style.fill !== 'none') add('fill', style.fill, 1);
                    if (style.stroke !== 'none') add('stroke', style.stroke, 1);
                }
                continue;
            }
            const sides = ['left','top','right','bottom'].map(side => [parseFloat(style['border-' + side + '-width']) || 0, style['border-' + side + '-color'], side])
                .filter(([width]) => width >= 1).sort((one, two) => two[0] - one[0]);
            if (sides.length) add('border-' + (sides.length === 4 && sides[0][0] === sides[3][0] ? 'all' : sides[0][2]), sides[0][1], own ? 1 : 2);
            if (parseFloat(style.outlineWidth) >= 1 && style.outlineStyle !== 'none' && !node.style.outline) add('outline', style.outlineColor, 2);
            const text = written(node), tint = /rgba?\([^)]+\)/.exec(style.backgroundImage);
            add('background', tint ? tint[0] : style.backgroundColor, own ? 2 : node.textContent.trim() ? 3 : 1);
            if (text) add('text', style.color, 4);
            if (/^(?:img|canvas)$/.test(node.localName)) {
                const value = pictured(node);
                if (value) found.push([at + '|picture', value, 2]);
            }
        }
        return found;
    };
    const naming = /^(?:id|data-(?:[\w-]*-)?(?:id|testid|key|sku|asin|code))$/;
    return els.flatMap((el, index) => {
        if (!shown(el)) return [];
        const words = [], walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        for (let node; (node = walker.nextNode());) {
            const control = node.parentElement.closest(controls);
            if (!node.parentElement.closest('style,script,noscript') && !(control && control !== el && el.contains(control))) words.push(node.data);
        }
        const said = ['aria-label','title','alt'].map(name => el.getAttribute(name)).find(Boolean) || el.querySelector('img[alt]')?.alt || el.querySelector('title')?.textContent;
        const mark = Array.from(el.attributes).find(item => naming.test(item.name) && /\d/.test(item.value));
        const text = clean(el.innerText || el.textContent) || clean(said), name = clean(words.join(' ')) || clean(said) || text;
        return [{index, text, name, slots:slots(el), serial:mark ? Number(/(\d+)(?!.*\d)/.exec(mark.value)[1]) : null}];
    });
}
