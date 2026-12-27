(() => {
    if (globalThis.__rpaStudioCookieNotices) return;
    globalThis.__rpaStudioCookieNotices = true;

    const known = [
        '#sp-cc-rejectall-link', '#onetrust-reject-all-handler',
        '#CybotCookiebotDialogBodyButtonDecline', '#didomi-notice-disagree-button',
        'button[data-testid="uc-deny-all-button"]', '.cky-btn-reject', '.cmplz-btn.cmplz-deny', '#cookiescript_reject',
        '.osano-cm-denyAll', '.cc-btn.cc-deny', '#tarteaucitronAllDenied2', '.fc-cta-do-not-consent', '.iubenda-cs-reject-btn',
        '#axeptio_btn_dismiss', '#truste-consent-required', '.qc-cmp2-summary-buttons button[mode="secondary"][aria-label*="DISAGREE"]'
    ].join(',');
    const holder = /cookie|consent|gdpr|kvkk|cerez|çerez|cmp-|privacy-(banner|notice)|sp_message/i;
    const refusal = new RegExp('^(' + [
        '(tümünü|tumunu|hepsini|tüm çerezleri|çerezleri|isteğe bağlı olanları)? ?(reddet|geri çevir)', 'reddediyorum', 'kabul etmiyorum',
        '(yalnızca|sadece) (gerekli|zorunlu)( olan)?( çerezler)?(i|e izin ver|i kabul et)?', '(gerekli|zorunlu) çerezleri kabul et',
        '(reject|decline|refuse|deny)( all| optional| non-essential| additional)?( cookies)?', 'i (do not accept|decline|disagree)', 'disagree',
        '(use |accept |allow )?(only )?(strictly )?(necessary|essential|required)( cookies)?( only)?', 'continue without accepting',
        '(alle )?(cookies )?ablehnen', '(tout|tous) refuser', 'refuser tout', 'continuer sans accepter', 'rechazar( todo| todas)?', 'rifiuta( tutto| tutti)?'
    ].join('|') + ')$', 'i');
    const words = element => (element.innerText || element.value || element.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ');
    const shown = element => !element.matches(':disabled,[aria-disabled=true],[hidden]') && element.getClientRects().length && getComputedStyle(element).visibility === 'visible';
    const marked = element => {
        for (let item = element; item && item !== document.body; item = item.parentElement || item.getRootNode().host) {
            if (item === document.documentElement) break;
            if (holder.test(`${item.id} ${typeof item.className === 'string' ? item.className : ''} ${item.getAttribute('aria-label') || ''} ${item.localName}`)) return true;
        }
        return globalThis !== globalThis.top && holder.test(location.href);
    };
    const roots = () => [document, ...[...document.querySelectorAll('body > *')].flatMap(item => [item, ...item.children]).map(item => item.shadowRoot).filter(Boolean)];
    const find = () => {
        for (const root of roots()) {
            const reject = [...root.querySelectorAll(known)].find(shown) ||
                [...root.querySelectorAll('button,[role=button],input[type=button],input[type=submit],a')].find(item => words(item).length < 50 && refusal.test(words(item)) && shown(item) && marked(item));
            if (reject) return reject;
        }
    };
    let waiting = 0;
    const check = () => {
        waiting = 0;
        const reject = find();
        if (!reject) return;
        observer.disconnect();
        clearTimeout(deadline);
        reject.click();
    };
    const observer = new MutationObserver(() => { waiting ||= setTimeout(check, 60); });
    const deadline = setTimeout(() => observer.disconnect(), 20000);
    observer.observe(document, {subtree: true, childList: true, attributes: true,
                                attributeFilter: ['hidden', 'style', 'class', 'disabled', 'aria-disabled']});
    check();
    document.addEventListener('DOMContentLoaded', check, {once: true});
})();
