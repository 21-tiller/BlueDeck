'use strict';
const TOKEN = location.hash.slice(1);
const HZ = ['50', '100', '400', '1k', '2.5k', '6.3k', '16k'];
const MODES = [[1, 'Noise cancelling', 'Blocks out the sound around you.'], [0, 'Off', 'Noise control is off.'], [2, 'Transparency', 'Lets you hear the room around you.']];
const TAPS = {1: 'One tap', 2: 'Two taps', 3: 'Three taps', 4: 'Hold', 5: 'Tap, then hold'};
const ACTIONS = {0: 'Nothing', 5: 'Play or pause', 4: 'Next track', 3: 'Previous track', 9: 'Volume up', 10: 'Volume down', 255: 'Noise control', 11: 'Game mode', 2: 'Voice assistant', 8: 'Call last number'};
const GROUP_NOTES = {'Made by oraimo': 'Tuned by oraimo for its earbuds. Each one has its own curve, including Standard and Balance.', Listening: 'Flat turns the equalizer off.'};
const STEPS = ['Take both earbuds out of the case.', 'Put the right earbud in the case. Leave the lid open.', 'Put both earbuds in the case. Leave the lid open.', 'Keep both in with the lid open, and plug the charger into the case.'];
const KEYS = {noise: 'Next noise mode', preset: 'Next starred preset', battery: 'Show battery', open: 'Open this window'};
const $ = (q) => document.querySelector(q);
let test = {notes: [], busy: false, model: '', seen: ''};
let S = null, view = 'home', hold = false, draft = null, lost = false, lastSide = '', lastMain = '';

const SVG = new Set(['svg', 'path', 'circle', 'ellipse', 'g']);
function h(tag, props, ...kids) {
  const el = SVG.has(tag) ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'style') el.style.cssText = v || '';  // allowed by the content policy, unlike a style attribute
    else if (k === 'value' || k === 'checked' || k === 'disabled') el[k] = v;
    else if (v !== null && v !== undefined) el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid);
  return el;
}
const icon = (d, size = 24) => h('svg', {viewBox: '0 0 24 24', width: size, height: size, 'aria-hidden': 'true'}, d.split('|').map((p) => h('path', {d: p})));
const I = {back: 'M14 5 L7 12 L14 19', play: 'M8 5 L19 12 L8 19 Z', pause: 'M8 5 V19|M16 5 V19', next: 'M6 5 L15 12 L6 19 Z|M18 5 V19', prev: 'M18 5 L9 12 L18 19 Z|M6 5 V19', star: 'M12 4 L14.4 9 L20 9.7 L16 13.6 L17 19 L12 16.4 L7 19 L8 13.6 L4 9.7 L9.6 9 Z', eq: 'M6 4 V20|M12 4 V20|M18 4 V20|M4 9 H8|M10 15 H14|M16 8 H20', tap: 'M9 11 V5 A2 2 0 0 1 13 5 V11|M13 10 H17 A2 2 0 0 1 19 12 V15 A6 6 0 0 1 13 21 H12 A5 5 0 0 1 8 19 L5 14', vol: 'M4 10 V14 H8 L13 18 V6 L8 10 Z|M16 9 A4 4 0 0 1 16 15|M18.5 6.5 A8 8 0 0 1 18.5 17.5', batt: 'M3 8 H18 V16 H3 Z|M21 11 V13|M6 11 V13|M10 11 V13', app: 'M4 4 H10 V10 H4 Z|M14 4 H20 V10 H14 Z|M4 14 H10 V20 H4 Z|M14 17 H20|M17 14 V20', gear: 'M4 7 H13|M19 7 H20|M4 17 H7|M13 17 H20|M16 5 V9|M10 15 V19'};

let toastTimer;
function toast(text) { const t = $('#toast'); t.textContent = text; t.className = 'on'; clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.className = ''; }, 4500); }
async function send(cmd, body, done) {
  try {
    const r = await (await fetch('/do', {method: 'POST', headers: {'X-Token': TOKEN, 'Content-Type': 'application/json'}, body: JSON.stringify({cmd, ...body})})).json();
    if (r.error) { toast(r.error); draft = null; lastMain = ''; render(); return false; }
    if (done) toast(done);
    return r.result ?? true;
  } catch { toast('BlueDeck has stopped. Please open it again.'); return false; }
}
const known = () => ['ready', 'again', 'away'].includes(S.phase);  // settings have been read at least once
const go = (v) => () => { view = v; draft = null; lastMain = ''; render(); $('main').scrollTop = 0; };

const yOf = (g) => 8 + (10 - Math.max(-10, Math.min(10, g))) * 8.2;
function curve(gains) {
  const p = gains.map((g, i) => [30 + i * 60, yOf(g)]);
  let d = `M0 ${p[0][1]} L${p[0]}`;
  for (let i = 1; i < 7; i++) { const m = (p[i - 1][0] + p[i][0]) / 2; d += ` C${m} ${p[i - 1][1]} ${m} ${p[i][1]} ${p[i]}`; }
  return d + ` L420 ${p[6][1]}`;
}
const plot = (gains, style) => h('svg', {viewBox: '0 0 420 180', preserveAspectRatio: 'none', 'aria-hidden': 'true', style},
  h('path', {d: [8, 49, 90, 131, 172].map((y) => `M0 ${y} H420`).join(' '), stroke: '#1e2939', 'stroke-width': 1, 'vector-effect': 'non-scaling-stroke'}),
  h('path', {class: 'area', d: curve(gains) + ' L420 172 L0 172 Z', fill: '#3b9dff', 'fill-opacity': .14, stroke: 'none'}),
  h('path', {class: 'curve', d: curve(gains), stroke: '#3b9dff', 'stroke-width': 2.5, 'vector-effect': 'non-scaling-stroke'}));
const spark = (gains) => h('svg', {viewBox: '0 0 420 180', width: 150, height: 54, preserveAspectRatio: 'none', 'aria-hidden': 'true'}, h('path', {d: curve(gains), 'stroke-width': 2.5, 'vector-effect': 'non-scaling-stroke'}));

function bud(flip) {
  return h('g', flip ? {transform: 'translate(280 0) scale(-1 1)'} : {},
    h('path', {d: 'M74 92 L98 92 L92 206 Q90 218 80 218 Q69 218 69 206 Z', fill: '#1b2433', stroke: '#33445c', 'stroke-width': 1.5}),
    h('path', {d: 'M78 118 L82 118 L80 200 L76 200 Z', fill: ['ready', 'again', 'basic'].includes(S.phase) ? '#3b9dff' : '#33445c', stroke: 'none'}),
    h('ellipse', {cx: 88, cy: 72, rx: 42, ry: 38, fill: '#222e40', stroke: '#3a4d68', 'stroke-width': 1.5}),
    h('path', {d: 'M56 58 Q68 40 92 41', stroke: '#5b7597', 'stroke-width': 3}),
    h('path', {d: 'M112 44 Q136 40 134 66 Q133 88 116 92 Q126 68 112 44 Z', fill: '#141b27', stroke: '#33445c', 'stroke-width': 1.5}));
}
function ago(t) { const m = Math.max(0, Math.round((Date.now() / 1000 - t) / 60)); return m < 2 ? 'Just now' : m < 60 ? `${m} min ago` : m < 2880 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`; }
function side() {
  const m = S.media, on = S.phase === 'ready' || S.phase === 'basic';
  return [
    h('div', {class: 'top'}, h('span', {}, 'BlueDeck'), h('span', {class: 'state' + (on ? ' on' : '')}, {ready: 'Connected', basic: 'Connected', connect: 'Connecting', again: 'Reconnecting', away: 'Not connected'}[S.phase] || 'Searching')),
    h('div', {class: 'grow'}),
    h('svg', {class: 'art', viewBox: '0 0 280 236', width: 250, height: 210, role: 'img', 'aria-label': 'A pair of wireless earbuds'}, bud(false), bud(true)),
    h('h1', {}, S.model),
    h('div', {class: 'grow'}),
    h('div', {class: 'cells' + (S.phase === 'away' ? ' old' : '')}, (S.phase === 'basic' ? ['Battery'] : ['Left', 'Right', 'Case']).map((n, i) => {
      const old = i === 2 && S.battery[2] === null && S.case_last, v = old ? S.case_last[0] : S.battery[i];
      return h('div', {class: 'cell', title: i === 2 ? 'The case can report its charge only while an earbud is inside and the lid is open.' : v === null ? 'Not reporting' : ''}, n, h('b', {}, v === null || v === false ? '–' : v + '%'),
        S.charging[i] ? 'Charging' : old ? ago(S.case_last[1]) : i === 2 && v === null ? 'Unknown' : h('div', {class: 'bar'}, h('i', {style: `width:${v || 0}%`})));
    })),
    m && h('div', {class: 'media'}, h('div', {}, h('div', {}, m.title), h('div', {class: 'dim'}, m.artist)),
      [['prev', 'Previous track', 'previous'], [m.playing ? 'pause' : 'play', m.playing ? 'Pause' : 'Play', 'toggle'], ['next', 'Next track', 'next']].map(([i, label, action]) =>
        h('button', {class: 'round', 'aria-label': label, 'data-k': action, onclick: () => send('media', {action})}, icon(I[i], 18)))),
  ];
}

const head = (title, ...extra) => h('div', {class: 'row'}, h('button', {class: 'round', 'aria-label': 'Back', 'data-k': 'back', onclick: go('home')}, icon(I.back, 20)), h('h2', {class: 'fill'}, title), ...extra);
const toggle = (key, title, note) => h('label', {class: 'row'}, h('span', {class: 'fill'}, title, note && h('span', {class: 'dim', style: 'display:block;font-size:14px'}, note)),
  h('input', {type: 'checkbox', class: 'switch', role: 'switch', 'data-k': key, checked: S[key], onchange: (e) => send('set', {key, value: e.target.checked})}));
const options = (list, value) => list.map(([v, t]) => { const o = h('option', {value: String(v)}, t); o.selected = String(v) === String(value); return o; });
const presetOptions = (value) => S.presets.filter((g) => g.names.length).map((g) => h('optgroup', {label: g.group}, options(g.names.map((n) => [n, n]), value)));

const views = {
  home() {
    const mode = MODES.find((m) => m[0] === S.mode);
    const tile = (v, title, i, note) => h('button', {class: 'tile', 'data-k': v, onclick: go(v)}, h('b', {}, title), i, h('span', {class: 'dim'}, note));
    const b = S.battery.slice(0, 2).filter((x) => x !== null);
    return [
      h('div', {class: 'card'}, h('h3', {}, 'Noise control mode'),
        h('div', {class: 'seg', role: 'group', 'aria-label': 'Noise control mode'}, MODES.map(([v, n]) => h('button', {'aria-pressed': String(S.mode === v), 'data-k': 'm' + v, onclick: () => send('mode', {value: v})}, n))),
        h('div', {class: 'row'}, h('p', {class: 'fill'}, mode ? mode[2] : 'This model did not report a noise mode.'),
          S.game !== null && h('label', {class: 'row', title: 'Less delay between picture and sound'}, 'Game mode', h('input', {type: 'checkbox', class: 'switch', role: 'switch', 'data-k': 'game', checked: S.game, onchange: (e) => send('game', {on: e.target.checked})})))),
      h('div', {class: 'tiles'},
        tile('eq', 'Equalizer', spark(S.gains), S.preset || 'Custom'),
        tile('touch', 'Earbud control', icon(I.tap, 44), 'Choose what taps do'),
        tile('volume', 'Volume', icon(I.vol, 44), S.audio ? (S.audio.muted ? 'Muted' : S.audio.volume + '%') : 'PC and app volume'),
        tile('battery', 'Battery', icon(I.batt, 44), S.left_hours ? `About ${S.left_hours} hours left` : b.length ? `Lowest earbud ${Math.min(...b)}%` : 'History and alerts'),
        tile('apps', 'App sounds', icon(I.app, 44), S.rules.length ? `${S.rules.length} app${S.rules.length > 1 ? 's' : ''} set` : 'A preset for each app'),
        tile('settings', 'Settings', icon(I.gear, 44), 'Shortcuts, timer, startup')),
    ];
  },
  eq() {
    const gains = draft || S.gains, peak = Math.max(...gains);
    const custom = !S.presets[0].names.includes(S.preset);
    const draw = () => { $('.curve').setAttribute('d', curve(draft)); $('.area').setAttribute('d', curve(draft) + ' L420 172 L0 172 Z'); };
    const name = h('input', {type: 'text', maxlength: 24, placeholder: 'Name this sound', 'aria-label': 'Preset name', 'data-k': 'name', class: 'fill'});
    const own = S.presets.find((g) => g.group === 'My presets').names;
    const file = h('input', {type: 'file', accept: '.json', style: 'display:none', onchange: async (e) => {
      try { const d = JSON.parse(await e.target.files[0].text()); await send('import', {presets: d.bluedeck || d}, 'Presets added.'); } catch { toast('That file could not be read.'); } }});
    const card = (n, mine) => h('div', {class: 'preset'},
      h('button', {'aria-pressed': String(S.preset === n), 'data-k': 'p' + n, onclick: () => { draft = null; send('preset', {name: n}); }}, icon(I.eq), n.replace('Factory ', '')),
      h('button', {class: 'star', 'aria-pressed': String(S.stars.includes(n)), 'aria-label': `Star ${n}`, title: 'Starred presets are in the tray menu and shortcut', onclick: () => send('star', {name: n})}, icon(I.star, 16)),
      mine && h('button', {style: 'width:100%;min-height:32px;margin-top:4px;font-size:14px', onclick: () => confirm(`Delete "${n}"?`) && send('delete', {name: n})}, 'Delete'));
    return [
      head('Equalizer', h('button', {'aria-pressed': String(S.compare), 'data-k': 'cmp', class: S.compare ? 'main' : '', onclick: () => send('compare', {on: !S.compare})}, S.compare ? 'Playing flat. Go back' : 'Compare with flat')),
      h('div', {class: 'eq'}, h('div', {class: 'scale'}, h('span', {}, '+10 dB'), h('span', {}, '0 dB'), h('span', {}, '-10 dB')),
        h('div', {class: 'fill', style: 'flex:1;min-width:0'},
          h('div', {class: 'plot'}, plot(gains), h('div', {class: 'bands'}, gains.map((g, i) => h('input', {class: 'band', type: 'range', min: -10, max: 10, step: 1, value: g, 'data-k': 'b' + i, 'aria-label': HZ[i] + ' hertz',
            oninput: (e) => { hold = true; draft = draft || [...S.gains]; draft[i] = +e.target.value; e.target.title = draft[i] + ' dB'; draw(); },
            onchange: async () => { const g2 = draft || [...S.gains]; await send('gains', {gains: g2}); hold = false; draft = null; lastMain = ''; render(); }})))),
          h('div', {class: 'names'}, HZ.map((z) => h('span', {}, z))))),
      peak > 6 && h('p', {}, custom && S.protect ? 'Boosts are big, so the app lowers the other bands to avoid distortion.' : 'This sound has big boosts. If it distorts, lower the volume a little.'),
      h('div', {class: 'row wrap'}, name, h('button', {'data-k': 'save', onclick: () => name.value.trim() ? send('save', {name: name.value, gains: draft || S.gains}, 'Preset saved.') : toast('Type a name first.')}, 'Save as preset'),
        h('button', {onclick: () => file.click()}, 'Import'), file,
        h('button', {disabled: !own.length, onclick: async () => { const a = h('a', {download: 'bluedeck-presets.json', href: 'data:application/json,' + encodeURIComponent(JSON.stringify({bluedeck: S.mine}))}); a.click(); }}, 'Export')),
      ...S.presets.filter((g) => g.names.length).map((g) => [h('h3', {}, g.group), GROUP_NOTES[g.group] && h('p', {}, GROUP_NOTES[g.group]), h('div', {class: 'group'}, g.names.map((n) => card(n, g.group === 'My presets')))]).flat(),
    ];
  },
  touch() {
    return [head('Earbud control'), S.keys.length ? h('div', {class: 'two'}, [[1, 'Left earbud'], [2, 'Right earbud']].map(([s, n]) => h('div', {class: 'card'}, h('h3', {}, n),
      S.keys.filter((k) => k[0] === s).map(([, tap, fn]) => h('label', {class: 'field'}, TAPS[tap] || `Tap type ${tap}`,
        h('select', {'data-k': `k${s}-${tap}`, onchange: (e) => send('key', {side: s, tap, function: +e.target.value}, 'Saved on the earbuds.')},
          options([...(fn in ACTIONS ? [] : [[fn, `Other (${fn})`]]), ...[0, 5, 4, 3, 9, 10, 255, 11, 2, 8].map((v) => [v, ACTIONS[v]])], fn)))))))
      : h('p', {}, 'The earbuds did not report their tap settings.'), h('p', {}, 'These are stored on the earbuds, so they also work with your phone.')];
  },
  volume() {
    const a = S.audio;
    if (!a) return [head('Volume'), h('p', {}, 'Volume control is not available on this PC.')];
    const line = (label, v, app) => h('div', {class: 'row'}, h('span', {style: 'width:130px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap', title: label}, label),
      h('input', {class: 'vol', type: 'range', min: 0, max: 100, value: v.volume, 'aria-label': label + ' volume', 'data-k': 'v' + label, oninput: (e) => { hold = true; e.target.nextSibling.textContent = e.target.value + '%'; }, onchange: async (e) => { await send('volume', {app, volume: +e.target.value}); setTimeout(() => { hold = false; render(); }, 400); }}),
      h('span', {class: 'dim', style: 'width:44px;text-align:right'}, v.volume + '%'),
      h('button', {'aria-pressed': String(v.muted), 'data-k': 'mute' + label, style: 'width:92px', onclick: () => send('volume', {app, muted: !v.muted})}, v.muted ? 'Unmute' : 'Mute'));
    return [head('Volume'),
      h('div', {class: 'card'}, h('label', {class: 'field'}, 'Play sound through', h('select', {'data-k': 'out', onchange: (e) => send('volume', {output: e.target.value})}, options(a.outputs.map((o) => [o.id, o.name]), a.output))), line('This PC', a, null)),
      h('div', {class: 'card'}, h('h3', {}, 'Apps'), a.apps.length ? a.apps.map((x) => line(x.name.replace(/\.exe$/i, ''), x, x.name)) : h('p', {}, 'Apps appear here once they play sound.')),
      h('div', {class: 'row'}, h('button', {onclick: () => send('page', {page: 'sound'})}, 'Windows sound and spatial settings'))];
  },
  battery() {
    const now = Date.now() / 1000, pts = S.history;
    const line = (i) => { let d = '', last = 0, y = 0; for (const p of pts) { if (p[i] === null) continue; d += `${!d || p[0] - last > 3600 ? 'M' : 'L'}${((p[0] - now + 86400) / 86400 * 420).toFixed(1)} ${(172 - p[i] * 1.64).toFixed(1)} `; last = p[0]; y = (172 - p[i] * 1.64).toFixed(1); } return d ? d + (now - last < 1800 ? `L420 ${y}` : '') : 'M0 0'; };
    return [head('Battery'),
      h('div', {class: 'card'}, h('div', {class: 'row'}, h('h3', {class: 'fill'}, 'Last 24 hours'), h('span', {style: 'color:#3b9dff'}, 'Left'), h('span', {style: 'color:#d5dfeb'}, 'Right (dashed)')),
        h('div', {class: 'eq'}, h('div', {class: 'scale'}, h('span', {}, '100%'), h('span', {}, '50%'), h('span', {}, '0%')),
          h('div', {class: 'plot', style: 'flex:1'}, h('svg', {viewBox: '0 0 420 180', preserveAspectRatio: 'none', role: 'img', 'aria-label': 'Battery level over the last 24 hours'},
            h('path', {d: 'M0 8 H420 M0 90 H420 M0 172 H420', stroke: '#1e2939', 'stroke-width': 1, 'vector-effect': 'non-scaling-stroke'}),
            h('path', {d: line(1), stroke: '#3b9dff', 'stroke-width': 2.5, 'vector-effect': 'non-scaling-stroke'}),
            h('path', {d: line(2), stroke: '#d5dfeb', 'stroke-width': 2, 'stroke-dasharray': '5 5', 'vector-effect': 'non-scaling-stroke'})))),
        h('p', {}, S.left_hours ? `At this rate, about ${S.left_hours} hours left.` : 'A time estimate appears after the charge has dropped by 10% or more.'),
        h('p', {}, 'Case: ' + (S.battery[2] !== null ? `${S.battery[2]}%` : (S.case_last ? `${S.case_last[0]}%, ${ago(S.case_last[1])}. ` : '') + 'The case tells the earbuds its charge only while they sit in it with the lid open.'))),
      h('div', {class: 'card'}, toggle('popup', 'Show battery when the earbuds connect', 'A small card near the clock for five seconds.'), toggle('low_alert', 'Warn me when an earbud is low', 'Shows a Windows message once per charge.'),
        h('label', {class: 'field'}, 'Warn at', h('select', {'data-k': 'low', onchange: (e) => send('set', {key: 'low_at', value: +e.target.value})}, options([10, 15, 20, 30, 40].map((v) => [v, v + '%']), S.low_at))),
        h('div', {class: 'row'}, h('button', {'data-k': 'trypop', onclick: () => send('popup')}, 'Show the card now')))];
  },
  apps() {
    const exe = h('input', {type: 'text', list: 'recent', placeholder: 'vlc.exe', 'data-k': 'exe'}), pick = h('select', {'data-k': 'rp'}, presetOptions('Spoken Word'));
    return [head('App sounds'), h('p', {}, 'BlueDeck switches to a preset while an app is in front, then goes back.'),
      h('div', {class: 'card'}, toggle('rules_on', 'Switch automatically'),
        S.rules.map((r) => h('div', {class: 'row'}, h('span', {class: 'fill'}, r.exe), h('select', {'aria-label': 'Preset for ' + r.exe, 'data-k': 'r' + r.exe, onchange: (e) => send('rule', {exe: r.exe, preset: e.target.value})}, presetOptions(r.preset)), h('button', {onclick: () => send('rule', {exe: r.exe})}, 'Remove'))),
        !S.rules.length && h('p', {}, 'No apps added yet.')),
      h('div', {class: 'card'}, h('h3', {}, 'Add an app'), h('div', {class: 'row'}, h('label', {class: 'field fill'}, 'App', exe, h('datalist', {id: 'recent'}, S.recent.map((r) => h('option', {value: r})))), h('label', {class: 'field fill'}, 'Preset', pick)),
        h('div', {class: 'row'}, h('button', {class: 'main', onclick: async () => { if (await send('rule', {exe: exe.value, preset: pick.value}, 'App added.')) { exe.value = ''; lastMain = ''; render(); } }}, 'Add app'), h('p', {}, 'Open the app once and it appears in the list.')))];
  },
  settings() {
    const left = S.sleep_at ? Math.max(1, Math.ceil((S.sleep_at - Date.now() / 1000) / 60)) : 0;
    const letters = [['', 'Off'], ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').map((c) => [c, 'Ctrl + Alt + ' + c])];
    return [head('Settings'), h('div', {class: 'two'},
      h('div', {class: 'card'}, h('h3', {}, 'Keyboard shortcuts'), Object.keys(KEYS).map((k) => h('label', {class: 'field'}, KEYS[k] + (S.hotkeys_failed.includes(k) ? ' (used by another app)' : ''), h('select', {'data-k': 'h' + k, onchange: (e) => send('hotkey', {action: k, letter: e.target.value})}, options(letters, S.hotkeys[k]))))),
      h('div', {style: 'display:flex;flex-direction:column;gap:14px'},
        h('div', {class: 'card'}, h('h3', {}, 'Sleep timer'), h('div', {class: 'row'}, h('select', {class: 'fill', 'aria-label': 'Pause playback after', 'data-k': 'sleep', onchange: (e) => send('sleep', {minutes: +e.target.value})},
          options([[0, 'Off'], ...(left && ![15, 30, 45, 60, 90].includes(left) ? [[left, `${left} minutes left`]] : []), ...[15, 30, 45, 60, 90].map((m) => [m, `Pause after ${m} minutes`])], left)))),
        h('div', {class: 'card'}, toggle('protect', 'Prevent distortion', 'Lowers other bands instead of boosting. It sounds a little quieter.'), toggle('reapply', 'Restore my sound on connect', 'Puts back the last preset used in BlueDeck.'), toggle('autostart', 'Start with Windows', S.tray ? 'Waits quietly in the system tray.' : null)),
        h('div', {class: 'row wrap'}, h('button', {onclick: () => send('page', {page: 'bluetooth'})}, 'Windows Bluetooth settings'), h('button', {'data-k': 'about', onclick: go('about')}, 'About and privacy'))))];
  },
  test() {
    const last = test.notes.length === STEPS.length, waiting = test.busy;
    const run = async () => {
      test.busy = true; lastMain = ''; render();
      const t = await send('test', {step: test.notes.length + 1});
      test.busy = false;
      if (typeof t === 'string') test.notes.push(t);
      if (test.notes.length === STEPS.length) await send('test', {step: 0});
      lastMain = ''; render();
    };
    const stop = async () => { test = {notes: [], busy: false, model: '', seen: ''}; await send('test', {step: 0}); go('about')(); };
    const field = (key, label, hint) => h('label', {class: 'field'}, label, h('input', {type: 'text', maxlength: 60, placeholder: hint, value: test[key], 'data-k': key, oninput: (e) => { test[key] = e.target.value; if (last) box.value = text(); }}));
    const text = () => [`BlueDeck ${S.version} earbud test`, `Model: ${test.model || 'not given'}`, `Case charge on the phone: ${test.seen || 'not given'}`, `Product ${S.pid}, firmware ${S.firmware || 'unknown'}`, '', ...test.notes].join('\n');
    const box = h('textarea', {readonly: '', rows: 10, 'aria-label': 'Test result'});
    if (last) box.value = text();
    return [head('Help add your earbuds'),
      h('div', {class: 'card'}, h('p', {}, 'This test listens to your earbuds in four positions and only reads from them. Nothing on them changes. It takes about two minutes.'),
        h('p', {}, 'First, open oraimo sound on your phone, note the case charge, then close it.'),
        h('div', {class: 'two'}, field('model', 'Model code, printed in the case or on the box', 'OTW-323P'), field('seen', 'Case charge your phone shows', '55%'))),
      last ? h('div', {class: 'card'}, h('h3', {}, 'Finished. Thank you!'), h('p', {}, 'Bluetooth addresses were removed. Read it, then copy and share it.'), box,
          h('div', {class: 'row wrap'}, h('button', {class: 'main', onclick: async () => { try { await navigator.clipboard.writeText(text()); toast('Copied.'); } catch { box.select(); toast('Press Ctrl+C to copy.'); } }}, 'Copy result'), h('button', {onclick: stop}, 'Done')))
        : h('div', {class: 'card'}, h('h3', {}, `Step ${test.notes.length + 1} of ${STEPS.length}`), h('p', {}, waiting ? 'Listening. Leave the earbuds as they are for up to a minute.' : STEPS[test.notes.length]),
          h('div', {class: 'row wrap'}, h('button', {class: 'main', disabled: waiting, 'data-k': 'run', onclick: run}, waiting ? 'Listening' : 'Ready, start'),
            test.notes.length > 2 && h('button', {disabled: waiting, onclick: async () => { test.notes.push('Step 4\n  skipped'); await send('test', {step: 0}); lastMain = ''; render(); }}, 'Skip this step'),
            h('button', {disabled: waiting, onclick: stop}, 'Cancel')))];
  },
  about() {
    const box = h('textarea', {readonly: '', rows: 9, 'aria-label': 'Problem report', hidden: ''});
    return [head('About and privacy'),
      h('div', {class: 'card'}, h('h3', {}, `BlueDeck ${S.version}`), h('p', {}, `${S.model}${S.firmware ? ', firmware ' + S.firmware : ''}`),
        h('p', {}, 'An unofficial, independent project. Not affiliated with or endorsed by oraimo.'),
        S.repo && h('div', {class: 'row'}, h('button', {onclick: () => send('updates')}, 'See the latest version'))),
      h('div', {class: 'card'}, h('h3', {}, 'Your privacy'), h('p', {}, 'BlueDeck has no account, adverts or tracking, and it never goes online by itself. Your settings and battery history stay on this PC.'),
        h('div', {class: 'row wrap'}, h('button', {'data-k': 'report', onclick: async () => { const t = await send('report'); if (typeof t === 'string') { box.value = t; box.hidden = false; box.focus(); box.select(); } }}, 'Make a problem report'),
          h('button', {'data-k': 'test', onclick: go('test')}, 'Help add your earbuds'),
          h('button', {onclick: () => confirm('Delete all BlueDeck settings, presets and history from this PC, and close the app?') && send('erase', {sure: true})}, 'Delete my data')), box)];
  },
};

function render() {
  if (!S || hold) return;
  const sideKey = JSON.stringify([S.phase, S.model, S.battery, S.charging, S.media, S.case_last, S.firmware]);
  if (sideKey !== lastSide) { lastSide = sideKey; swap($('aside'), side()); }
  const {media, recent, battery, charging, case_last, history, left_hours, phase, hint, test: step, ...rest} = S;
  const shown = known() ? 'known' : [phase, hint];  // a short drop must not redraw the page
  const extra = {home: [battery, left_hours], battery: [battery, case_last, history, left_hours], apps: recent}[view];
  const key = view + JSON.stringify([shown, rest, extra]);
  if (key === lastMain) return;
  const active = document.activeElement;
  if (active && active.matches('main input[type=text]') && lastMain.startsWith(view)) return;  // don't disturb typing
  lastMain = key;
  const needs = ['home', 'eq', 'touch'].includes(view);
  swap($('main'), lost ? [h('div', {class: 'empty'}, h('h2', {}, 'BlueDeck has stopped'), h('p', {}, 'Close this window, then open BlueDeck again.'))]
    : needs && S.phase === 'basic' ? [h('div', {class: 'empty'}, h('h2', {}, S.model), h('p', {}, 'Windows shares only the battery for these. Noise control and the equalizer need support for this model, and you can help add it.'),
      h('div', {class: 'row wrap'}, h('button', {class: 'main', onclick: go('test')}, 'Help add your earbuds'), h('button', {onclick: go('volume')}, 'Volume'), h('button', {onclick: go('settings')}, 'Settings')))]
    : needs && !known() ? [h('div', {class: 'empty'}, h('h2', {}, S.phase === 'connect' ? 'Connecting to your earbuds' : 'Looking for your earbuds'),
      h('p', {}, S.hint || 'Take both out of the case and close oraimo sound on your phone. They connect here by themselves.'),
      h('div', {class: 'row'}, h('button', {onclick: () => send('page', {page: 'bluetooth'})}, 'Windows Bluetooth settings'), h('button', {onclick: go('settings')}, 'App settings')))]
    : views[view]());
}
function swap(box, kids) {
  const k = box.contains(document.activeElement) && document.activeElement.dataset.k, top = box.scrollTop;
  box.replaceChildren(...kids.filter(Boolean));
  box.scrollTop = top;
  if (k) { const el = [...box.querySelectorAll('[data-k]')].find((e) => e.dataset.k === k); if (el) el.focus({preventScroll: true}); }
}
addEventListener('focusout', () => setTimeout(render, 150));
async function listen() {
  for (;;) {
    try {
      const reply = await fetch('/events', {headers: {'X-Token': TOKEN}});
      if (!reply.ok) throw new Error('refused');
      const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
      let text = '';
      for (;;) {
        const {value, done} = await reader.read();
        if (done) break;
        text += value;
        const lines = text.split('\n');
        text = lines.pop();
        const last = lines.filter(Boolean).pop();
        if (last) { S = JSON.parse(last); if (lost) { lost = false; lastMain = ''; } render(); }
      }
    } catch { /* shown below */ }
    if (S) { lost = true; lastMain = ''; hold = false; render(); }
    await new Promise((wait) => setTimeout(wait, 2000));
  }
}
listen();
