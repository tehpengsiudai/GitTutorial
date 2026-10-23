/* Amathle — game logic. Plain JS, no build step. */
(function () {
  'use strict';

  const MAX_TRIES = 4;
  const MAX_CHARS = 8;
  const HINT_AFTER = 2;
  const STORE_KEY = 'amathle:v1';
  const SG_OFFSET_MS = 8 * 3600 * 1000; // Singapore is UTC+8 all year
  const DAY_MS = 86400000;

  // ------------------------------------------------------------------ data

  const DATA = (function decode() {
    const bin = atob(window.AMATHLE_DATA);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return JSON.parse(new TextDecoder().decode(bytes));
  })();
  const QUESTIONS = DATA.questions;
  const BY_DATE = new Map(QUESTIONS.map(q => [q.date, q]));
  const FIRST = QUESTIONS[0].date;
  const LAST = QUESTIONS[QUESTIONS.length - 1].date;
  const TOPICS = [...new Set(QUESTIONS.map(q => q.topic))].sort();

  // ----------------------------------------------------------------- dates

  const toDays = iso => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / DAY_MS;
  const fromDays = d => new Date(d * DAY_MS).toISOString().slice(0, 10);
  const sgToday = () => fromDays(Math.floor((Date.now() + SG_OFFSET_MS) / DAY_MS));
  const addDays = (iso, n) => fromDays(toDays(iso) + n);

  function prettyDate(iso, opts) {
    const [y, m, d] = iso.split('-').map(Number);
    return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-SG',
      Object.assign({ weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }, opts));
  }

  // The puzzle "today" is clamped into the series range.
  function currentDailyDate() {
    const t = sgToday();
    if (t < FIRST) return FIRST;
    if (t > LAST) return LAST;
    return t;
  }

  // ----------------------------------------------------------------- store

  function load() {
    try {
      const s = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
      s.games = s.games || {};
      return s;
    } catch (e) {
      return { games: {} };
    }
  }
  const store = load();
  function save() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(store)); } catch (e) { /* private mode etc. */ }
  }

  // --------------------------------------------------------------- answers

  function parseGuess(raw) {
    const s = raw.trim();
    let m = /^(-?)(\d+)\/(\d+)$/.exec(s);
    if (m) {
      const den = +m[3];
      if (den === 0) return null;
      return { v: (m[1] ? -1 : 1) * (+m[2] / den), exact: true };
    }
    if (/^-?(\d+\.?\d*|\.\d+)$/.test(s)) return { v: parseFloat(s), exact: !s.includes('.') };
    return null;
  }

  // Returns 'correct' | 'sign' | 'close' | 'wrong'.
  function judge(raw, ans) {
    const g = parseGuess(raw);
    const a = ans.value;
    let ok = false;
    if (ans.exact) {
      if (Math.abs(g.v - a) < 1e-9) ok = true;
      else if (!g.exact && !Number.isInteger(a) && a !== 0) {
        // a decimal for a fractional answer is fine if it's right to 3 s.f.
        const unit = Math.pow(10, Math.floor(Math.log10(Math.abs(a))) - 2);
        const sigDigits = raw.replace(/^-?0*\.?0*/, '').replace('.', '').length;
        ok = sigDigits >= 3 && Math.abs(g.v - a) <= 0.6 * unit;
      }
    } else {
      ok = Math.abs(g.v - a) <= ans.tol + 1e-12;
    }
    if (ok) return 'correct';
    const tol = Math.max(ans.tol, 1e-9);
    if (a !== 0 && Math.abs(Math.abs(g.v) - Math.abs(a)) <= tol) return 'sign';
    if (Math.abs(g.v - a) <= 0.1 * Math.abs(a)) return 'close';
    return 'wrong';
  }

  const TILE_CLASS = { correct: 'correct', sign: 'close', close: 'close', wrong: 'wrong' };
  const BADGE = { correct: '✓', sign: '±', close: '≈', wrong: '✗' };
  const EMOJI = { correct: '🟩', sign: '🟨', close: '🟨', wrong: '⬛' };

  // ------------------------------------------------------------------- dom

  const $ = sel => document.querySelector(sel);
  const el = (tag, cls, html) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  };
  const escapeHtml = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function renderMath(node) {
    if (window.renderMathInElement) {
      window.renderMathInElement(node, {
        delimiters: [
          { left: '$$', right: '$$', display: true },
          { left: '$', right: '$', display: false },
        ],
        throwOnError: false,
      });
    } else {
      pendingMath.add(node);
    }
  }
  const pendingMath = new Set();
  window.addEventListener('load', () => {
    pendingMath.forEach(renderMath);
    pendingMath.clear();
  });

  function toast(msg, ms = 1800) {
    const t = el('div', 'toast', escapeHtml(msg));
    $('#toasts').appendChild(t);
    setTimeout(() => {
      t.classList.add('out');
      setTimeout(() => t.remove(), 300);
    }, ms);
  }

  // ------------------------------------------------------------ game state

  let q = null;           // current question
  let game = null;        // its saved state
  let typed = '';         // the in-progress row
  let busy = false;       // true while a row is animating

  function gameFor(date) {
    return store.games[date] || { guesses: [], results: [], status: 'playing', onDay: false };
  }

  function isOver() { return game.status !== 'playing'; }

  function startPuzzle(date) {
    q = BY_DATE.get(date);
    game = gameFor(date);
    typed = '';
    busy = false;
    renderPuzzle();
    window.scrollTo({ top: 0 });
  }

  function renderPuzzle() {
    const today = currentDailyDate();
    const isArchive = q.date !== today;

    $('#puzzle-no').textContent = `#${q.id}`;
    $('#puzzle-date').textContent = prettyDate(q.date);
    $('#topic-chip').textContent = q.topic;
    $('#diff-chip').textContent = q.difficulty >= 3 ? '★★★ Exam boss' : '★★ Challenging';

    const banner = $('#banner');
    banner.innerHTML = '';
    if (sgToday() > LAST && !isArchive) {
      banner.append(el('span', '', 'The daily series finished on 30 Nov 2027 — thanks for playing! Every puzzle is still in the archive.'));
      banner.hidden = false;
    } else if (isArchive) {
      banner.append(el('span', '', `Archive puzzle from ${prettyDate(q.date, { weekday: 'long', year: undefined })}. It won't affect your streak.`));
      const back = el('button', '', "Play today's");
      back.addEventListener('click', () => go(today));
      banner.append(back);
      banner.hidden = false;
    } else {
      banner.hidden = true;
    }

    const qc = $('#question');
    qc.innerHTML = q.question;
    renderMath(qc);
    $('#answer-note').textContent = q.answer.note;

    renderBoard();
    renderHint();
    renderSolution();
    $('#feedback').textContent = '';
    $('#keyboard').hidden = isOver();
  }

  function renderBoard() {
    const board = $('#board');
    board.innerHTML = '';
    for (let r = 0; r < MAX_TRIES; r++) {
      const row = el('div', 'row');
      row.setAttribute('role', 'row');
      const guess = game.guesses[r];
      const result = game.results[r];
      const text = guess != null ? guess : (r === game.guesses.length && !isOver() ? typed : '');
      for (let c = 0; c < MAX_CHARS; c++) {
        const t = el('div', 'tile');
        t.setAttribute('role', 'gridcell');
        const ch = text[c];
        if (ch) {
          t.textContent = ch;
          t.classList.add('filled');
        }
        if (result) t.classList.add(TILE_CLASS[result]);
        row.appendChild(t);
      }
      const badge = el('div', 'badge' + (result ? ' ' + TILE_CLASS[result] : ''), result ? BADGE[result] : '');
      if (result) badge.title = { correct: 'Correct', sign: 'Right size, wrong sign', close: 'Within 10%', wrong: 'Not quite' }[result];
      row.appendChild(badge);
      board.appendChild(row);
    }
  }

  function currentRow() { return $('#board').children[game.guesses.length]; }

  function updateTypedRow() {
    const row = currentRow();
    if (!row) return;
    for (let c = 0; c < MAX_CHARS; c++) {
      const t = row.children[c];
      const ch = typed[c] || '';
      if (t.textContent !== ch) {
        t.textContent = ch;
        t.classList.toggle('filled', !!ch);
      }
    }
  }

  function renderHint() {
    const wrong = game.results.filter(r => r !== 'correct').length;
    const show = wrong >= HINT_AFTER || (isOver() && game.status === 'lost');
    const h = $('#hint');
    h.hidden = !show;
    if (show) {
      $('#hint-text').textContent = q.hint;
    }
  }

  function renderSolution() {
    const sol = $('#solution');
    if (!isOver()) {
      sol.hidden = true;
      sol.innerHTML = '';
      return;
    }
    const won = game.status === 'won';
    const n = game.guesses.length;
    const msg = won
      ? ['Genius!', 'Magnificent!', 'Impressive!', 'Phew — got there!'][n - 1]
      : 'Tough one. Study the solution — it will come up again.';
    sol.innerHTML = `
      <h2 id="solution-title" class="result-line">${won ? `Solved in ${n}/${MAX_TRIES} · ${msg}` : msg}</h2>
      <div class="answer-box">Answer: $${q.answer.display}$</div>
      <h3>Worked solution</h3>
      <ol class="steps">${q.steps.map(s => `<li>${s}</li>`).join('')}</ol>
      <h3>Tips &amp; common traps</h3>
      <ul class="tips">${q.tips.map(s => `<li>${s}</li>`).join('')}</ul>
      <div class="end-actions">
        <button class="btn" id="btn-share">Share result
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/></svg>
        </button>
        <button class="btn secondary" id="btn-random">Random past puzzle</button>
        <button class="btn secondary" id="btn-open-archive">Archive</button>
      </div>`;
    sol.hidden = false;
    renderMath(sol);
    $('#btn-share').addEventListener('click', share);
    $('#btn-random').addEventListener('click', playRandom);
    $('#btn-open-archive').addEventListener('click', openArchive);
  }

  // ----------------------------------------------------------------- input

  function press(key) {
    if (busy || isOver()) return;
    if (key === 'Enter') return submit();
    if (key === 'Backspace') {
      typed = typed.slice(0, -1);
      return updateTypedRow();
    }
    if (typed.length >= MAX_CHARS) return;
    if (!/^[0-9.\/-]$/.test(key)) return;
    typed += key;
    updateTypedRow();
  }

  function shakeRow(msg) {
    const row = currentRow();
    row.classList.remove('shake');
    void row.offsetWidth;
    row.classList.add('shake');
    toast(msg);
  }

  function submit() {
    if (!typed) return shakeRow('Type an answer first');
    if (!parseGuess(typed)) return shakeRow('Enter a number like 12, -7/3 or 2.35');
    if (game.guesses.includes(typed)) return shakeRow('You already tried that');

    const result = judge(typed, q.answer);
    const rowIdx = game.guesses.length;
    game.guesses.push(typed);
    game.results.push(result);
    const today = currentDailyDate();
    if (rowIdx === 0) game.onDay = q.date === today && sgToday() <= LAST;
    if (result === 'correct') game.status = 'won';
    else if (game.guesses.length >= MAX_TRIES) game.status = 'lost';
    if (isOver()) game.finishedAt = Date.now();
    store.games[q.date] = game;
    save();
    typed = '';

    // Flip animation, then settle.
    busy = true;
    const row = $('#board').children[rowIdx];
    const tiles = [...row.children].slice(0, MAX_CHARS);
    tiles.forEach((t, i) => {
      setTimeout(() => {
        t.classList.add('flip');
        setTimeout(() => t.classList.add(TILE_CLASS[result]), 250);
      }, i * 90);
    });
    const done = MAX_CHARS * 90 + 520;
    setTimeout(() => {
      busy = false;
      const badge = row.lastChild;
      badge.textContent = BADGE[result];
      badge.className = 'badge ' + TILE_CLASS[result];
      const fb = $('#feedback');
      if (result === 'correct') {
        row.classList.add('win');
        fb.textContent = '';
      } else if (result === 'sign') {
        fb.textContent = '± Right size, wrong sign — check your signs.';
      } else if (result === 'close') {
        fb.textContent = '≈ Close! Within 10% of the answer.';
      } else {
        fb.textContent = game.guesses.length < MAX_TRIES ? `Not quite — ${MAX_TRIES - game.guesses.length} ${MAX_TRIES - game.guesses.length === 1 ? 'try' : 'tries'} left.` : '';
      }
      if (game.guesses.filter((_, i) => game.results[i] !== 'correct').length === HINT_AFTER && !isOver()) {
        toast('💡 Hint unlocked');
      }
      renderHint();
      if (isOver()) {
        $('#keyboard').hidden = true;
        if (game.status === 'lost') fb.textContent = '';
        renderSolution();
        setTimeout(() => {
          $('#solution').scrollIntoView({ behavior: 'smooth', block: 'start' });
          if (game.onDay) setTimeout(openStats, 900);
        }, result === 'correct' ? 900 : 200);
      }
    }, done);
  }

  function buildKeyboard() {
    const kb = $('#keyboard');
    const rows = [
      ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'],
      ['Enter', '-', '.', '/', 'Backspace'],
    ];
    const label = { Enter: 'ENTER', '-': '−', Backspace: '<svg viewBox="0 0 24 24"><path d="M21 5H9l-6 7 6 7h12z"/><path d="M17 9.5l-5 5M12 9.5l5 5"/></svg>' };
    rows.forEach(r => {
      const row = el('div', 'krow');
      r.forEach(k => {
        const b = el('button', 'key' + (k.length > 1 ? ' wide' : ''), label[k] || k);
        b.type = 'button';
        b.dataset.key = k;
        b.setAttribute('aria-label', { Enter: 'Submit answer', Backspace: 'Delete', '-': 'Minus', '.': 'Decimal point', '/': 'Fraction bar' }[k] || k);
        row.appendChild(b);
      });
      kb.appendChild(row);
    });
    kb.addEventListener('click', e => {
      const b = e.target.closest('.key');
      if (b) {
        press(b.dataset.key);
        b.blur();
      }
    });
    document.addEventListener('keydown', e => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (document.querySelector('dialog[open]')) return;
      if (/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)) return;
      let k = e.key;
      if (k === '−' || k === 'Subtract') k = '-';
      if (k === 'Enter' || k === 'Backspace' || /^[0-9.\/-]$/.test(k)) {
        e.preventDefault();
        press(k);
      }
    });
  }

  // ----------------------------------------------------------------- stats

  function computeStats() {
    const finished = Object.entries(store.games).filter(([, g]) => g.status !== 'playing');
    const played = finished.length;
    const wins = finished.filter(([, g]) => g.status === 'won');
    const dist = [0, 0, 0, 0];
    wins.forEach(([, g]) => dist[g.guesses.length - 1]++);
    const losses = played - wins.length;

    // Streaks only count puzzles solved on their own day.
    const onDayWin = d => {
      const g = store.games[d];
      return g && g.status === 'won' && g.onDay;
    };
    const today = currentDailyDate();
    let cur = 0;
    let d = today;
    const todayG = store.games[today];
    if (!todayG || todayG.status === 'playing') d = addDays(today, -1);
    while (d >= FIRST && onDayWin(d)) {
      cur++;
      d = addDays(d, -1);
    }
    let max = 0, run = 0;
    for (let x = FIRST; x <= today; x = addDays(x, 1)) {
      run = onDayWin(x) ? run + 1 : 0;
      max = Math.max(max, run);
    }

    const topics = {};
    TOPICS.forEach(t => (topics[t] = { played: 0, won: 0 }));
    finished.forEach(([date, g]) => {
      const qq = BY_DATE.get(date);
      if (!qq) return;
      topics[qq.topic].played++;
      if (g.status === 'won') topics[qq.topic].won++;
    });
    return { played, wins: wins.length, losses, dist, cur, max, topics };
  }

  let countdownTimer = null;

  function openStats() {
    const s = computeStats();
    const winPct = s.played ? Math.round((100 * s.wins) / s.played) : 0;
    const maxBar = Math.max(1, ...s.dist, s.losses);
    const lastN = q && game && game.status === 'won' && store.games[q.date] ? game.guesses.length : 0;

    const distRows = s.dist.map((n, i) => `
      <div class="dist-row"><span>${i + 1}</span>
        <div class="dist-bar ${lastN === i + 1 ? 'highlight' : ''}" style="--w:${Math.max(7, (100 * n) / maxBar)}%">${n}</div></div>`).join('') + `
      <div class="dist-row"><span>X</span><div class="dist-bar" style="--w:${Math.max(7, (100 * s.losses) / maxBar)}%">${s.losses}</div></div>`;

    const topicRows = Object.entries(s.topics)
      .sort((a, b) => b[1].played - a[1].played || a[0].localeCompare(b[0]))
      .map(([t, v]) => {
        const pct = v.played ? Math.round((100 * v.won) / v.played) : 0;
        return `<div class="topic-row"><div class="topic-head"><span>${t}</span><span>${v.won}/${v.played}${v.played ? ` · ${pct}%` : ''}</span></div>
          <div class="meter"><i style="--w:${pct}%"></i></div></div>`;
      }).join('');

    const showCountdown = sgToday() < LAST;
    $('#stats-body').innerHTML = `
      <h2 id="stats-title">Statistics</h2>
      <div class="stat-grid">
        <div><div class="stat-num">${s.played}</div><div class="stat-label">Played</div></div>
        <div><div class="stat-num">${winPct}</div><div class="stat-label">Win %</div></div>
        <div><div class="stat-num">${s.cur}</div><div class="stat-label">Current streak</div></div>
        <div><div class="stat-num">${s.max}</div><div class="stat-label">Max streak</div></div>
      </div>
      <h3>Guess distribution</h3>
      ${s.played ? distRows : '<p class="empty">Finish a puzzle to see your distribution.</p>'}
      <h3>Progress by topic</h3>
      ${topicRows}
      <div class="stats-footer">
        ${showCountdown ? `<div><div class="countdown-label">Next puzzle</div><div class="countdown" id="countdown">--:--:--</div></div>` : '<div class="empty">The series is complete — replay any day from the archive.</div>'}
        ${game && isOver() ? `<button class="btn" id="stats-share">Share</button>` : ''}
      </div>`;
    const sb = $('#stats-share');
    if (sb) sb.addEventListener('click', share);
    openModal('#modal-stats');
    if (showCountdown) {
      const tick = () => {
        const c = $('#countdown');
        if (!c) return;
        const now = Date.now();
        const next = (Math.floor((now + SG_OFFSET_MS) / DAY_MS) + 1) * DAY_MS - SG_OFFSET_MS;
        const left = Math.max(0, next - now);
        const h = Math.floor(left / 3600000), m = Math.floor((left % 3600000) / 60000), sec = Math.floor((left % 60000) / 1000);
        c.textContent = [h, m, sec].map(x => String(x).padStart(2, '0')).join(':');
      };
      tick();
      clearInterval(countdownTimer);
      countdownTimer = setInterval(tick, 1000);
    }
  }

  // --------------------------------------------------------------- archive

  let archiveTopic = 'all';

  function openArchive() {
    renderArchive();
    openModal('#modal-archive');
  }

  function renderArchive() {
    const today = currentDailyDate();
    const avail = QUESTIONS.filter(x => x.date <= today);
    const solved = avail.filter(x => (store.games[x.date] || {}).status === 'won').length;
    const body = $('#archive-body');
    const opts = ['<option value="all">All topics</option>']
      .concat(TOPICS.map(t => `<option value="${t}" ${archiveTopic === t ? 'selected' : ''}>${t}</option>`)).join('');
    body.innerHTML = `
      <h2 id="archive-title">Past puzzles</h2>
      <div class="archive-tools">
        <select id="archive-topic" aria-label="Filter by topic">${opts}</select>
        <span class="archive-summary">Solved ${solved} of ${avail.length} available</span>
      </div>
      <div class="legend"><span><i class="l-won"></i>Solved</span><span><i class="l-lost"></i>Missed</span><span><i class="l-progress"></i>In progress</span><span><i></i>Not played</span></div>
      <div class="months" id="months"></div>`;
    const months = $('#months');
    let y = +FIRST.slice(0, 4), m = +FIRST.slice(5, 7);
    const lastY = +today.slice(0, 4), lastM = +today.slice(5, 7);
    const blocks = [];
    while (y < lastY || (y === lastY && m <= lastM)) {
      blocks.push(monthBlock(y, m, today));
      m++;
      if (m > 12) { m = 1; y++; }
    }
    blocks.reverse().forEach(b => months.appendChild(b)); // newest month first
    $('#archive-topic').addEventListener('change', e => {
      archiveTopic = e.target.value;
      renderArchive();
    });
  }

  function monthBlock(y, m, today) {
    const wrap = el('div', 'month');
    const name = new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString('en-SG', { month: 'long', year: 'numeric', timeZone: 'UTC' });
    wrap.appendChild(el('h4', '', name));
    const cal = el('div', 'cal');
    ['M', 'T', 'W', 'T', 'F', 'S', 'S'].forEach(d => cal.appendChild(el('div', 'dow', d)));
    const first = new Date(Date.UTC(y, m - 1, 1));
    const lead = (first.getUTCDay() + 6) % 7; // Monday-first
    for (let i = 0; i < lead; i++) cal.appendChild(el('div', 'day blank'));
    const daysIn = new Date(Date.UTC(y, m, 0)).getUTCDate();
    for (let d = 1; d <= daysIn; d++) {
      const iso = `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
      const b = el('button', 'day', String(d));
      b.type = 'button';
      const qq = BY_DATE.get(iso);
      if (!qq || iso > today) {
        b.disabled = true;
        if (!qq) b.classList.add('out');
      } else {
        const g = store.games[iso];
        if (g) b.classList.add(g.status === 'won' ? 'won' : g.status === 'lost' ? 'lost' : g.guesses.length ? 'progress' : '');
        if (iso === today) b.classList.add('today');
        if (q && iso === q.date) b.classList.add('current');
        if (archiveTopic !== 'all' && qq.topic !== archiveTopic) b.classList.add('dim');
        b.title = `#${qq.id} · ${qq.topic}`;
        b.setAttribute('aria-label', `${prettyDate(iso)}, puzzle ${qq.id}, ${qq.topic}${g ? ', ' + g.status : ''}`);
        b.addEventListener('click', () => {
          closeModals();
          go(iso);
        });
      }
      cal.appendChild(b);
    }
    wrap.appendChild(cal);
    return wrap;
  }

  function playRandom() {
    const today = currentDailyDate();
    const pool = QUESTIONS.filter(x => x.date < today && !(store.games[x.date] && store.games[x.date].status !== 'playing'));
    if (!pool.length) return toast("You've finished every available puzzle!");
    go(pool[Math.floor(Math.random() * pool.length)].date);
  }

  // ----------------------------------------------------------------- share

  function share() {
    const n = game.status === 'won' ? game.guesses.length : 'X';
    const lines = [
      `Amathle #${q.id} ${n}/${MAX_TRIES} ${q.difficulty >= 3 ? '★★★' : '★★'}${q.date !== currentDailyDate() ? ' (archive)' : ''}`,
      q.topic,
      game.results.map(r => EMOJI[r]).join(''),
      location.origin + location.pathname,
    ];
    const text = lines.join('\n');
    if (navigator.share && /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent)) {
      navigator.share({ text }).catch(() => {});
      return;
    }
    const copy = navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject();
    copy.then(() => toast('Copied results to clipboard')).catch(() => toast('Could not copy — your browser blocked it'));
  }

  // ---------------------------------------------------------------- modals

  function openModal(sel) {
    closeModals();
    const d = $(sel);
    if (typeof d.showModal === 'function') d.showModal();
    else d.setAttribute('open', '');
  }

  function closeModals() {
    document.querySelectorAll('dialog[open]').forEach(d => (d.close ? d.close() : d.removeAttribute('open')));
    clearInterval(countdownTimer);
  }

  function wireModals() {
    document.querySelectorAll('dialog').forEach(d => {
      d.addEventListener('click', e => {
        if (e.target === d || e.target.closest('[data-close]')) {
          d.close();
          if (d.id === 'modal-stats') clearInterval(countdownTimer);
        }
      });
    });
    $('#btn-help').addEventListener('click', () => openModal('#modal-help'));
    $('#btn-stats').addEventListener('click', openStats);
    $('#btn-archive').addEventListener('click', openArchive);
    $('#btn-theme').addEventListener('click', toggleTheme);
    $('#brand-link').addEventListener('click', e => {
      e.preventDefault();
      go(currentDailyDate());
    });
  }

  // ----------------------------------------------------------------- theme

  function effectiveTheme() {
    const t = document.documentElement.dataset.theme;
    if (t) return t;
    return window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }

  function toggleTheme() {
    const next = effectiveTheme() === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    store.theme = next;
    save();
    syncThemeColor();
  }

  function syncThemeColor() {
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = effectiveTheme() === 'dark' ? '#121213' : '#ffffff';
  }

  // --------------------------------------------------------------- routing

  function dateFromHash() {
    const h = decodeURIComponent(location.hash.replace(/^#\/?/, ''));
    if (/^\d{4}-\d{2}-\d{2}$/.test(h) && BY_DATE.has(h) && h <= currentDailyDate()) return h;
    return null;
  }

  function go(date) {
    const target = date === currentDailyDate() ? '' : '#' + date;
    if (location.hash !== target && !(target === '' && location.hash === '')) {
      history.pushState(null, '', target || location.pathname + location.search);
    }
    startPuzzle(date);
  }

  window.addEventListener('popstate', () => startPuzzle(dateFromHash() || currentDailyDate()));
  window.addEventListener('hashchange', () => startPuzzle(dateFromHash() || currentDailyDate()));

  // Roll over to the new puzzle if the tab is left open past midnight SGT.
  let lastDaily = currentDailyDate();
  setInterval(() => {
    const now = currentDailyDate();
    if (now !== lastDaily) {
      const wasOnDaily = q && q.date === lastDaily;
      lastDaily = now;
      if (wasOnDaily && (!game.guesses.length || isOver())) {
        toast('A new puzzle is out!');
        go(now);
      }
    }
  }, 30000);

  // ------------------------------------------------------------------ boot

  buildKeyboard();
  wireModals();
  syncThemeColor();
  startPuzzle(dateFromHash() || currentDailyDate());
  if (!store.seenHelp) {
    store.seenHelp = true;
    save();
    openModal('#modal-help');
  }
})();
