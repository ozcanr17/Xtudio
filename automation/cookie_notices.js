(() => {
    if (globalThis.__rpaStudioCookieNotices) return;
    globalThis.__rpaStudioCookieNotices = true;

    const buttons = [
        '#sp-cc-rejectall-link', '#onetrust-reject-all-handler',
        '#CybotCookiebotDialogBodyButtonDecline', '#didomi-notice-disagree-button',
        'button[data-testid="uc-deny-all-button"]'
    ].join(',');
    const check = () => {
        const reject = Array.from(document.querySelectorAll(buttons)).find(button =>
            !button.matches(':disabled,[aria-disabled=true],[hidden]') && button.getClientRects().length &&
            getComputedStyle(button).visibility === 'visible');
        if (!reject) return;
        observer.disconnect();
        clearTimeout(deadline);
        reject.click();
    };
    const observer = new MutationObserver(check);
    const deadline = setTimeout(() => observer.disconnect(), 20000);
    observer.observe(document, {subtree:true, childList:true, attributes:true,
                                attributeFilter:['hidden','style','class','disabled','aria-disabled']});
    check();
})();
