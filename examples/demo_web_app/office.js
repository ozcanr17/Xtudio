(() => {
    const h = React.createElement, {useState, useEffect, useRef} = React;
    const route = new URLSearchParams(location.search).get('yol') || '';
    const loads = Number(sessionStorage.loads || 0) + 1;
    sessionStorage.loads = loads;
    const places = [['Depo', 120, 70], ['Garaj', 260, 150], ['Liman', 390, 60]];
    const pages = [['siparis', 'Siparişler'], ['musteri', 'Müşteriler'], ['harita', 'Harita'], ['kamera', 'Kamera']];

    function Window({title, level = 0, onClose, children}) {
        return h(React.Fragment, null,
            h('div', {className:'shade', style:{zIndex:50 + level * 20}}),
            h('div', {className:'win', style:{zIndex:60 + level * 20, left:300 + level * 60, top:110 + level * 70, width:360 - level * 70}},
                h('div', {className:'bar'}, h('span', null, title), h('span', {className:'x', onClick:onClose}, '×')),
                h('div', {className:'body'}, children)));
    }

    function Orders({orders, setOrders, say}) {
        const [open, setOpen] = useState(null), [asking, setAsking] = useState(false), [name, setName] = useState('');
        const row = orders.find(item => item[0] === open);
        const close = () => { setOpen(null); setAsking(false); };
        return h('div', null, h('h2', null, 'Siparişler'),
            h('table', null, h('tbody', null, h('tr', null, h('th', null, 'No'), h('th', null, 'Ürün'), h('th')),
                orders.map(item => h('tr', {key:item[0]}, h('td', null, item[0]), h('td', null, item[1]),
                    h('td', null, h('button', {onClick:() => { setOpen(item[0]); setName(item[1]); }}, 'Düzenle')))))),
            row && h(Window, {title:'Sipariş ' + open, onClose:close},
                h('label', null, 'Ürün ', h('input', {value:name, onChange:event => setName(event.target.value)})),
                h('button', {onClick:() => { setOrders(orders.map(item => item === row ? [open, name] : item)); close(); say('Sipariş kaydedildi'); }}, 'Kaydet'),
                h('button', {onClick:() => setAsking(true)}, 'Sil')),
            asking && h(Window, {title:'Emin misin?', level:1, onClose:() => setAsking(false)}, h('span', null, 'Sipariş silinecek.'),
                h('button', {onClick:() => { setOrders(orders.filter(item => item !== row)); close(); say('Sipariş silindi'); }}, 'Evet'),
                h('button', {onClick:() => setAsking(false)}, 'Hayır')));
    }

    function Customers() {
        const [open, setOpen] = useState(false), [name, setName] = useState(''), [city, setCity] = useState('Ankara'), [saved, setSaved] = useState('');
        return h('div', null, h('h2', null, 'Müşteriler'), h('input', {placeholder:'Müşteri ara'}),
            h('button', {onClick:() => setOpen(true)}, 'Yeni müşteri'), h('p', {id:'customers'}, saved),
            open && h(Window, {title:'Müşteri bilgileri', onClose:() => setOpen(false)},
                h('label', null, 'Ad ', h('input', {value:name, onChange:event => setName(event.target.value)})),
                h('label', null, 'Şehir ', h('select', {value:city, onChange:event => setCity(event.target.value)}, h('option', null, 'Ankara'), h('option', null, 'İzmir'))),
                h('button', {onClick:() => { setSaved(name + ' · ' + city); setOpen(false); }}, 'Kaydet')));
    }

    function Drawn({pick}) {
        const surface = useRef();
        useEffect(() => {
            const paint = surface.current.getContext('2d');
            paint.fillStyle = '#d8d3ee';
            paint.fillRect(0, 0, 480, 220);
            for (const [, x, y] of places) {
                paint.beginPath();
                paint.arc(x, y, 11, 0, Math.PI * 2);
                paint.fillStyle = '#639';
                paint.fill();
            }
        }, []);
        return h('canvas', {ref:surface, width:480, height:220, onClick:event => {
            const box = surface.current.getBoundingClientRect();
            const found = places.find(([, x, y]) => Math.hypot(event.clientX - box.left - x, event.clientY - box.top - y) <= 11);
            pick('Çizim', found ? found[0] : 'boş yer');
        }});
    }

    function Maps() {
        const [picked, setPicked] = useState(''), [zoom, setZoom] = useState(5);
        const pick = (kind, name) => setPicked(kind + ': ' + name);
        return h('div', null, h('h2', null, 'Harita'),
            h('div', {className:'map', id:'pins'},
                places.map(([name, x, y], index) => h('div', {key:name, className:'pin', style:{left:x, top:y}, title:index < 2 ? name : undefined, onClick:() => pick('İğne', name)})),
                h('div', {className:'zoom'}, h('div', {className:'x', title:'Yakınlaştır', onClick:() => setZoom(zoom + 1)}, '+'), h('div', {className:'x', title:'Uzaklaştır', onClick:() => setZoom(zoom - 1)}, '−'), h('span', null, zoom)),
                picked && h('div', {className:'balloon', id:'balloon'}, h('span', null, picked), h('span', {className:'x', onClick:() => setPicked('')}, ' ×'))),
            h('div', {className:'map', id:'shapes'}, h('svg', {width:480, height:220},
                places.map(([name, x, y], index) => h('circle', {key:name, cx:x, cy:y, r:11, fill:'#36c', onClick:() => pick('Şekil', name)}, index < 2 && h('title', null, name))),
                h('path', {d:'M20 130 L20 200 L110 200 L110 185 L35 185 L35 130 Z', fill:'#c80', style:{cursor:'pointer'}, onClick:() => pick('Bölge', 'Kıyı')}, h('title', null, 'Kıyı')))),
            h('div', {className:'map', id:'drawn'}, h(Drawn, {pick})));
    }

    function Camera() {
        const view = useRef(), [turn, setTurn] = useState('Orta'), [clock, setClock] = useState('');
        useEffect(() => {
            const surface = document.createElement('canvas'), paint = surface.getContext('2d');
            surface.width = 320;
            surface.height = 180;
            let step = 0;
            const timer = setInterval(() => {
                paint.fillStyle = '#123';
                paint.fillRect(0, 0, 320, 180);
                paint.fillStyle = '#fc3';
                paint.fillRect(step++ * 4 % 320, 70, 40, 40);
                setClock(new Date().toLocaleTimeString('tr'));
            }, 100);
            view.current.srcObject = surface.captureStream(10);
            view.current.play().catch(() => {});
            return () => clearInterval(timer);
        }, []);
        return h('div', null, h('h2', null, 'Kamera'), h('div', {className:'camera'}, h('video', {ref:view, muted:true, 'aria-label':'Kapı kamerası'}),
            h('div', {className:'aim'}, ['Sol', 'Sağ'].map(name => h('button', {key:name, onClick:() => setTurn(name)}, name)))),
            h('p', {id:'turn'}, turn), h('p', null, clock));
    }

    function App() {
        const [page, setPage] = useState(''), [busy, setBusy] = useState(false), [toast, setToast] = useState('');
        const [orders, setOrders] = useState([['1001', 'Defter'], ['1002', 'Kalem'], ['1003', 'Silgi']]);
        const [note, setNote] = useState(''), [kept, setKept] = useState(''), [calendar, setCalendar] = useState(false);
        const say = text => { setToast(text); setTimeout(() => setToast(''), 2500); };
        const go = name => {
            if (route === 'hash') history.pushState({}, '', '#/' + name);
            if (route === 'path') history.pushState({}, '', '/ofis/' + name);
            setBusy(true);
            setTimeout(() => { setPage(name); setBusy(false); }, 350);
        };
        const body = {siparis:() => h(Orders, {orders, setOrders, say}), musteri:() => h(Customers), harita:() => h(Maps), kamera:() => h(Camera)}[page];
        return h(React.Fragment, null,
            h('div', {className:'top'}, h('b', null, 'Ofis'), h('span', null, 'Açılış: ', h('span', {id:'loads'}, loads))),
            h('div', {className:'left'}, pages.map(([key, name]) => h('div', {key, className:'item', onClick:() => go(key)}, name))),
            h('div', {className:'middle'}, body ? body() : h('h2', null, 'Hoş geldin'), busy && h('div', {className:'wait'}, 'Yükleniyor')),
            h('div', {className:'right'}, h('h3', null, 'Hızlı işlemler'), h('input', {placeholder:'Not yaz', value:note, onChange:event => setNote(event.target.value)}),
                h('button', {onClick:() => setKept(note)}, 'Kaydet'), h('p', {id:'kept'}, kept), h('button', {onClick:() => setCalendar(true)}, 'Takvimi aç')),
            calendar && h(Window, {title:'Takvim', onClose:() => setCalendar(false)}, h('iframe', {title:'Takvim çizelgesi', style:{border:0, height:90},
                srcDoc:'<button onclick="this.textContent=\'Seçildi\'">Bugünü seç</button>'})),
            toast && h('div', {className:'toast'}, toast));
    }
    ReactDOM.createRoot(document.getElementById('root')).render(h(App));
})();
