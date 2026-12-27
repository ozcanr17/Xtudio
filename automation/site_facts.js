(() => {
    const has = selector => !!document.querySelector(selector);
    const first = (...values) => values.map(value => typeof value === 'function' ? tried(value) : value).find(Boolean);
    const tried = act => {
        try {
            return act();
        } catch {
            return undefined;
        }
    };
    const version = value => /^\D{0,3}\d[\w.+-]{0,20}/.exec(String(value ?? ''))?.[0] || '';
    const roots = [document];
    let elements = 0;
    const custom = new Set(), sample = [];
    for (const root of roots) for (const node of root.querySelectorAll('*')) {
        elements++;
        if (node.shadowRoot) roots.push(node.shadowRoot);
        else if (node.localName.includes('-')) custom.add(node);
        if (sample.length < 1500) sample.push(node);
    }
    const everywhere = selector => roots.flatMap(root => Array.from(root.querySelectorAll(selector)));
    const keyed = pattern => sample.some(node => Object.keys(node).some(key => pattern.test(key)));
    const sources = Array.from(document.querySelectorAll('script[src],link[href]'), node => node.src || node.href || '');
    const sourced = pattern => sources.some(source => pattern.test(source));
    const classed = pattern => sample.some(node => pattern.test(node.getAttribute('class') || ''));
    const generator = document.querySelector('meta[name=generator i]')?.content?.trim().slice(0, 80) || '';
    const w = window;
    const known = [
        ['React', () => keyed(/^__react(?:Fiber|Container|Props|InternalInstance)\$/) || has('[data-reactroot]'), () => w.React?.version],
        ['Next.js', () => w.__NEXT_DATA__ || w.__next_f || has('#__next'), () => w.next?.version],
        ['Remix', () => w.__remixContext || w.__reactRouterContext],
        ['Gatsby', () => w.___gatsby || has('#___gatsby')],
        ['Preact', () => keyed(/^__k$|^_listeners$/) && w.preact],
        ['Vue', () => w.Vue || has('[data-v-app]') || sample.some(node => node.__vue__ || node.__vue_app__ || node._vnode),
            () => first(() => sample.find(node => node.__vue_app__)?.__vue_app__.version, () => w.Vue?.version)],
        ['Nuxt', () => w.__NUXT__ || w.$nuxt || has('#__nuxt')],
        ['Angular', () => has('[ng-version]') || w.getAllAngularRootElements, () => document.querySelector('[ng-version]')?.getAttribute('ng-version')],
        ['AngularJS', () => w.angular?.version || has('[ng-app],.ng-scope'), () => w.angular?.version?.full],
        ['Svelte', () => w.__svelte || classed(/\bsvelte-[a-z0-9]{5,}/)],
        ['Ember', () => w.Ember || has('.ember-application,.ember-view'), () => w.Ember?.VERSION],
        ['Knockout', () => w.ko?.applyBindings, () => w.ko?.version],
        ['Backbone', () => w.Backbone?.VERSION, () => w.Backbone?.VERSION],
        ['Alpine.js', () => w.Alpine || has('[x-data]'), () => w.Alpine?.version],
        ['htmx', () => w.htmx || has('[hx-get],[hx-post]'), () => w.htmx?.version],
        ['jQuery', () => w.jQuery?.fn, () => w.jQuery?.fn?.jquery],
        ['jQuery UI', () => w.jQuery?.ui, () => w.jQuery?.ui?.version],
        ['jQuery Mobile', () => w.jQuery?.mobile, () => w.jQuery?.mobile?.version],
        ['Bootstrap', () => w.bootstrap?.Modal || w.jQuery?.fn?.modal?.Constructor?.VERSION || sourced(/bootstrap[.\w-]*\.(?:css|js)/i),
            () => w.bootstrap?.Modal?.VERSION || w.jQuery?.fn?.modal?.Constructor?.VERSION],
        ['Material UI', () => classed(/\bMui[A-Z]\w+-/)],
        ['Angular Material', () => has('mat-toolbar,mat-form-field,[mat-button],.mat-app-background')],
        ['Ant Design', () => classed(/\bant-(?:btn|layout|input|menu|table)\b/)],
        ['Dojo', () => w.dojo?.version, () => w.dojo?.version],
        ['Ext JS', () => w.Ext?.versions || w.Ext?.ComponentMgr || w.Ext?.version, () => w.Ext?.getVersion?.()?.version || w.Ext?.version],
        ['YUI', () => w.YUI || w.YAHOO, () => w.YUI?.version || w.YAHOO?.VERSION],
        ['Prototype', () => w.Prototype?.Version, () => w.Prototype?.Version],
        ['MooTools', () => w.MooTools, () => w.MooTools?.version],
        ['GWT', () => w.$gwt_version || Object.keys(w).some(key => key.startsWith('__gwt_')) || has('iframe[id$=__gwt_historyFrame]'), () => w.$gwt_version],
        ['Vaadin', () => w.Vaadin || w.vaadin || has('.v-app,vaadin-app-layout,vaadin-button')],
        ['ZK', () => w.zk?.version, () => w.zk?.version],
        ['Kendo UI', () => w.kendo?.version || has('.k-widget,.k-grid'), () => w.kendo?.version],
        ['Telerik', () => w.$telerik || w.Telerik],
        ['DevExpress', () => w.DevExpress?.VERSION || w.ASPxClientControl || has('.dx-widget,[class*=dxgv]'), () => w.DevExpress?.VERSION],
        ['Syncfusion', () => w.ej?.base || w.ejs || has('.e-control')],
        ['Infragistics', () => w.$?.ig || w.ig_controls || has('.ig-widget,.igg_Control')],
        ['AG Grid', () => has('.ag-root,.ag-root-wrapper')],
        ['PrimeFaces', () => w.PrimeFaces, () => w.PrimeFaces?.VERSION],
        ['RichFaces', () => w.RichFaces],
        ['ICEfaces', () => w.ice?.component || w.icefaces],
        ['JSF', () => has('input[name="javax.faces.ViewState"],input[name="jakarta.faces.ViewState"]')],
        ['Oracle ADF', () => w.AdfPage || w.AdfRichUIPeer || has('[id^="afr::"]')],
        ['Oracle APEX', () => w.apex?.env || has('#wwvFlowForm'), () => w.apex?.env?.APEX_VERSION],
        ['Oracle JET', () => w.oj?.version || has('oj-button,oj-input-text'), () => w.oj?.version],
        ['SAP UI5', () => w.sap?.ui?.getCore || w.sap?.ui?.version, () => w.sap?.ui?.version],
        ['SAP WebGUI', () => has('#webguiPage0,[id^=webgui]') || w.sapUrMapi || has('[ct][lsdata]')],
        ['ASP.NET Web Forms', () => has('#__VIEWSTATE,#__VIEWSTATEGENERATOR') || w.__doPostBack],
        ['ASP.NET MVC', () => has('input[name=__RequestVerificationToken]')],
        ['Blazor', () => w.Blazor || has('script[src*="blazor."]')],
        ['Silverlight', () => has('object[type*=silverlight]')],
        ['SharePoint', () => w._spPageContextInfo, () => w._spPageContextInfo?.webUIVersion],
        ['Dynamics 365', () => w.Xrm],
        ['Power Apps', () => has('#fullscreen-app-host,[data-control-part]') && /powerapps/i.test(location.host)],
        ['Power BI', () => w.powerbi || has('exploration-container,visual-container')],
        ['Salesforce Lightning', () => w.$A?.getComponent || w.Sfdc || has('one-app-nav-bar,lightning-button')],
        ['ServiceNow', () => w.g_ck || w.NOW?.user || has('now-button,sn-polaris-layout')],
        ['Citrix', () => w.Citrix || w.HDX || has('#citrixreceiver,.citrix')],
        ['noVNC', () => has('#noVNC_canvas,#noVNC_container')],
        ['Guacamole', () => w.Guacamole],
        ['Flutter', () => w._flutter || has('flutter-view,flt-glass-pane,flt-scene-host')],
        ['Unity', () => w.createUnityInstance || w.UnityLoader || has('#unity-canvas,#unity-container')],
        ['Three.js', () => w.THREE || w.__THREE__, () => w.THREE?.REVISION || w.__THREE__],
        ['Leaflet', () => w.L?.map && w.L?.version || has('.leaflet-container'), () => w.L?.version],
        ['OpenLayers', () => w.ol?.Map || w.OpenLayers || has('.ol-viewport')],
        ['Google Maps', () => w.google?.maps || has('.gm-style'), () => w.google?.maps?.version],
        ['Mapbox', () => w.mapboxgl || w.maplibregl || has('.mapboxgl-map,.maplibregl-map')],
        ['ArcGIS', () => w.esri || w.$arcgis || has('.esri-view')],
        ['WordPress', () => sourced(/\/wp-(?:content|includes)\//)],
        ['Drupal', () => w.Drupal || w.drupalSettings || has('[data-drupal-selector]')],
        ['Joomla', () => w.Joomla],
        ['Shopify', () => w.Shopify],
        ['Livewire', () => w.Livewire || has('[wire\\:id]')],
        ['Django', () => has('input[name=csrfmiddlewaretoken]')],
        ['Ruby on Rails', () => has('meta[name=csrf-param][content=authenticity_token]')],
        ['Apache Wicket', () => w.Wicket],
        ['WebAssembly', () => sourced(/\.wasm\b/)]
    ];
    const technologies = [];
    for (const [name, found, which] of known) if (tried(found)) technologies.push([name, version(which && tried(which))]);
    const area = innerWidth * innerHeight || 1;
    const inView = node => {
        const box = node.getBoundingClientRect();
        const width = Math.min(box.right, innerWidth) - Math.max(box.left, 0), height = Math.min(box.bottom, innerHeight) - Math.max(box.top, 0);
        return width > 0 && height > 0 && (!node.checkVisibility || node.checkVisibility({checkOpacity:true, checkVisibilityCSS:true})) ? width * height / area : 0;
    };
    const share = nodes => Math.min(100, Math.round(100 * nodes.reduce((total, node) => total + inView(node), 0)));
    const shape = node => {
        const own = Array.from(node.attributes, item => item.name).filter(name => name !== 'class' && name !== 'style').slice(0, 10);
        const classes = String(node.getAttribute('class') || '').split(/\s+/).filter(Boolean).slice(0, 4).map(name => name.slice(0, 40));
        const role = node.getAttribute('role');
        return node.localName + classes.map(name => '.' + name).join('') + own.map(name => '[' + name + (name === 'role' ? '=' + role.slice(0, 30) : '') + ']').join('');
    };
    const line = node => {
        const parts = [];
        for (let item = node; item && parts.length < 4; item = item.parentElement || item.getRootNode().host) parts.unshift(shape(item));
        return parts.join(' > ').slice(0, 400);
    };
    const hollow = node => !node.shadowRoot && !node.firstElementChild && !node.textContent.trim() && inView(node) > .001;
    const suspects = [...Array.from(custom).filter(hollow), ...everywhere('div,section,article,main,span').filter(node => hollow(node)
        && getComputedStyle(node).backgroundImage === 'none' && inView(node) > .005)].slice(0, 8);
    const inspector = globalThis.__studioInspector, missed = inspector?.missed?.() || [];
    if (inspector) inspector.suspects = suspects;
    const covering = [];
    for (const [x, y] of [[.5, .5], [.2, .2], [.8, .2], [.2, .8], [.8, .8]]) {
        let node = document.elementFromPoint(innerWidth * x, innerHeight * y);
        while (node && node !== document.body && !/fixed/.test(getComputedStyle(node).position)) node = node.parentElement || node.getRootNode().host;
        if (node && node !== document.body) covering.push(node);
    }
    const behind = node => everywhere('a[href],button,input,select,textarea').filter(item => !node.contains(item) && inView(item) > 0).length;
    const cover = covering.length > 3 && new Set(covering).size === 1 && inView(covering[0]) > .7 && behind(covering[0]) > 2 ? covering[0] : null;
    const plugins = everywhere('embed,object,applet').filter(node => inView(node) > .02);
    const framed = everywhere('iframe,frame').map(node => ({
        sandbox:node.hasAttribute('sandbox') && !node.sandbox.contains('allow-scripts'), shown:inView(node) > 0,
        host:tried(() => new URL(node.src, location.href).host) || ''}));
    const navigation = performance.getEntriesByType?.('navigation')?.[0];
    const captcha = /recaptcha|hcaptcha|challenges\.cloudflare\.com|turnstile|arkoselabs|funcaptcha|geetest/i;
    const addresses = [...sources, ...everywhere('iframe[src]').map(node => node.src)];
    return {
        technologies, generator, elements, roots:roots.length - 1, custom:custom.size,
        language:(document.documentElement.lang || '').slice(0, 20), charset:document.characterSet, type:document.contentType,
        quirks:document.compatMode === 'BackCompat', state:document.readyState, status:navigation?.responseStatus || 0,
        protocol:navigation?.nextHopProtocol || '', busy:everywhere('[aria-busy=true],[class*=spinner],[class*=loading],[class*=loader]').some(node => inView(node) > 0
            && (node.ariaBusy === 'true' || node.getAnimations({subtree:true}).some(item => item.playState === 'running' && item.effect?.getTiming().iterations === Infinity))),
        window:[innerWidth, innerHeight], scale:devicePixelRatio,
        forms:document.forms.length, inputs:everywhere('input:not([type=hidden]),select,textarea').length,
        password:everywhere('input[type=password]').some(node => inView(node) > 0),
        canvas:everywhere('canvas').length, canvas_share:share(everywhere('canvas')),
        video:everywhere('video').length, plugins:plugins.map(node => (node.type || node.localName).slice(0, 60)), frames:framed,
        closed:suspects.map(line), missed:missed.length, samples:missed.slice(0, 12).map(line), cover:cover ? line(cover) : '',
        captcha:captcha.exec(addresses.join('\n'))?.[0]?.toLowerCase() || '',
        virtual:has('.ag-body-viewport,cdk-virtual-scroll-viewport,[data-virtuoso-scroller],.ReactVirtualized__Grid,.k-virtual-content,.dx-virtual-row,.sapUiTableVScr,.slick-viewport,.ui-grid-viewport,.MuiDataGrid-virtualScroller,.x-grid-item-container')
    };
})()
