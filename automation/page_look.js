el => {
    const page = el.ownerDocument, turkish = /[\u011f\u0131\u015f\u011e\u0130\u015e]/g;
    const fleeting = /(?:^|[-_])(?:active|disabled|hover|focus|focused|open|opened|closed|selected|current|show|shown|hidden|visible|loading|loaded|lock|pressed|checked|collapsed|expanded|animate|animated)(?:$|[-_])/;
    const known = page.__studioSpeech;
    const speech = known && performance.now() - known.at < 1500 ? known.said : (() => {
        const walker = page.createTreeWalker(page.body || page.documentElement, NodeFilter.SHOW_TEXT);
        let text = '';
        for (let node; text.length < 8000 && (node = walker.nextNode());)
            if (!/^(?:script|style|noscript|template)$/.test(node.parentElement?.localName)) text += node.data.replace(/[^\p{L}]/gu, '');
        const share = text.length ? (text.match(turkish) || []).length / text.length : 0;
        const said = text.length < 200 ? '' : share > .02 ? 'tr' : share < .001 ? 'other' : '';
        page.__studioSpeech = {said, at:performance.now()};
        return said;
    })();
    const peers = Array.from(el.parentNode?.children || []).filter(node => node.localName === el.localName);
    const drawn = Array.from(el.querySelectorAll('path[d],use,img[src]'), node =>
        node.getAttribute('d') || node.getAttribute('href') || node.getAttribute('xlink:href') || node.getAttribute('src')).join('|');
    let icon = 0;
    for (const letter of drawn.slice(0, 2000)) icon = (icon * 31 + letter.codePointAt(0)) | 0;
    return {lang:(page.documentElement.lang || '').toLowerCase().split(/[-_]/)[0], speech, tag:el.localName, role:el.getAttribute('role') || '',
        classes:Array.from(el.classList).filter(name => /^[a-z]+(?:[-_]{1,2}[a-z]+)*$/i.test(name) && !fleeting.test(name)).sort(),
        turn:peers.indexOf(el), total:peers.length, icon};
}
