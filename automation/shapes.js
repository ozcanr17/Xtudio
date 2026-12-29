async (els, [controls, side, most]) => {
    const canvas = (width, height) => {
        const made = document.createElement('canvas');
        made.width = width; made.height = height;
        return made.getContext('2d', {willReadFrequently:true});
    };
    const large = 96, seen = new Map();
    const alpha = (paint, plain) => {
        const {width, height} = paint.canvas, data = paint.getImageData(0, 0, width, height).data;
        const edge = plain && [data[0], data[1], data[2]], same = [0, (width - 1) * 4, (height - 1) * width * 4, (width * height - 1) * 4]
            .every(at => data[at + 3] > 200 && edge && Math.abs(data[at] - edge[0]) + Math.abs(data[at + 1] - edge[1]) + Math.abs(data[at + 2] - edge[2]) < 24);
        const level = at => same ? Math.min(1, (Math.abs(data[at] - edge[0]) + Math.abs(data[at + 1] - edge[1]) + Math.abs(data[at + 2] - edge[2])) / 150) * data[at + 3] / 255 : data[at + 3] / 255;
        const cells = new Float32Array(width * height);
        let left = width, top = height, right = -1, bottom = -1;
        for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
            const value = cells[y * width + x] = level((y * width + x) * 4);
            if (value > .35) { left = Math.min(left, x); right = Math.max(right, x); top = Math.min(top, y); bottom = Math.max(bottom, y); }
        }
        if (right - left < 3 || bottom - top < 3) return null;
        const span = Math.max(right - left, bottom - top) + 1, startX = (left + right + 1 - span) / 2, startY = (top + bottom + 1 - span) / 2, step = span / side, found = [];
        for (let row = 0; row < side; row++) for (let column = 0; column < side; column++) {
            let total = 0, count = 0;
            for (let y = Math.floor(startY + row * step); y < Math.max(Math.floor(startY + row * step) + 1, startY + (row + 1) * step); y++)
                for (let x = Math.floor(startX + column * step); x < Math.max(Math.floor(startX + column * step) + 1, startX + (column + 1) * step); x++) {
                    count++;
                    if (x >= 0 && y >= 0 && x < width && y < height) total += cells[y * width + x];
                }
            found.push(Math.round(total / count * 9));
        }
        return found.join('');
    };
    const sized = box => {
        const factor = large / Math.max(box.width, box.height);
        return [Math.max(1, Math.round(box.width * factor)), Math.max(1, Math.round(box.height * factor))];
    };
    const loaded = source => new Promise(done => {
        const image = new Image(), limit = setTimeout(() => done(null), 1500);
        image.onload = () => { clearTimeout(limit); done(image); };
        image.onerror = () => { clearTimeout(limit); done(null); };
        image.src = source;
    });
    const drawn = async (svg, box) => {
        const copy = svg.cloneNode(true), own = [svg, ...svg.querySelectorAll('*')], other = [copy, ...copy.querySelectorAll('*')];
        const dress = (from, to) => {
            const style = getComputedStyle(from);
            for (const name of ['fill', 'stroke']) if (style[name] !== 'none') to.setAttribute(name, '#000'); else to.setAttribute(name, 'none');
            for (const name of ['stroke-width', 'stroke-linecap', 'stroke-linejoin', 'fill-rule', 'opacity', 'transform', 'd']) {
                const value = style.getPropertyValue(name);
                if (value && !(name === 'transform' && value === 'none') && !(name === 'd' && value === 'none')) to.style.setProperty(name, value);
            }
            if (style.display === 'none' || style.visibility === 'hidden') to.style.display = 'none';
        };
        own.forEach((node, at) => { if (!node.closest('defs,symbol,style,script')) dress(node, other[at]); });
        const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
        for (const use of copy.querySelectorAll('use')) {
            const link = use.getAttribute('href') || use.getAttribute('xlink:href') || '', target = link.startsWith('#') && svg.getRootNode().getElementById?.(link.slice(1));
            if (target && !copy.querySelector('#' + CSS.escape(link.slice(1)))) defs.append(target.cloneNode(true));
        }
        copy.prepend(defs);
        const [width, height] = sized(box);
        copy.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
        copy.setAttribute('width', width); copy.setAttribute('height', height);
        copy.style.width = copy.style.height = '';
        if (!copy.hasAttribute('viewBox')) copy.setAttribute('viewBox', `0 0 ${svg.width?.baseVal?.value || box.width} ${svg.height?.baseVal?.value || box.height}`);
        const image = await loaded('data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(copy)));
        if (!image) return null;
        const paint = canvas(width, height);
        paint.drawImage(image, 0, 0, width, height);
        return alpha(paint, false);
    };
    const pictured = async (node, box) => {
        const [width, height] = sized(box), paint = canvas(width, height);
        paint.drawImage(node, 0, 0, width, height);
        return alpha(paint, true);
    };
    const lettered = (text, style) => {
        const paint = canvas(large, large);
        paint.font = `${style.fontStyle} ${style.fontWeight} 72px ${style.fontFamily}`;
        paint.textAlign = 'center'; paint.textBaseline = 'middle';
        paint.fillText(text, large / 2, large / 2);
        return alpha(paint, false);
    };
    const boxed = (style, box) => {
        const [width, height] = sized(box), paint = canvas(width, height), factor = width / box.width, clip = style.clipPath;
        const corner = name => { const [value] = style[name].split(' '); return value.endsWith('%') ? parseFloat(value) / 100 * width : parseFloat(value) * factor || 0; };
        const measured = (text, whole) => text.endsWith('%') ? parseFloat(text) / 100 * whole : parseFloat(text) * factor;
        paint.beginPath();
        const many = /^polygon\((?:evenodd, |nonzero, )?(.+)\)$/.exec(clip), round = /^circle\((\S+?)(?: at .+)?\)$/.exec(clip);
        if (many) many[1].split(', ').map(point => point.split(' ')).forEach(([x, y], at) => paint[at ? 'lineTo' : 'moveTo'](measured(x, width), measured(y, height)));
        else if (round) paint.arc(width / 2, height / 2, /\d/.test(round[1]) ? measured(round[1], Math.min(width, height)) : Math.min(width, height) / 2, 0, 7);
        else if (clip !== 'none') return null;
        else paint.roundRect(0, 0, width, height, ['borderTopLeftRadius', 'borderTopRightRadius', 'borderBottomRightRadius', 'borderBottomLeftRadius'].map(corner));
        const turn = /^matrix\((.+)\)$/.exec(style.transform);
        paint.fill();
        if (!turn) return alpha(paint, false);
        const [a, b, c, d] = turn[1].split(',').map(Number), turned = canvas(large * 2, large * 2);
        turned.setTransform(a, b, c, d, large, large);
        turned.drawImage(paint.canvas, -width / 2, -height / 2);
        turned.setTransform(1, 0, 0, 1, 0, 0);
        return alpha(turned, false);
    };
    const visible = node => {
        const box = node.getBoundingClientRect();
        return box.width >= 5 && box.height >= 5 && (!node.checkVisibility || node.checkVisibility({checkOpacity:true, checkVisibilityCSS:true})) ? box : null;
    };
    const symbol = async node => {
        const box = visible(node), style = getComputedStyle(node);
        if (!box) return null;
        if (node.localName === 'svg') {
            const key = node.outerHTML + style.color + style.fill;
            if (!seen.has(key)) seen.set(key, await drawn(node, box));
            return seen.get(key);
        }
        if (/^(?:img|canvas)$/.test(node.localName)) return pictured(node, box);
        for (const which of ['::before', '::after']) {
            const inner = getComputedStyle(node, which), text = /^"(.{1,2})"$/u.exec(inner.content);
            if (text && text[1].trim()) return lettered(text[1], inner);
        }
        const text = node.textContent.trim();
        if (text && !node.children.length && /^[^\p{L}\p{N}\p{P}\s]\ufe0f?$/u.test(text)) return lettered(text, style);
        const colour = /rgba?\(([^)]+)\)/.exec(style.backgroundColor), filled = colour && (colour[1].split(',').length < 4 || +colour[1].split(',')[3] > .1);
        return !text && !node.children.length && filled && Math.max(box.width, box.height) <= 80 && Math.max(box.width, box.height) / Math.min(box.width, box.height) < 3 ? boxed(style, box) : null;
    };
    const found = {};
    for (const [index, el] of els.entries()) {
        const marks = [];
        for (const node of [el, ...el.querySelectorAll('*')].slice(0, 60)) {
            const control = node.closest(controls);
            if (marks.length >= most) break;
            if (node !== el && control && control !== el && el.contains(control) || node.parentElement?.closest('svg') || node.closest('defs,style,script')) continue;
            try {
                const mark = await symbol(node);
                if (mark && !marks.includes(mark)) marks.push(mark);
            } catch {
                continue;
            }
        }
        found[index] = marks;
    }
    return found;
}
