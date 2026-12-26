(() => {
    if (globalThis.__studioInspector) return;
    const ids = new WeakMap();
    const documentId = Math.random().toString(36).slice(2);
    let sequence = 0;
    const objectId = el => {
        if (!ids.has(el)) ids.set(el, documentId + ':' + ++sequence);
        return ids.get(el);
    };
    const clean = (value, limit = 160) => String(value || '').trim().replace(/\s+/g, ' ').slice(0, limit);
    const generated = /(?:^[\d-]+$|(?:^|-)_?[rR]_[a-z0-9]+_(?:$|-)|:[rR][a-z0-9]*:|-uuid-|[0-9]{4}|[a-f0-9]{8}|^:r|^«|auto-?id-?\d|^(?:ember|react-|radix-|mui-|headlessui-|yui_|ext-gen|jqx?|aria-|input-|gwt-uid-)[\w-]*\d|_ngcontent)/i;
    const stable = value => value && value.length <= 120 && !generated.test(value);
    const passing = /\d{1,2}:\d{2}|[₺$€£]|\d\s*TL\b|%\s*\d|\d\s*%/;
    const amount = /^[\s\d.,:%₺$€£+-]*(?:TL|sa|dk)?\s*$/i;
    const attr = (tag, key, value) => tag + '[' + key + '=' + JSON.stringify(value) + ']';
    const masked = /password|secret|token|credential|passcode|otp|api.?key|card.?number|cvv|parola|şifre/i;
    const roleOf = el => {
        const input = {button:'button',submit:'button',reset:'button',checkbox:'checkbox',radio:'radio',date:'date',
                       range:'slider',number:'spinbutton',search:'searchbox',file:'file',password:'password'};
        return el.getAttribute('role')?.split(/\s+/)[0] || {
            BUTTON:'button', A:el.hasAttribute('href')?'link':'', SELECT:el.multiple?'listbox':'combobox',
            TEXTAREA:'textbox', IMG:'img', TABLE:'table', SUMMARY:'button', DIALOG:'dialog', OPTION:'option',
            H1:'heading', H2:'heading', H3:'heading', H4:'heading', H5:'heading', H6:'heading',
            INPUT:input[el.type] || (el.type === 'hidden' ? '' : 'textbox')
        }[el.tagName] || (el.isContentEditable ? 'textbox' : '');
    };
    const interactiveRoles = new Set([
        'button','link','textbox','searchbox','combobox','checkbox','radio','switch','slider','spinbutton',
        'tab','option','menuitem','menuitemcheckbox','menuitemradio','treeitem','gridcell','cell','scrollbar'
    ]);
    const readableRoles = new Set(['heading','status','alert','progressbar','meter','table','grid','listbox','dialog','alertdialog','img']);
    const queryable = 'button,a[href],input:not([type=hidden]),select,textarea,[role],[contenteditable=true],'
        + '[data-testid],[data-test-id],[data-automation-id],[tabindex]:not([tabindex="-1"]),[onclick],summary,dialog,'
        + 'table,canvas,svg,iframe,img,audio,video,h1,h2,h3,h4,h5,h6,output,progress,meter';
    const containerSelector = 'dialog,[role=dialog],[role=alertdialog],[aria-modal=true],[role=tabpanel],'
        + '[role=menu],[role=listbox],[role=region][aria-label],aside[aria-label],nav[aria-label]';
    const silent = 'style,script,noscript,template';
    function plain(node) {
        if (!node) return '';
        if (node.matches?.(silent)) return '';
        if (!node.querySelector?.(silent)) return node.textContent;
        const copy = node.cloneNode(true);
        for (const hidden of copy.querySelectorAll(silent)) hidden.remove();
        return copy.textContent;
    }
    function pictured(node) {
        return Array.from(node?.querySelectorAll?.('img[alt]') || [], image => clean(image.alt)).filter(Boolean).join(' ');
    }
    function labelText(label) {
        const copy = label.cloneNode(true);
        for (const control of copy.querySelectorAll('input,select,textarea,button,output,' + silent)) control.remove();
        return copy.textContent;
    }
    function accessibleName(el, limit = 160) {
        const root = el.getRootNode();
        const labelled = (el.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean)
            .map(id => root.getElementById?.(id)).filter(Boolean)
            .map(node => [pictured(node), clean(plain(node), limit)].filter(Boolean).join(' ')).join(' ');
        return clean(labelled || el.getAttribute('aria-label') ||
            Array.from(el.labels || [], labelText).join(' ') ||
            el.alt || el.title || el.getAttribute('placeholder'), limit);
    }
    function technicalName(el) {
        return ['data-testid','data-test-id','data-automation-id','name','id']
            .map(key => clean(el.getAttribute(key))).find(stable) || '';
    }
    function linkPath(el) {
        const raw = el.getAttribute('href')?.trim();
        if (!raw || raw === '#' || !/^(https?:|[^:]+$)/i.test(raw)) return '';
        try {
            const url = new URL(raw, el.baseURI);
            if (!['http:', 'https:', 'file:'].includes(url.protocol) || url.username || url.password) return '';
            return url.pathname + url.hash;
        } catch {
            return '';
        }
    }
    function textFor(el, limit = 160) {
        return clean(el.innerText || plain(el), limit);
    }
    function controlLabel(el, limit = 160) {
        return accessibleName(el, limit) || textFor(el, limit) || clean(el.querySelector('img[alt]')?.getAttribute('alt') ||
            el.querySelector('svg title')?.textContent, limit) ||
            (el.matches('input[type=button],input[type=submit],input[type=reset]') ? clean(el.value) : '');
    }
    function spokenName(el) {
        const shown = controlLabel(el, 500), written = clean(plain(el), 500);
        const alike = change => change(shown) === change(written);
        return alike(text => text.toLowerCase()) || alike(text => text.toLocaleLowerCase('tr')) ? written : shown;
    }
    function mixedName(el) {
        return !el.getAttribute('aria-label') && (pictured(el) && textFor(el) ||
            Array.from(el.querySelectorAll('[aria-hidden=true]')).some(node => clean(plain(node))));
    }
    function shortName(el, name) {
        if (name.length <= 60) return name;
        const heading = clean(plain(el.querySelector('h1,h2,h3,h4,h5,h6,[role=heading]')));
        if (heading.length > 2) return heading;
        const pictures = el.querySelectorAll('img[alt]');
        const caption = pictures.length === 1 ? clean(pictures[0].alt) : '';
        if (caption.length > 2) return caption;
        if (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.alt) return name;
        return String(el.innerText || '').split('\n').map(line => clean(line))
            .find(line => line.length > 2 && !amount.test(line)) || name;
    }
    function crossesAncestor(el, selector) {
        for (let node = el; node; node = node.getRootNode().host) {
            if (node.closest(selector)) return true;
        }
        return false;
    }
    function meaningful(el) {
        const tag = el.localName, role = roleOf(el);
        if (crossesAncestor(el, '[aria-hidden=true],template,[inert]') ||
            el.matches('input[type=hidden],[role=none],[role=presentation]')) return false;
        if (tag === 'img' || tag === 'svg')
            return !crossesAncestor(el.parentElement || el.getRootNode().host,
                'a,button,[role=link],[role=button],label') && !!accessibleName(el);
        if (tag === 'a' || role === 'link') return !!(controlLabel(el) || technicalName(el) || linkPath(el));
        if (tag === 'option' && el.parentElement?.closest('select')) return false;
        if (role === 'cell' && el.closest('table')) return false;
        if (el.matches('button,input,select,textarea,[contenteditable=true],summary,canvas,audio,video')) return true;
        if (interactiveRoles.has(role)) return !!(controlLabel(el) || technicalName(el));
        if (tag === 'iframe') return !!(accessibleName(el) || technicalName(el));
        if (readableRoles.has(role) || el.matches('output,progress,meter'))
            return !!(accessibleName(el) || technicalName(el) || textFor(el));
        return el.matches('[onclick],[tabindex]:not([tabindex="-1"])') &&
            !!(accessibleName(el) || technicalName(el) || (el.childElementCount === 0 && textFor(el))) &&
            !el.querySelector('a[href],button,input,select,textarea,[role=button],[role=link]');
    }
    function rendered(el, bounds) {
        if (bounds.width < 2 || bounds.height < 2) return false;
        if (el.checkVisibility && !el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})) return false;
        const style = getComputedStyle(el);
        // Screen-reader-only copies and clipped placeholders are not visual objects.
        if (style.clipPath !== 'none' && /inset\((?:50|100)%\)/.test(style.clipPath)) return false;
        if (style.clip !== 'auto' && /rect\(\s*0px,\s*0px,\s*0px,\s*0px\)/.test(style.clip)) return false;
        return el.getClientRects().length > 0 && style.visibility === 'visible';
    }
    function roots() {
        const found = [document];
        for (const root of found) {
            for (const node of root.querySelectorAll('*')) {
                if (node.shadowRoot) found.push(node.shadowRoot);
            }
        }
        return found;
    }
    function segment(el) {
        const tag = el.localName;
        const testid = el.getAttribute('data-testid');
        if (testid) return attr(tag, 'data-testid', testid);
        if (stable(el.id)) return attr(tag, 'id', el.id);
        const siblings = el.parentNode?.children;
        const same = siblings ? Array.from(siblings).filter(item => item.localName === tag) : [];
        return same.length > 1 ? tag + ':nth-of-type(' + (same.indexOf(el) + 1) + ')' : tag;
    }
    function structural(el) {
        const parts = [];
        let node = el;
        while (node && parts.length < 12) {
            parts.unshift(segment(node));
            if (parts[0].includes('[id=') || parts[0].includes('[data-testid=')) break;
            if (!node.parentElement && node.getRootNode().host) {
                parts.unshift(segment(node.getRootNode().host) + ' >>');
                break;
            }
            node = node.parentElement;
        }
        return parts.join(' > ').replace(/>> > /g, '>> ');
    }
    function position(el) {
        const same = Array.from(el.parentNode?.children || []).filter(item => item.localName === el.localName);
        return el.localName + (same.length > 1 ? ':nth-of-type(' + (same.indexOf(el) + 1) + ')' : '');
    }
    function childPath(el, top) {
        const parts = [];
        for (let node = el; node && node !== top; node = node.parentElement) parts.unshift(position(node));
        return parts.join(' > ');
    }
    const lasting = /^data-(?!csa|react|track|testid).*(?:asin|sku|id|value|key|name|colou?r|size|code|variant|option)$/;
    function marks(node) {
        const found = Array.from(node.attributes).filter(item => lasting.test(item.name)
            && /^[^\s{}\[\]]{1,80}$/.test(item.value) && !/[a-f0-9]{12}/i.test(item.value))
            .map(item => attr(node.localName, item.name, item.value));
        const images = node.querySelectorAll('img[alt]');
        if (images.length === 1 && clean(images[0].alt))
            found.push(node.localName + ':has(' + attr('img', 'alt', images[0].getAttribute('alt')) + ')');
        return found;
    }
    function anchored(el, rootList, cache) {
        let node = el;
        for (let depth = 0; node && depth < 6; depth++, node = node.parentElement) {
            if (node.localName === 'body') return '';
            const simple = node === el ? '' : node.querySelectorAll(el.localName).length === 1 ? ' ' + el.localName
                : ' > ' + childPath(el, node);
            for (const mark of marks(node)) {
                const selector = mark + simple;
                if (localHealth(selector, el, rootList, cache).correct) return selector;
            }
        }
        return '';
    }
    function exactPath(el) {
        const chain = [];
        for (let node = el; node;) {
            const root = node.getRootNode(), parts = [];
            for (let step = node; step; step = step.parentElement) {
                parts.unshift(position(step));
                const id = stable(step.id) && attr(step.localName, 'id', step.id);
                if (id && root.querySelectorAll(id).length === 1) {
                    parts[0] = id;
                    break;
                }
            }
            chain.unshift(parts.join(' > '));
            node = root.host;
        }
        return chain.join(' >> ');
    }
    const quoted = text => !text.includes('"') ? '"' + text + '"' : !text.includes("'") ? "'" + text + "'" : '';
    const spaced = node => String(node.textContent || '').replace(/[ \t\r\n]+/g, ' ').replace(/^ | $/g, '');
    const headings = 'h1,h2,h3,h4,h5,h6,legend,dt';
    const headed = headings.split(',').map(tag => 'self::' + tag).join(' or ');
    function kept(cache, key, make) {
        if (!cache.has(key)) cache.set(key, make());
        return cache.get(key);
    }
    const passingClass = /(?:^|[-_])(?:active|disabled|hover|focus|focused|open|opened|closed|selected|current|show|shown|hidden|visible|loading|loaded|lock|pressed|checked|animate|animated)(?:$|[-_])/;
    function lastingClasses(el) {
        return Array.from(el.classList).filter(name => /^[a-z]+(?:[-_]{1,2}[a-z]+)*$/.test(name) && !passingClass.test(name));
    }
    function alone(el, rootList, cache) {
        const text = spaced(el);
        if (!text || text.length > 80 || passing.test(text) || !['a','button','summary','label'].includes(el.localName)) return false;
        return kept(cache, '\0alone:' + el.localName, () => rootList.flatMap(root => Array.from(root.querySelectorAll(el.localName), spaced)))
            .filter(item => item === text).length === 1;
    }
    function titles(cache) {
        return kept(cache, '\0titles', () => {
            const list = Array.from(document.querySelectorAll(headings), node => ({node, title:spaced(node)})), counts = new Map();
            for (const {node, title} of list) counts.set(node.localName + title, (counts.get(node.localName + title) || 0) + 1);
            for (const item of list) item.usable = item.title.length > 2 && item.title.length <= 80 && !passing.test(item.title) && quoted(item.title)
                && counts.get(item.node.localName + item.title) === 1;
            return list;
        });
    }
    function turnOf(el, last, fits) {
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT), passed = [];
        walker.currentNode = el;
        for (let steps = 0, node; (node = walker.previousNode()) !== last; steps++) {
            if (!node || steps > 500) return 0;
            if (last.contains(node) || !fits(node)) continue;
            if (node.contains(el)) return 0;
            while (passed.length && node.contains(passed[passed.length - 1])) passed.pop();
            passed.push(node);
        }
        return passed.length < 4 ? passed.length + 1 : 0;
    }
    function beside(el, cache) {
        if (el.getRootNode() !== document || el.namespaceURI !== 'http://www.w3.org/1999/xhtml' || el.closest(headings)) return null;
        const heads = titles(cache), text = spaced(el), label = el.getAttribute('aria-label') || '';
        let low = 0, high = heads.length;
        while (low < high) {
            const middle = low + high >> 1;
            if (heads[middle].node.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) low = middle + 1;
            else high = middle;
        }
        const back = [1, 2, 3].find(step => heads[low - step]?.usable && heads[low - step].node.checkVisibility());
        if (!back) return null;
        const worded = text && text.length <= 80 && !passing.test(text) && quoted(text);
        const named = !worded && label && label.length <= 80 && quoted(label);
        const fits = node => node.localName === el.localName && (!worded || spaced(node) === text) && (!named || node.getAttribute('aria-label') === label);
        const turn = turnOf(el, heads[low - 1].node, fits);
        if (!turn) return null;
        const own = worded ? '[normalize-space()=' + worded + ']' : named ? '[@aria-label=' + named + ']' : '';
        const head = heads[low - back], over = '/following::*[' + headed + '][1]';
        const step = '/following::*[' + headed + ' or self::' + el.localName + own + '][1][self::' + el.localName + ']';
        const value = '//' + head.node.localName + '[normalize-space()=' + quoted(head.title) + ']' + over.repeat(back - 1) + step.repeat(turn);
        const found = document.evaluate(value, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE).singleNodeValue;
        return found === el ? {value, sure:!!own, under:{title:head.title, back}} : null;
    }
    const shapes = {
        link:'a[href], [role=link]', tab:'[role=tab]', menuitem:'[role=menuitem]', treeitem:'[role=treeitem]',
        button:'button, [role=button], input[type=button], input[type=submit], input[type=reset]'
    };
    function namesakes(role, name, rootList, cache) {
        const key = '\0names:' + role;
        if (!cache.has(key)) {
            const named = new Map();
            for (const root of rootList) for (const node of root.querySelectorAll(shapes[role])) {
                const spoken = spokenName(node);
                if (!spoken || !rendered(node, node.getBoundingClientRect())) continue;
                if (!named.has(spoken)) named.set(spoken, []);
                named.get(spoken).push(node);
            }
            cache.set(key, named);
        }
        return cache.get(key).get(name) || [];
    }
    function scopedName(el, role, rootList, cache) {
        const name = shapes[role] && !mixedName(el) ? spokenName(el) : '';
        if (!name || name.length > 90 || passing.test(name)) return null;
        const same = namesakes(role, name, rootList, cache);
        if (!same.includes(el)) return null;
        const spec = {kind:'role', value:role, name, shape:shapes[role], _local:{count:1,correct:true}};
        if (same.length === 1) return spec;
        for (let node = el.parentElement; node && node.localName !== 'body'; node = node.parentElement) {
            if (same.filter(item => node.contains(item)).length > 1) return null;
            const scope = stable(node.id) ? attr('', 'id', node.id) : /^(?:nav|header|footer|main|aside)$/.test(node.localName) ? node.localName : '';
            if (scope && localHealth(scope, node, rootList, cache).correct) return {...spec, scope};
        }
        return null;
    }
    function placeOf(el, bounds) {
        let fixed = false;
        for (let node = el; node && !fixed; node = node.parentElement) fixed = /fixed|sticky/.test(getComputedStyle(node).position);
        return {box:[bounds.x + (fixed ? 0 : scrollX), bounds.y + (fixed ? 0 : scrollY), bounds.width, bounds.height].map(Math.round),
            view:[innerWidth, innerHeight], fixed};
    }
    function* containersOf(el) {
        for (let node = el.parentElement || el.getRootNode().host; node; node = node.parentElement || node.getRootNode().host)
            if (node.matches(containerSelector)) yield node;
    }
    function scopeOf(el) {
        const contexts = [];
        for (const node of containersOf(el)) {
            const title = accessibleName(node) || clean(
                plain(node.querySelector('h1,h2,h3,[role=heading],legend'))
            ) || node.getAttribute('role') || node.localName;
            contexts.unshift({name:title, key:stable(node.id) ? node.id : structural(node),
                dialog:node.matches('dialog,[role=dialog],[role=alertdialog],[aria-modal=true]')});
            if (contexts.length === 5) break;
        }
        return contexts;
    }
    function localHealth(selector, el, rootList, cache) {
        let matches = cache.get(selector);
        if (!matches) {
            matches = rootList.flatMap(root => Array.from(root.querySelectorAll(selector)));
            cache.set(selector, matches);
        }
        return {count:matches.length, correct:matches.length === 1 && matches[0] === el};
    }
    function labelHealth(label, el, rootList, cache) {
        const key = '\0label';
        if (!cache.has(key)) {
            const targets = new Map();
            for (const root of rootList) for (const label of root.querySelectorAll('label')) {
                if (!label.control) continue;
                const text = clean(labelText(label));
                if (!targets.has(text)) targets.set(text, new Set());
                targets.get(text).add(label.control);
            }
            cache.set(key, targets);
        }
        const matches = cache.get(key).get(label) || new Set();
        return {count:matches.size, correct:matches.size === 1 && matches.has(el)};
    }
    function describe(el, rootList, immediate = false, cache = new Map(), geometry) {
        const tag = el.localName;
        const mediaTitle = tag === 'video' ? 'Video' : tag === 'audio' ? 'Ses' : '';
        const role = mediaTitle ? tag : roleOf(el);
        const label = clean(Array.from(el.labels || [], labelText).join(' '));
        const textual = ['button','link','menuitem','tab','option','treeitem','heading'].includes(role)
            || ['label','output'].includes(tag);
        const humanName = textual ? controlLabel(el) : accessibleName(el);
        const technical = technicalName(el);
        const destination = role === 'link' ? linkPath(el) : '';
        const linkName = destination === '/' ? 'Ana sayfa' : destination.split('/').filter(Boolean).pop();
        const name = humanName || technical || linkName || mediaTitle ||
            (el.matches('input,select,textarea') ? '' : clean(textFor(el, 80) || pictured(el)));
        const sensitive = el.type === 'password' || /password|cc-|one-time-code/i.test(el.autocomplete || '') ||
            masked.test([el.name, el.id, name, label, el.getAttribute('placeholder')].join(' '));
        const target = [];
        const add = (kind, value, selector, extra = {}) => {
            if (!value) return;
            const local = selector ? localHealth(selector, el, rootList, cache) : null;
            if (!immediate || local?.correct) target.push({kind,value,...extra,_local:local});
        };
        add('testid', el.getAttribute('data-testid'),
            attr('', 'data-testid', el.getAttribute('data-testid')));
        for (const key of ['data-test-id','data-automation-id']) {
            const value = el.getAttribute(key);
            if (value) add('css', attr(tag,key,value), attr(tag,key,value));
        }
        if (stable(el.id)) add('id', el.id, attr('', 'id', el.id));
        const fieldName = el.getAttribute('name');
        if (stable(fieldName)) add('name', fieldName, attr('', 'name', fieldName));
        const rawHref = el.getAttribute('href');
        const wordy = [];
        if (immediate && role === 'link' && humanName) {
            const fullName = spokenName(el);
            const shape = el.querySelector('h1,h2,h3,h4,h5,h6,[role=heading]') ?
                'a:has(h1,h2,h3,h4,h5,h6,[role=heading]), [role=link]:has(h1,h2,h3,h4,h5,h6,[role=heading])' :
                'a[href], [role=link]';
            const matches = rootList.flatMap(root => Array.from(root.querySelectorAll(shape)))
                .filter(node => spokenName(node) === fullName && rendered(node, node.getBoundingClientRect()));
            if (matches.length === 1 && matches[0] === el && !passing.test(fullName))
                (fullName.length > 90 ? wordy : target).push({kind:'role',value:'link',name:fullName,shape,_local:{count:1,correct:true}});
        }
        if (destination && !rawHref.includes('?')) {
            const hrefSelector = attr(tag,'href',rawHref);
            add('css', hrefSelector, hrefSelector);
            const current = el.getAttribute('aria-current');
            if (current && current !== 'false') {
                const currentLink = hrefSelector + attr('','aria-current',current);
                add('css', currentLink, currentLink);
            }
        } else if (destination && rawHref?.includes('?')) {
            const path = rawHref.split('?')[0];
            if (path) {
                const selector = attr(tag,'href',path) + ',' + tag + '[href^=' + JSON.stringify(path + '?') + ']';
                add('css', selector, selector);
            }
        }
        if (!immediate && humanName && (interactiveRoles.has(role) || readableRoles.has(role)))
            add('role', role, null, {name:humanName});
        if (label) {
            const local = labelHealth(label, el, rootList, cache);
            if (!immediate || local.correct) target.push({kind:'label',value:label,_local:local});
        }
        add('placeholder', el.getAttribute('placeholder'), attr('', 'placeholder', el.getAttribute('placeholder')));
        const ariaLabel = el.getAttribute('aria-label');
        if (ariaLabel) add('css', attr(tag,'aria-label',ariaLabel), attr(tag,'aria-label',ariaLabel));
        if (!immediate && textual && !sensitive) add('text', textFor(el), null);
        // Player libraries often generate an ID that is useful only for this page load.
        if (mediaTitle && el.id && !stable(el.id))
            add('id', el.id, attr('', 'id', el.id), {fragile:true});
        target.push(...wordy);
        const fallback = structural(el);
        const evidence = {};
        for (const key of ['name','type','aria-label','aria-labelledby','placeholder','alt','title']) {
            const value = el.getAttribute(key);
            if (value && key !== 'type') evidence[key] = value;
        }
        const expectedText = sensitive || !textual && humanName ? '' : textFor(el);
        if (!sensitive && !target.some(spec => spec._local?.correct)) {
            const named = scopedName(el, role, rootList, cache);
            if (named) target.push(named);
        }
        if (!target.some(spec => spec._local?.correct && spec.kind !== 'role')) {
            const steady = anchored(el, rootList, cache);
            if (steady) add('css', steady, steady, steady.includes(':nth-of-type(') ? {fragile:true, steady:true} : {});
        }
        let near = null;
        if (!sensitive && !target.some(spec => spec._local?.correct)) {
            near = beside(el, cache);
            if (near) target.push({kind:'xpath', value:near.value, ...(near.sure ? {} : {fragile:true}), _local:{count:1, correct:true}});
        }
        if (fallback && (expectedText || Object.keys(evidence).length || destination || technical || label)) {
            if (fallback.includes('>>')) {
                if (!immediate) target.push({kind:'css',value:fallback,fragile:true});
            } else {
                add('css', fallback, fallback, {fragile:true});
            }
        }
        if (!target.some(spec => spec._local?.correct && spec.kind !== 'xpath')) {
            const path = exactPath(el);
            if (path !== fallback || immediate)
                target.push({kind:'css', value:path, fragile:true, _local:path.includes('>>') && !immediate ? null
                    : {count:1, correct:true}});
        }
        const bounds = geometry?.bounds || el.getBoundingClientRect();
        for (const spec of target) {
            if (spec.fragile) {
                spec.expectedTag = tag;
                if (near && destination.length < 2) spec.expectedUnder = near.under;
                if (destination) spec.expectedPath = destination;
                if (spec.steady) {
                    delete spec.steady;
                    spec.expectedText = /\d/.test(expectedText) ? '' : expectedText;
                    continue;
                }
                spec.expectedText = expectedText;
                if (immediate && !destination && alone(el, rootList, cache)) spec.expectedAlone = true;
                spec.expectedName = sensitive ? '' : String(el.getAttribute('aria-label') || el.getAttribute('name') || '');
                spec.expectedAttributes = spec.kind === 'id' ? {...evidence,id:el.id} : evidence;
                if (label) spec.expectedLabel = label;
                if (!expectedText && !destination && !label && !Object.keys(evidence).length) spec.expectedClasses = lastingClasses(el);
            }
        }
        const visible = geometry?.visible ?? rendered(el, bounds);
        const attributes = Object.fromEntries(Array.from(el.attributes).filter(a =>
            /^(?:id|type|name|role|class|title|alt|placeholder|aria-[\w-]+|data-testid|data-test-id|data-automation-id|download|multiple|readonly|required|min|max|step|contenteditable)$/.test(a.name)
            && !masked.test(a.name) && (!sensitive || /^(id|type|name|role|data-testid)$/.test(a.name))
        ).map(a => [a.name, a.value.slice(0,160)]));
        return {
            ...(immediate && window === window.top ? {place:placeOf(el, bounds)} : {}),
            token:objectId(el), tag, role, label, name:shortName(el, name), technical_name:technical,
            text:sensitive ? '' : (textual ? textFor(el) : ''),
            sensitive, visible, enabled:!el.matches(':disabled,[aria-disabled=true]'),
            bounds:[bounds.x,bounds.y,bounds.width,bounds.height], attributes,
            scopes:scopeOf(el), shadow:!!el.getRootNode().host,
            value:sensitive ? null : (el.value ?? (el.isContentEditable ? clean(el.innerText) : null)),
            checked:el.checked ?? el.getAttribute('aria-checked'),
            selected:el.selected ?? el.getAttribute('aria-selected'),
            expanded:el.getAttribute('aria-expanded'), candidates:target
        };
    }
    let revision = 0, count = 0;
    let wander = [], stood = null;
    const changed = new WeakMap();
    const observer = new MutationObserver(records => {
        revision++;
        if (!wander.length) return;
        const now = Date.now();
        for (const record of records.slice(0, 400)) {
            if (record.type === 'childList') record.addedNodes.forEach(node => changed.set(node, now));
            else if (/^(?:style|class|hidden|open|aria-hidden)$/.test(record.attributeName)) changed.set(record.target, now);
        }
    });
    const observed = {subtree:true,childList:true,characterData:true,attributes:true,
        attributeFilter:['open','hidden','inert','style','class','disabled','aria-hidden','aria-expanded','aria-selected',
            'aria-checked','aria-disabled','aria-label','aria-labelledby','aria-current','role','value','id','name',
            'href','title','alt','placeholder','type','tabindex','contenteditable','onclick',
            'data-testid','data-test-id','data-automation-id']};
    observer.observe(document, observed);
    const shadowObserved = new WeakSet();
    function scan(limit, since, includeHidden, details, foregroundOnly, viewOnly) {
        if (foregroundOnly && document.visibilityState === 'hidden')
            return {entries:[],total:count,revision:since,unchanged:true};
        const stamp = [documentId, revision, limit, includeHidden, details,
            viewOnly ? [scrollX, scrollY, innerWidth, innerHeight].join() : ''].join(':');
        if (since === stamp) return {entries:[],total:count,revision:stamp,unchanged:true};
        const found = roots(), result = [];
        for (const root of found.slice(1)) {
            if (shadowObserved.has(root)) continue;
            observer.observe(root, observed);
            shadowObserved.add(root);
        }
        const cache = new Map();
        const seenLinks = new Set();
        count = 0;
        for (const root of found) for (const node of root.querySelectorAll(queryable)) {
            const role = roleOf(node);
            if (!details && (['heading','img','status','alert','progressbar','meter'].includes(role) ||
                              ['svg','iframe','output','progress','meter'].includes(node.localName))) continue;
            if (!meaningful(node)) continue;
            const bounds = node.getBoundingClientRect();
            const visible = rendered(node, bounds);
            if (!visible && !includeHidden) continue;
            if (viewOnly && visible && (bounds.bottom <= 0 || bounds.right <= 0 || bounds.top >= innerHeight || bounds.left >= innerWidth)) continue;
            if (!details && role === 'link' && node.href && !technicalName(node) && !node.closest(containerSelector)) {
                const key = JSON.stringify([node.href, controlLabel(node), node.target]);
                if (seenLinks.has(key)) continue;
                seenLinks.add(key);
            }
            if (count++ < limit) result.push(describe(node, found, false, cache, {bounds,visible}));
        }
        return {entries:result, total:count,revision:stamp};
    }
    const queue = [];
    const lastInputs = new WeakMap();
    let pointer, scrollTimer, pendingScroll, movedAt = 0, activatedAt = 0;
    const flushScroll = () => {
        clearTimeout(scrollTimer);
        if (!pendingScroll) return;
        const {content,time} = pendingScroll;
        pendingScroll = null;
        const coords = content ? [content.scrollLeft, content.scrollTop] : [scrollX, scrollY];
        const info = content ? describe(content, roots(), true) : {};
        emit({...info, type:content ? 'scroll_element' : 'scroll_page', point:coords, time});
    };
    const emit = (item, picker = false) => {
        item.time = item.time ?? Date.now();
        if (!picker && window === window.top) {
            item.document_url = location.href;
            item.document_title = document.title;
        }
        if (!picker && typeof globalThis.__rpaStudioRecordEvent === 'function') {
            globalThis.__rpaStudioRecordEvent(item).catch(() => {});
        } else {
            queue.push(item);
            if (queue.length > 800) queue.shift();
        }
    };
    function follow(nodes) {
        if (nodes[0] === stood) return;
        stood = nodes[0];
        const el = nodes.find(node => node.matches(queryable) && meaningful(node)) || nodes[0], now = Date.now();
        const last = wander[wander.length - 1];
        if (!el || last?.el === el) return;
        if (last) last.left = now;
        wander.push({el, at:now});
        if (wander.length > 30) wander.shift();
    }
    function appeared(el) {
        for (let node = el; node && node !== document.body; node = node.parentElement || node.getRootNode().host)
            if (changed.get(node) >= wander[0].at || getComputedStyle(node).position === 'absolute') return true;
        return false;
    }
    function witness(el, whole = true) {
        const rootList = roots(), cache = new Map(), found = describe(el, rootList, whole, cache), now = Date.now();
        if (!wander.length || !appeared(el)) return found;
        const reach = wander.filter(step => step.el !== el && step.el.isConnected && !el.contains(step.el) &&
            (step.left ?? now) - step.at >= 60).slice(-6)
            .map(step => describe(step.el, rootList, true, cache).candidates.filter(spec => spec._local?.correct).slice(0, 2))
            .filter(specs => specs.length);
        return reach.length ? {...found, reach} : found;
    }
    function change(el, event) {
        const metadata = witness(el);
        if (metadata.sensitive && event.type === 'input') return;
        const kind = el.type || (el.isContentEditable ? 'editable' : '');
        if (kind === 'file') {
            if (event.type === 'change') emit({type:'upload', ...metadata, value:null});
            return;
        }
        if (el instanceof HTMLSelectElement) {
            if (event.type === 'change') emit({type:'change', ...metadata, kind,
                selectedValues:Array.from(el.selectedOptions, option => option.value)});
        } else if (['checkbox','radio'].includes(kind)) {
            if (event.type === 'change') emit({type:'change', ...metadata, kind});
        } else {
            if (event.type === 'change' && !metadata.sensitive && lastInputs.has(el) &&
                lastInputs.get(el) === metadata.value) return;
            if (event.type === 'input') lastInputs.set(el, metadata.value);
            emit({type:event.type, ...metadata, kind});
        }
    }
    const pointing = ['mousedown','mouseup','pointermove','mouseout'];
    const presses = ['pointerdown','mousedown','pointerup','mouseup','click','dblclick'];
    const picking = ['pick','collect'];
    let mark, hovered = null, outlines = [];
    function outline(el, kind, border) {
        const box = el.getBoundingClientRect(), frame = document.createElement('div');
        frame.setAttribute('data-xtudio-outline', kind);
        frame.style.cssText = 'all:initial;display:block;position:fixed;z-index:2147483647;pointer-events:none;box-sizing:border-box;' +
            `margin:0;padding:0;right:auto;bottom:auto;overflow:hidden;border-radius:4px;background:transparent;border:${border};` +
            `left:${box.left - 2}px;top:${box.top - 2}px;width:${box.width + 4}px;height:${box.height + 4}px`;
        document.documentElement.append(frame);
        if (frame.showPopover) {
            frame.popover = 'manual';
            frame.showPopover();
        }
        return frame;
    }
    function hover(el) {
        if (el === document.body || el === document.documentElement) el = null;
        if (el === hovered) return;
        hovered = el;
        for (const frame of outlines.splice(0)) frame.remove();
        if (!el) return;
        const group = containersOf(el).next().value;
        if (group && group !== document.body) outlines.push(outline(group, 'group', '1px dashed #6E9BF488'));
        outlines.push(outline(el, 'object', '1.5px solid #6E9BF4'));
    }
    function flash(el) {
        mark?.remove();
        const shown = mark = outline(el, 'added', '3px solid #35B779');
        shown.style.background = '#35B77933';
        setTimeout(() => shown.remove(), 900);
    }
    function pressThrough(target, event) {
        const options = {bubbles:true, cancelable:true, composed:true, view:window, button:0, clientX:event.clientX, clientY:event.clientY};
        target.focus?.();
        for (const type of presses.slice(0, 4))
            target.dispatchEvent(new (type.startsWith('pointer') ? PointerEvent : MouseEvent)(type, options));
        target.click ? target.click() : target.dispatchEvent(new MouseEvent('click', options));
    }
    function choose(event, nodes, el, mode) {
        if (event.type === 'keydown' && event.key === 'Escape' && mode === 'collect') emit({type:'collect_end'}, true);
        if (!presses.includes(event.type)) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        if (event.type !== 'click') return;
        if (mode === 'collect' && event.ctrlKey) {
            setTimeout(() => pressThrough(nodes[0], event));
            return;
        }
        emit({type:'pick', ...witness(el, false)}, true);
        wander = [];
        if (mode === 'collect') flash(el);
        else globalThis.__studioInspector.mode = '';
    }
    function listen(event) {
        if (['input','change'].includes(event.type)) revision++;
        const mode = globalThis.__studioInspector.mode;
        if (event.type === 'pointermove' && event.isTrusted && (mode === 'record' || picking.includes(mode)))
            follow(event.composedPath().filter(node => node.nodeType === 1));
        if (!mode || !event.isTrusted || pointing.includes(event.type) && !picking.includes(mode)) return;
        if (picking.includes(mode) && (event.type === 'scroll' || event.type === 'mouseout')) {
            if (event.type === 'scroll' || !event.relatedTarget) hover(null);
            return;
        }
        if (event.type === 'scroll') {
            if (mode !== 'record') return;
            clearTimeout(scrollTimer);
            pendingScroll = {content:event.target === document ? null : event.target, time:Date.now()};
            scrollTimer = setTimeout(flushScroll, 140);
            return;
        }
        const nodes = event.composedPath().filter(node => node.nodeType === 1);
        const candidate = nodes.find(node => node.matches(queryable) && meaningful(node)) || nodes[0];
        const activated = ['click','contextmenu','dblclick','pointerdown','pointerup'].includes(event.type) &&
            nodes.find(node => node.matches('a[href],button,[role=link],[role=button]') && meaningful(node));
        const el = candidate && ['heading','img'].includes(roleOf(candidate)) && activated ? activated : candidate;
        if (!el) return;
        if (picking.includes(mode)) {
            if (event.type === 'pointermove') hover(el);
            else choose(event, nodes, el, mode);
            return;
        }
        if (mode !== 'record' && mode !== 'pending') return;
        if (['input','change'].includes(event.type)) {
            if (el.matches('input,textarea,select,[contenteditable=true]')) change(el, event);
            return;
        }
        if (event.type === 'pointerdown') {
            pointer = {el, x:event.clientX, y:event.clientY, at:Date.now()};
            return;
        }
        if (event.type === 'pointerup') {
            if (pointer && !pointer.el.matches('input,textarea,select,[contenteditable=true]')) {
                const x = event.clientX - pointer.x, y = event.clientY - pointer.y;
                if (Math.hypot(x, y) >= 12) {
                    movedAt = Date.now();
                    emit({type:'drag_by', ...describe(pointer.el, roots(), true), x, y, time:pointer.at});
                }
            }
            pointer = null;
            return;
        }
        if (event.type === 'click' && (
            Date.now() - movedAt < 150 ||
            event.detail === 0 && Date.now() - activatedAt < 200 ||
            el.matches('input[type=checkbox],input[type=radio],input[type=file],select,textarea,' +
                'input:not([type=button],[type=submit],[type=reset]),[contenteditable=true]')
        )) return;
        if (event.type === 'keydown' && !['Enter','Escape','Tab'].includes(event.key)) return;
        const metadata = witness(el);
        if (event.type === 'keydown' && metadata.sensitive) return;
        wander = [];
        stood = null;
        if (event.type === 'keydown' && event.key === 'Enter') activatedAt = Date.now();
        emit({type:event.type, ...metadata, pressed:event.type==='keydown' ? event.key : null});
    }
    const callbacks = ['click','contextmenu','dblclick','input','change','keydown','pointerdown','pointerup',...pointing,'scroll'];
    for (const type of callbacks) addEventListener(type, listen, true);
    let activeMode = '';
    globalThis.__studioInspector = {
        get mode() { return activeMode; },
        set mode(value) {
            activeMode = value;
            if (!picking.includes(value)) hover(null);
        },
        scan, objectId, flushScroll, drain:() => queue.splice(0),
        dispose:() => {
            clearTimeout(scrollTimer);
            hover(null);
            observer.disconnect();
            for (const type of callbacks) removeEventListener(type, listen, true);
            delete globalThis.__studioInspector;
        }
    };
})();
