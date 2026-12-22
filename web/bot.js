'use strict';
const byId = id => document.getElementById(id);
const show = (id, yes) => { byId(id).hidden = !yes; };
const write = (id, text) => { byId(id).textContent = text; };
function element(tag, label, cls) {
  const item = document.createElement(tag);
  if (label != null) item.textContent = label;
  if (cls) item.className = cls;
  return item;
}

const signals = {
  BREAKOUT: ['Utbrott', 'Aktien stängde över motståndet med hög volym och gick bättre än jämförelsen under 20 handelsdagar.'],
  WATCH: ['Nära utbrott', 'Aktien stängde högst 5 % under motståndet. Den har ännu inte stängt över nivån.'],
  FAILED: ['Återfall', 'Dagen efter utbrottet stängde aktien på eller under den tidigare utbrottsnivån. Utbrottet höll inte.'],
  TOO_LATE: ['För sent', 'Aktien stängde mer än 10 % över motståndet. Rörelsen har redan passerat botens gräns för tidiga utbrott.'],
  REJECT: ['Avvakta', 'Aktien uppfyller inte kraven för ett bekräftat utbrott.'],
  ERROR: ['Data saknas'], LOADING: ['Hämtar'], IDLE: ['Ej skannad']
};
const errorTexts = {
  BAD_INPUT: 'Kontrollera uppgifterna och försök igen.',
  BAD_SYMBOL: 'Skriv en aktiesymbol med bokstäver, siffror, punkt eller bindestreck.',
  SE_KEY: 'Svenska dagskurser är inte anslutna. Läs in en egen CSV-fil eller konfigurera Twelve Data för Stockholm på servern.',
  ACCESS: 'Källan ger inte åtkomst till den här serien. Du kan läsa in en egen CSV-fil.',
  NETWORK: 'Datakällan svarade inte i tid. Försök igen senare.',
  LIMIT: 'Datakällans anropsgräns har nåtts. Försök igen senare.',
  NOT_FOUND: 'Ingen serie hittades. Kontrollera aktiesymbolen och vald marknad.',
  PROVIDER: 'Datakällan är tillfälligt otillgänglig. Försök igen senare.',
  FORMAT: 'Kursserien har ogiltiga värden eller saknar pris eller volym.',
  MISMATCH: 'Symbol, handelsplats eller valuta kunde inte bekräftas, eller så innehöll serien ersättningsvärden.',
  DATE: 'Serien innehåller en ogiltig dag, en dubblett eller ett framtida datum.',
  SHORT: 'Det behövs minst 30 tidigare handelsdagar med matchande uppgifter.',
  STALE: 'Den senaste gemensamma handelsdagen är äldre än fyra kalenderdagar. Ingen ny signal visas.',
  GAP: 'Det saknas handelsdagar i kursserien. Ingen ny signal visas.',
  UNALIGNED: 'Senaste kursen saknar ett matchande jämförelsedatum. Försök senare.',
  JUMP: 'En stor kursförändring kan bero på en split. Kontrollera justerade kurser innan du tolkar signalen.',
  LIST: 'Högst åtta olika aktier och 500 CSV-rader per aktie.',
  SIZE: 'Filen får vara högst 200 kB.',
  CSV: 'Kontrollera CSV-filens kolumner, datarader och avgränsare.',
  INTERNAL: 'Analysen kunde inte genomföras. Försök igen senare.'
};
const message = code => errorTexts[code] || errorTexts.INTERNAL;
const key = 'kursraket.bot.v1';
const defaults = ['US:NVDA', 'US:AAPL', 'US:AMD', 'US:MSFT'];
const valid = id => typeof id === 'string' && /^(US|SE):[A-Z0-9][A-Z0-9.-]{0,17}$/.test(id);
let saved;
try { saved = JSON.parse(localStorage.getItem(key)); } catch {}
let watch = Array.isArray(saved?.watch) ? [...new Set(saved.watch.filter(valid))].slice(0,8) : defaults.slice();
let log = Array.isArray(saved?.log) ? saved.log.filter(row =>
  row && valid(row.id) && Object.hasOwn(signals, row.signal) && typeof row.date === 'string'
  && Number.isFinite(Date.parse(row.date))).slice(0,50) : [];
const last = new Map();
for (const row of log) if (!last.has(row.id)) last.set(row.id, row);
let online = new Map(), imported = null, selected = watch[0];
let busy = false, editing = false, expanded = false, period = 30, lastAttempt = 0, checked = null;
const alertsAvailable = () => 'Notification' in window && window.isSecureContext;
byId('auto').checked = saved?.auto !== false;
byId('alerts').checked = alertsAvailable() && Notification.permission === 'granted' && saved?.alerts === true;
byId('alerts').disabled = !alertsAvailable();
if (!alertsAvailable()) write('alert-info', 'Den här webbläsaren saknar stöd. Se historiken nedan.');

function save() {
  try {
    localStorage.setItem(key, JSON.stringify({
      watch, log, auto: byId('auto').checked, alerts: byId('alerts').checked
    }));
  } catch {
    show('warning', true);
    write('warning', 'Webbläsaren kunde inte spara dina ändringar. De gäller tills du stänger sidan.');
  }
}
function record(rows) {
  const changed = [];
  for (const {id, signal, date} of rows) {
    if (!signal) continue;
    const prev = last.get(id);
    if (prev?.signal === signal) continue;
    const event = {id, signal, date, old: prev?.signal};
    last.set(id, event);
    log.unshift(event);
    if (prev) changed.push(id.slice(3) + ' · ' + signals[signal][0]);
  }
  log = log.slice(0,50);
  save();
  if (changed.length && byId('alerts').checked && alertsAvailable() && Notification.permission === 'granted') {
    try {
      new Notification('Kursraket · Ändrad signal', {body: changed.join('\n'), tag: 'kursraket-signal'});
    } catch {
      byId('alerts').checked = false;
      write('alert-info', 'Aviseringar stöds inte här. Se historiken nedan.');
      save();
    }
  }
}

const fmt = (n, dec = 2, signed = false) => n.toLocaleString('sv-SE', {
  maximumFractionDigits: dec, minimumFractionDigits: dec, signDisplay: signed ? 'exceptZero' : 'auto'
});
const prettyDate = (str, year = false) => new Date(str + 'T12:00:00Z').toLocaleDateString('sv-SE',
  {day:'numeric', month:'short', year: year ? 'numeric' : undefined, timeZone:'UTC'});
const venue = id => id.startsWith('SE:') ? 'Sverige' : 'USA';
const activeData = () => imported || online;
const ids = () => imported ? [...imported.keys()] : watch;
function badge(code) {
  const label = element('span', signals[code][0], 'badge');
  label.dataset.state = code;
  return label;
}
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const use = document.createElementNS(svg.namespaceURI, 'use');
  use.setAttribute('href', '#' + name);
  svg.append(use);
  return svg;
}
function avatar(item, id) {
  const colors = [['#233a34','#95f2cf'], ['#313148','#c9bcff'], ['#23344a','#9ccaff'],
                  ['#3b2b31','#ffacaa'], ['#373326','#f9d785'], ['#2b363f','#cfdee8']];
  const index = [...id].reduce((n,c) => n + c.charCodeAt(0),0) % colors.length;
  item.style.setProperty('--tile', colors[index][0]);
  item.style.setProperty('--letter', colors[index][1]);
  item.textContent = id[3];
  item.setAttribute('aria-hidden', 'true');
}
function list() {
  const items = ids();
  const data = activeData();
  const archive = !!imported;
  const rows = byId('rows');
  rows.replaceChildren();
  write('amount', archive ? String(items.length) : items.length + ' / 8');
  show('edit-list', !archive && !!items.length);
  byId('edit-list').disabled = busy;
  byId('edit-list').querySelector('span').textContent = editing ? 'Klar' : 'Ändra';
  show('add-inline', !archive && items.length < 8);
  show('open-add', !archive);
  byId('open-add').disabled = busy || items.length >= 8;
  byId('add-inline').disabled = busy;
  byId('import').disabled = busy;
  show('scan', !archive);
  show('return', archive);
  byId('scan').disabled = !items.length || busy;
  byId('scan').classList.toggle('busy', busy);
  show('controls', !archive);
  show('history', !archive);
  write('page-title', archive ? 'Historisk analys' : 'Min bevakning');
  write('list-title', archive ? 'Aktier i filen' : 'Aktier');
  write('mode', archive ? 'CSV' : 'Dagsdata');
  const errors = [...data.values()].filter(r => r.error).length;
  byId('mode').classList.toggle('off', !!errors || !items.length || !data.size);
  if (archive) write('status', 'Historiska signaler · Inga aviseringar');
  else if (busy) write('status', 'Skannar ' + items.length + ' aktier…');
  else if (!items.length) write('status', 'Listan är tom');
  else if (!checked) write('status', 'Tryck på Skanna nu');
  else write('status', (errors === items.length ? 'Försök ' : 'Kontrollerad ') +
    checked.toLocaleTimeString('sv-SE',{hour:'2-digit',minute:'2-digit'}) +
    (errors ? ' · ' + errors + ' utan data' : ''));
  for (const id of items) {
    const row = element('div', null, 'stock-line');
    const btn = element('button', null, 'stock');
    btn.setAttribute('aria-pressed', String(id === selected));
    const mark = element('span', null, 'avatar');
    avatar(mark, id);
    const name = element('span', null, 'name');
    const item = data.get(id);
    const state = item?.signal || (item?.error ? 'ERROR' : busy ? 'LOADING' : 'IDLE');
    name.append(element('b', id.slice(3)), element('small', venue(id) +
      (item?.date ? ' · ' + prettyDate(item.date, archive) : '')));
    btn.append(mark, name, badge(state));
    btn.onclick = () => {
      selected = id;
      for (const el of rows.querySelectorAll('.stock')) el.setAttribute('aria-pressed', String(el === btn));
      detail();
      if (matchMedia('(max-width:790px)').matches) {
        byId('detail').focus({preventScroll:true});
        byId('detail').scrollIntoView({block:'start'});
      }
    };
    row.append(btn);
    if (editing && !busy) {
      const remove = element('button', null, 'remove quiet');
      remove.setAttribute('aria-label', 'Ta bort ' + id.slice(3));
      remove.append(icon('close'));
      remove.onclick = () => {
        watch = watch.filter(v => v !== id);
        online.delete(id);
        if (selected === id) selected = watch[0];
        if (!watch.length) editing = false;
        save(); render();
      };
      row.append(remove);
    }
    rows.append(row);
  }
  if (!items.length) rows.append(element('p','Lägg till en symbol för att börja.', 'event'));
}
function historyView() {
  const events = byId('events');
  events.replaceChildren();
  write('log-count', String(log.length));
  show('show-log', log.length > 3);
  write('show-log', expanded ? 'Visa färre' : 'Visa alla');
  if (!log.length) events.append(element('p','Första signalen och varje ändring visas här.', 'event'));
  for (const event of log.slice(0, expanded ? 50 : 3)) {
    const row = element('div', null, 'event');
    const from = event.old && Object.hasOwn(signals, event.old) ? signals[event.old][0] + ' →' : 'Första signal';
    row.append(element('b',event.id.slice(3) + ' · ' + venue(event.id)),element('span',from),
      badge(event.signal),element('time', 'Handelsdag ' + prettyDate(event.date,true)));
    events.append(row);
  }
}

function detail() {
  const r = activeData().get(selected);
  show('unavailable', !r?.signal);
  show('analysis', !!r?.signal);
  if (!r?.signal) {
    const box = byId('unavailable');
    const title = !selected ? 'Din lista är tom' : selected.slice(3) + ' · ' + venue(selected);
    let explanation = !selected ? 'Lägg till en aktiesymbol eller läs in en CSV-fil.' :
      busy ? 'Hämtar avslutade handelsdagar och beräknar signalen…' : 'Tryck på Skanna nu för att starta.';
    if (r?.error) explanation = message(r.error);
    box.replaceChildren(icon(busy ? 'refresh' : 'pulse'),element('h2', title),element('p', explanation));
    if (!busy) {
      const action = element('button', !selected ? 'Lägg till aktie' :
        (imported || r?.error === 'SE_KEY') ? 'Välj CSV-fil' : 'Skanna nu', 'primary');
      action.onclick = !selected ? openAdd : (imported || r?.error === 'SE_KEY') ? openCSV : run;
      box.append(action);
    }
    return;
  }
  avatar(byId('logo'), r.id);
  write('symbol', r.id.slice(3));
  write('instrument-meta', venue(r.id) + ' · ' + prettyDate(r.date,true) + (r.historical ? ' · CSV' : ''));
  byId('badge').dataset.state = r.signal;
  write('badge', signals[r.signal][0]);
  let reasoning = signals[r.signal][1];
  if (r.signal === 'REJECT') {
    if (r.distance < -5) reasoning = 'Stängningen ligger mer än 5 % under motståndet. Aktien är utanför bevakningsintervallet.';
    else if (r.distance > 0) reasoning = 'Kursen passerade motståndet. Boten kräver också minst 1,5 gånger snittvolymen och positiv relativ styrka.';
  }
  write('reason',reasoning);
  write('distance',fmt(r.distance,2,true) + ' %');
  write('volume',fmt(r.volume) + '×');
  write('strength',fmt(r.strength,2,true) + ' pp');
  byId('strength').className = r.strength > 0 ? 'positive' : r.strength < 0 ? 'negative' : '';
  write('chart-name','Relativ styrka mot ' + r.benchmark);
  write('risk','Dagsvolatilitet ' + fmt(r.volatility) + ' %. ' +
    (r.risk > 0 ? 'Modellens riskavstånd från stängning är ' + fmt(r.risk) +
      ' %. Två gånger den risken (2R) motsvarar ' + fmt(r.twoR) + ' %. Det är ett räkneexempel.' :
      'Inget riskexempel för den här signalen.'));
  write('basis','Volymen jämförs med föregående 20 handelsdagars snitt. Relativ styrka är skillnaden i avkastning över 20 handelsdagar i procentenheter (pp).' +
    (r.benchmark === 'EWD' ? ' EWD är en USA-handlad Sverigefond i USD. Valuta och olika stängningstider kan påverka resultatet.' : ''));
  write('source', r.source + (r.historical ? ' · Historisk fil' : ' · Fördröjda dagsdata'));
  drawChart();
}

function drawChart() {
  const item = activeData().get(selected);
  const chart = byId('chart');
  if (!item?.signal || !chart.clientWidth) return;
  const pts = item.series.slice(-period);
  const values = pts.map(p => p[1]);
  const w = chart.clientWidth, h = chart.clientHeight;
  const left = 5, right = w - (Math.max(...values.map(Math.abs)) >= 100 ? 59 : 45);
  const top = 14, bottom = h - 26;
  const min = Math.min(0,...values), max = Math.max(0,...values);
  const step = Math.max(.25, Math.ceil((max-min) * 2.5) / 10);
  const lo = Math.floor(min/step) * step;
  const hi = Math.max(lo + step*4, Math.ceil(max/step)*step);
  const x = i => left + i * (right - left) / Math.max(1,pts.length-1);
  const y = n => top + (hi-n) / (hi-lo) * (bottom-top);
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 ' + w + ' ' + h);
  svg.setAttribute('aria-hidden','true');
  function add(tag, props, parent=svg) {
    const child = document.createElementNS(svg.namespaceURI,tag);
    for (const [k,v] of Object.entries(props)) child.setAttribute(k,v);
    parent.append(child);
    return child;
  }
  const color = values.at(-1) < 0 ? '#ff9195' : '#68efc1';
  const grad = add('linearGradient',{id:'shade',x1:0,x2:0,y1:0,y2:1},add('defs',{}));
  add('stop',{offset:'0%', 'stop-color':color, 'stop-opacity':.23},grad);
  add('stop',{offset:'100%', 'stop-color':color, 'stop-opacity':.01},grad);
  for (let k=0; k<=Math.round((hi-lo)/step); k++) {
    const v = lo + k*step, zero = Math.abs(v)<.00001;
    add('line',{x1:left,x2:right,y1:y(v),y2:y(v),stroke:zero ? '#50616d' : '#293740',
                'stroke-width':1, 'stroke-dasharray':zero ? '4 4' : '2 5'});
    add('text',{x:w-1,y:y(v)+4,fill:'#a2b3bf','text-anchor':'end'}).textContent =
      (zero ? 0 : v).toLocaleString('sv-SE',{maximumFractionDigits:2});
  }
  const ticks = w < 420 ? 3 : 5;
  for (let k=0; k<ticks; k++) {
    const i = Math.round(k*(pts.length-1)/(ticks-1));
    add('text',{x:x(i),y:h-4,fill:'#a2b3bf','text-anchor':k===0?'start':k===ticks-1?'end':'middle'})
      .textContent = prettyDate(pts[i][0]);
  }
  const path = values.map((value,i) => (i?'L':'M') + x(i) + ' ' + y(value)).join(' ');
  add('path',{d:path + ' L' + right + ' ' + bottom + ' L' + left + ' ' + bottom + ' Z',fill:'url(#shade)'});
  add('path',{d:path,stroke:color, 'stroke-width':2.3});
  const cursor = add('line',{y1:top,y2:bottom,stroke:'#6f838e','stroke-width':1,'stroke-dasharray':'3 3'});
  const dot = add('circle',{r:4.7, fill:color,stroke:'#10191f','stroke-width':2});
  chart.replaceChildren(svg);
  let current = pts.length-1;
  const moveCursor = i => {
    current = Math.max(0,Math.min(pts.length-1,i));
    dot.setAttribute('cx',x(current));
    dot.setAttribute('cy',y(values[current]));
    cursor.setAttribute('x1',x(current));
    cursor.setAttribute('x2',x(current));
    const label = prettyDate(pts[current][0]) + ' · ' + fmt(values[current],2,true) + ' pp';
    write('readout',label);
    chart.setAttribute('aria-label','Relativ styrka över 20 dagar. ' + label + '. Använd piltangenterna för fler datum.');
  };
  moveCursor(current);
  chart.onpointermove = chart.onpointerdown = event => {
    const pointer = event.clientX - chart.getBoundingClientRect().left;
    moveCursor(Math.round((pointer-left)/(right-left)*(pts.length-1)));
  };
  chart.onpointerleave = () => moveCursor(pts.length-1);
  chart.onkeydown = e => {
    if (['ArrowLeft','ArrowRight'].includes(e.key)) {
      e.preventDefault();
      moveCursor(current+(e.key==='ArrowRight' ? 1 : -1));
    }
  };
  for (const btn of document.querySelectorAll('[data-period]')) {
    btn.setAttribute('aria-pressed',String(Number(btn.dataset.period)===period));
    btn.textContent = Math.min(item.series.length, Number(btn.dataset.period)) + ' d';
    btn.parentElement.hidden = item.series.length <= 10;
  }
}
new ResizeObserver(drawChart).observe(byId('chart'));
for (const btn of document.querySelectorAll('[data-period]')) {
  btn.onclick = () => { period = Number(btn.dataset.period); drawChart(); };
}
function render() { list(); detail(); historyView(); }

async function request(payload) {
  const ctl = new AbortController();
  const timeout = setTimeout(() => ctl.abort(),35000);
  try {
    const res = await fetch('/api/bot', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify(payload), cache:'no-store', signal:ctl.signal});
    const result = await res.json();
    if (!res.ok) throw new Error(result.error || 'NETWORK');
    if (!Array.isArray(result.results) || !result.results.length || result.orders !== false ||
        result.results.some(r => !valid(r?.id) || (!r.error && (!Object.hasOwn(signals,r.signal)
          || !Array.isArray(r.series) || !r.series.length || !Number.isFinite(Date.parse(r.date)))))) {
      throw new Error('FORMAT');
    }
    return result;
  } finally { clearTimeout(timeout); }
}
async function run() {
  if (busy || imported || !watch.length) return;
  busy = true;
  editing = false;
  lastAttempt = Date.now();
  online.clear();
  render();
  try {
    const result = await request({symbols:watch});
    if (result.results.length !== watch.length ||
        result.results.some((item,i) => item.id !== watch[i] || item.historical)) throw new Error('FORMAT');
    online = new Map(result.results.map(r => [r.id, r]));
    checked = new Date(result.checked);
    record(result.results);
  } catch (e) {
    checked = new Date();
    const code = Object.hasOwn(errorTexts,e.message) ? e.message : 'NETWORK';
    for (const id of watch) online.set(id,{id,error:code});
  } finally {
    busy = false;
    render();
  }
}
function autoCheck() {
  if (document.hidden || !byId('auto').checked || imported || editing || document.querySelector('dialog[open]')) return;
  if (Date.now() - lastAttempt >= 3600000) run();
}
function openAdd() {
  write('add-error','');
  byId('ticker').value = '';
  byId('market').onchange();
  byId('add-dialog').showModal();
  byId('ticker').focus();
}
function openCSV() {
  write('csv-error','');
  byId('upload').value = '';
  byId('csv-dialog').showModal();
}
byId('market').onchange = () => {
  const swedish = byId('market').value === 'SE';
  byId('ticker').placeholder = swedish ? 'Till exempel INVE.B' : 'Till exempel MSFT';
  write('market-info', swedish ? 'Stockholm kräver en servernyckel med svensk täckning. Du kan också använda CSV för historik.' :
    'Boten jämför med SPY och använder avslutade handelsdagar. Högst åtta aktier i listan.');
};
byId('add-form').onsubmit = e => {
  e.preventDefault();
  const id = byId('market').value + ':' + byId('ticker').value.trim().toUpperCase();
  if (!valid(id)) return write('add-error',message('BAD_SYMBOL'));
  if (watch.includes(id)) return write('add-error','Aktien finns redan i listan.');
  if (watch.length >= 8) return write('add-error',message('LIST'));
  watch.unshift(id);
  selected = id;
  save();
  byId('add-dialog').close();
  run();
};
byId('csv-form').onsubmit = async e => {
  e.preventDefault();
  const file = byId('upload').files[0];
  if (!file || file.size > 200000) return write('csv-error',message('SIZE'));
  const btn = byId('read-csv');
  btn.disabled = true;
  write('csv-error','');
  try {
    const result = await request({csv:await file.text(),market:byId('csv-market').value});
    if (!byId('csv-dialog').open) return;
    if (result.results.every(r => r.error)) return write('csv-error',message(result.results[0].error));
    imported = new Map(result.results.map(r => [r.id,r]));
    editing = false;
    selected = result.results.find(r => !r.error).id;
    byId('csv-dialog').close();
    render();
  } catch (err) {
    write('csv-error',message(err.message));
  } finally { btn.disabled = false; }
};
byId('csv-dialog').onclose = () => { byId('upload').value = ''; };
byId('return').onclick = () => { imported = null; selected = watch[0]; render(); autoCheck(); };
byId('scan').onclick = run;
byId('open-add').onclick = byId('add-inline').onclick = openAdd;
byId('import').onclick = openCSV;
byId('edit-list').onclick = () => { editing = !editing; list(); };
byId('show-log').onclick = () => { expanded = !expanded; historyView(); };
byId('guide').onclick = () => byId('help-dialog').showModal();
for (const close of document.querySelectorAll('[data-close]')) close.onclick = () => close.closest('dialog').close();
byId('auto').onchange = () => { save(); autoCheck(); };
byId('alerts').onchange = async () => {
  const toggle = byId('alerts');
  if (toggle.checked) {
    let ok = false;
    try { ok = (await Notification.requestPermission()) === 'granted'; } catch {}
    toggle.checked = ok;
    write('alert-info', ok ? 'Vid ändrad signal i den här fliken.' : 'Aviseringar är avstängda i webbläsaren.');
  }
  save();
};
document.addEventListener('visibilitychange', autoCheck);
setInterval(autoCheck, 60000);
render();
autoCheck();
