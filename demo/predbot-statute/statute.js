// PredBot client: bilingual court-record UI backed by POST /assess (ban-an-model-v2).

const L = (vi, en) => ({ vi, en });
let lang = (() => { try { return localStorage.getItem('predbot-lang') || 'vi'; } catch { return 'vi'; } })();
const tr = (x) => (typeof x === 'string' ? x : x[lang]);

const MAX_CHARS = 12000;
const WARN_CHARS = 10000;
const MAX_DOM_CASES = 20;
const SLOW_MS = 10000;

const UI = {
  scope: L('Bộ luật Hình sự 2015, sửa đổi, bổ sung năm 2017', 'Penal Code of Viet Nam, 2015, amended 2017'),
  langLabel: L('Ngôn ngữ', 'Language'),
  reset: L('Vụ việc mới', 'New case'),
  title: L('Nêu tình tiết. PredBot tìm điều luật.', 'State the facts. PredBot finds the article.'),
  lead: L(
    'Mô tả hành vi (trộm cắp, ma túy, giao thông đường bộ, đánh bạc) hoặc dán nội dung bản án sơ thẩm. Mô hình PhoBERT + LightGBM dự đoán loại hình phạt, mức án và đối chiếu khung điều khoản.',
    'Describe the facts (theft, narcotics, road traffic, or gambling) or paste a first-instance judgment excerpt. The PhoBERT + LightGBM model estimates penalty type, duration, and applicable clause.'
  ),
  samples: L('Hoặc mở một vụ việc mẫu', 'Or open a sample case'),
  s1: L(
    'Trộm xe máy trị giá 60 triệu đồng, phạm tội lần đầu, thành khẩn khai báo và đã trả lại tài sản, đang tại ngoại',
    'Stole a motorbike worth 60 million VND, first offence, confessed, returned the property, on bail'
  ),
  s2: L(
    'Bị bắt quả tang tàng trữ trái phép 12 gam heroin để sử dụng, đang bị tạm giam',
    'Caught in the act holding 12 grams of heroin for personal use, currently in detention'
  ),
  s3: L(
    'Uống rượu say lái xe ô tô gây tai nạn làm chết 1 người rồi bỏ chạy khỏi hiện trường',
    'Drove a car drunk, caused an accident that killed one person, then fled the scene'
  ),
  s4: L(
    'Đánh bạc bằng hình thức xóc đĩa với tổng số tiền trên chiếu bạc 65 triệu đồng, thành khẩn khai báo, đang tại ngoại',
    'Gambled at xoc dia with 65 million VND on the mat, confessed honestly, on bail'
  ),
  factsLabel: L('Tình tiết vụ việc', 'Facts of the case'),
  placeholder: L(
    'Ví dụ: Bị bắt quả tang tàng trữ 12 gam heroin, đang bị tạm giam',
    'e.g. Caught holding 12 grams of heroin, currently in detention'
  ),
  submit: L('Dự đoán', 'Assess'),
  note: L(
    'Dự đoán từ mô hình học máy (PhoBERT v2 + LightGBM, 8 điều luật thuộc 4 nhóm tội), không phải tư vấn pháp lý. Hãy đối chiếu văn bản chính thức; Tòa án là cơ quan quyết định.',
    'Machine-learning estimate (PhoBERT v2 + LightGBM across 8 Penal Code articles in 4 crime groups), not legal advice. Verify against the official Code; the court decides.'
  ),
  case: L('Vụ việc', 'Case'),
  given: L('Tình tiết như đã trình bày', 'Facts as given'),
  reading: L('Đang tra cứu Bộ luật', 'Reading the Code'),
  stillReading: L('Vẫn đang xử lý…', 'Still processing…'),
  estimate: L('Mức hình phạt dự đoán', 'Estimated sentence'),
  clauseCol: L('Khoản', 'Clause'),
  whenCol: L('Áp dụng khi', 'Applies when'),
  termCol: L('Khung hình phạt', 'Term'),
  unknown1: L(
    'Tình tiết này không khớp với 8 điều luật mô hình hỗ trợ: trộm cắp tài sản (Điều 173), ma túy (Điều 249, 250, 251, 255), vi phạm giao thông đường bộ (Điều 260) và đánh bạc / tổ chức đánh bạc (Điều 321, 322).',
    'These facts match none of the 8 articles covered by the model: theft (Article 173), narcotics (Articles 249, 250, 251, 255), road traffic violations (Article 260), and gambling / organising gambling (Articles 321, 322).'
  ),
  unknown2: L(
    'Hãy nêu rõ hành vi thuộc một trong các nhóm trên, kèm giá trị tài sản, khối lượng ma túy, hậu quả tai nạn hoặc số tiền đánh bạc nếu có.',
    'Describe an act within those crime groups, along with any property value, drug weight, accident outcome, or gambling stakes.'
  ),
  netErr: L('Không thể kết nối. Vui lòng thử lại.', 'Could not connect. Please try again.'),
  retry: L('Thử lại', 'Retry'),
  trimmed: L('Đã ẩn các vụ việc cũ hơn', 'Older cases hidden'),
};

function fmtMonths(totalMonths) {
  const mTotal = Math.max(1, Math.round(totalMonths));
  const yrs = Math.floor(mTotal / 12);
  const mos = mTotal % 12;
  const parts = [];
  if (lang === 'vi') {
    if (yrs) parts.push(`${yrs} năm`);
    if (mos) parts.push(`${mos} tháng`);
    return parts.join(' ');
  }
  if (yrs) parts.push(`${yrs} year${yrs > 1 ? 's' : ''}`);
  if (mos) parts.push(`${mos} month${mos > 1 ? 's' : ''}`);
  return parts.join(' ');
}

function fmtHeadline(r) {
  const dur = fmtMonths(r.estimateMonths ?? Math.round((r.estimateYears || 1) * 12));
  if (r.penaltyType === 'khong_tuoc_tu_do') {
    return lang === 'vi' ? 'Cải tạo không giam giữ / Phạt tiền' : 'Non-custodial (probation or fine)';
  }
  if (r.penaltyType === 'an_treo') {
    return lang === 'vi' ? `${dur} tù (hưởng án treo)` : `${dur} (suspended)`;
  }
  return lang === 'vi' ? `${dur} tù` : dur;
}

function fmtProbs(probs) {
  if (!probs) return '';
  const raw = [probs.tu_co_thoi_han || 0, probs.an_treo || 0, probs.khong_tuoc_tu_do || 0];
  let p0 = Math.round(raw[0] * 100);
  let p1 = Math.round(raw[1] * 100);
  let p2 = 100 - p0 - p1;
  if (p2 < 0) { p2 = 0; p0 = Math.max(0, 100 - p1); }
  if (lang === 'vi') {
    return `Xác suất loại hình phạt: Tù giam ${p0}% · Án treo ${p1}% · Không giam giữ ${p2}%`;
  }
  return `Penalty probabilities: Prison ${p0}% · Suspended ${p1}% · Non-custodial ${p2}%`;
}

function span(b) {
  const extra = [b.life && L('tù chung thân', 'life'), b.death && L('tử hình', 'death')].filter(Boolean).map(tr);
  if (b.min === 20 && b.max === 20) {
    if (lang === 'vi') return `20 năm tù${extra.length ? `, ${extra.join(' hoặc ')}` : ''}`;
    return `20 years${extra.length ? `, ${extra.join(' or ')}` : ''}`;
  }
  if (lang === 'vi') {
    const lo = b.min < 1 ? `${Math.round(b.min * 12)} tháng` : `${b.min} năm`;
    return `từ ${lo} đến ${b.max} năm tù${extra.length ? `, ${extra.join(' hoặc ')}` : ''}`;
  }
  const lo = b.min < 1 ? `${Math.round(b.min * 12)} months` : `${b.min}`;
  return `${lo} to ${b.max} years${extra.length ? `, ${extra.join(' or ')}` : ''}`;
}

function list(xs) {
  if (xs.length < 2) return xs.join('');
  return `${xs.slice(0, -1).join('; ')}${lang === 'vi' ? ' và ' : ' and '}${xs.at(-1)}`;
}

// ---------- DOM ----------
const cases = document.getElementById('cases');
const trimmedNote = document.getElementById('trimmed-note');
const opening = document.getElementById('opening');
const form = document.getElementById('composer');
const input = document.getElementById('facts');
const charCount = document.getElementById('char-count');
const submit = form.querySelector('button[type="submit"]');
const history = []; // { id, text, state: 'pending'|'ok'|'unrecognised'|'error', result, slow, body, pendingLabel }

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

function item(parent, chunks) {
  const li = el('li');
  chunks.forEach((x) => li.append(typeof x === 'string' ? x : el('strong', null, x.b)));
  parent.append(li);
}

function findingsFor(r) {
  const { offence, clause, why, ladder, mitigating, aggravating } = r;
  const b = ladder[clause - 1];
  const mit = mitigating || [];
  const agg = aggravating || [];
  const ol = el('ol', 'findings');
  if (lang === 'vi') {
    item(ol, ['Hành vi được mô tả có dấu hiệu của ', { b: `tội ${tr(offence.name)}` }, `, quy định tại Điều ${offence.article}.`]);
    item(ol, [`${tr(why)} Áp dụng `, { b: `khoản ${clause}` }, `, khung hình phạt ${span(b)}.`]);
    item(ol, [mit.length ? `Tình tiết giảm nhẹ (Điều 51): ${list(mit.map(tr))}.` : 'Không có tình tiết giảm nhẹ (Điều 51).']);
    item(ol, [agg.length ? `Tình tiết tăng nặng (Điều 52): ${list(agg.map(tr))}.` : 'Không tính thêm tình tiết tăng nặng (Điều 52).']);
    if (mit.length >= 2) item(ol, ['Có từ hai tình tiết giảm nhẹ trở lên, Điều 54 cho phép Tòa án quyết định hình phạt dưới mức thấp nhất của khung.']);
  } else {
    item(ol, ['The facts show signs of ', { b: tr(offence.name) }, `, Article ${offence.article} (${offence.nameVi}).`]);
    item(ol, [`${tr(why)} `, { b: `Clause ${clause}` }, ` applies, carrying ${span(b)}.`]);
    item(ol, [mit.length ? `In mitigation (Article 51): ${list(mit.map(tr))}.` : 'No mitigating circumstance (Article 51) is stated.']);
    item(ol, [agg.length ? `In aggravation (Article 52): ${list(agg.map(tr))}.` : 'No further aggravating circumstance (Article 52) is counted.']);
    if (mit.length >= 2) item(ol, ['With two or more mitigating circumstances, Article 54 allows a term below the clause minimum.']);
  }
  return ol;
}

function renderRuling(r, body) {
  const { offence, clause, ladder, probabilities } = r;
  const b = ladder[clause - 1];
  const art = lang === 'vi' ? `Điều ${offence.article}` : `Article ${offence.article}`;
  const cl = lang === 'vi' ? `khoản ${clause}` : `clause ${clause}`;

  const ruling = el('div', 'ruling');
  ruling.append(
    el('p', 'label', tr(UI.estimate)),
    el('p', 'ruling__term', fmtHeadline(r)),
    el('p', 'ruling__cite', lang === 'vi' ? `${art}, ${cl}, trong khung ${span(b)}` : `${art}, ${cl}, within ${span(b)}`)
  );
  if (probabilities) {
    ruling.append(el('p', 'ruling__meta', fmtProbs(probabilities)));
  }

  const table = el('table', 'ladder');
  table.append(el('caption', null, lang === 'vi' ? `${art}, các khoản` : `${art}, every clause`));
  const head = el('thead');
  const hr = el('tr');
  [UI.clauseCol, UI.whenCol, UI.termCol].forEach((h) => {
    const th = el('th', null, tr(h));
    th.scope = 'col';
    hr.append(th);
  });
  head.append(hr);
  table.append(head);

  const tb = el('tbody');
  ladder.forEach((row, i) => {
    const trow = el('tr');
    if (i + 1 === clause) trow.setAttribute('aria-current', 'true');
    trow.append(el('td', null, `${i + 1}`), el('td', null, tr(row.when)), el('td', null, span(row)));
    tb.append(trow);
  });
  table.append(tb);
  body.append(findingsFor(r), ruling, table);
}

function renderUnknown(body) {
  const f = el('ol', 'findings findings--error');
  item(f, [tr(UI.unknown1)]);
  item(f, [tr(UI.unknown2)]);
  body.append(f);
}

function renderError(entry, body) {
  const f = el('ol', 'findings findings--error');
  item(f, [tr(UI.netErr)]);
  const btn = el('button', 'btn btn--secondary error-retry', tr(UI.retry));
  btn.type = 'button';
  btn.addEventListener('click', () => requestAssessment(entry));
  body.append(f, btn);
}

function showPending(entry, body) {
  body.setAttribute('aria-busy', 'true');
  const wait = el('div');
  const lbl = el('p', 'label', tr(entry.slow ? UI.stillReading : UI.reading));
  entry.pendingLabel = lbl;
  wait.append(lbl, el('span', 'skeleton'), el('span', 'skeleton'), el('span', 'skeleton'));
  body.append(wait);
}

function caseShell(n, text) {
  const li = el('li', 'case');
  const head = el('header', 'case__head');
  head.append(el('h2', null, `${tr(UI.case)} ${n}`), el('p', 'label', tr(UI.given)));
  const q = el('blockquote', 'facts');
  q.textContent = text;
  head.append(q);
  const body = el('div');
  li.append(head, body);
  return { li, body };
}

function syncBusyButton() {
  submit.disabled = history.some((h) => h.state === 'pending');
}

function syncDomWindow() {
  trimmedNote.hidden = history.length <= MAX_DOM_CASES;
  while (cases.children.length > MAX_DOM_CASES) {
    cases.removeChild(cases.firstElementChild);
  }
}

async function requestAssessment(entry) {
  entry.state = 'pending';
  entry.slow = false;
  if (entry.body) {
    entry.body.replaceChildren();
    showPending(entry, entry.body);
  }
  syncBusyButton();

  const slowTimer = setTimeout(() => {
    if (entry.state === 'pending') {
      entry.slow = true;
      if (entry.pendingLabel) entry.pendingLabel.textContent = tr(UI.stillReading);
    }
  }, SLOW_MS);

  try {
    const res = await fetch('/assess', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ facts: entry.text }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    if (data && data.unrecognised) {
      entry.state = 'unrecognised';
      entry.result = null;
    } else {
      entry.state = 'ok';
      entry.result = data;
    }
  } catch {
    entry.state = 'error';
    entry.result = null;
  } finally {
    clearTimeout(slowTimer);
    entry.pendingLabel = null;
    if (entry.body) {
      entry.body.replaceChildren();
      entry.body.removeAttribute('aria-busy');
      if (entry.state === 'ok') renderRuling(entry.result, entry.body);
      else if (entry.state === 'unrecognised') renderUnknown(entry.body);
      else renderError(entry, entry.body);
    }
    syncBusyButton();
  }
}

function run(text) {
  opening.hidden = true;
  const entry = { id: history.length + 1, text, state: 'pending', result: null, slow: false, body: null, pendingLabel: null };
  history.push(entry);
  const { li, body } = caseShell(entry.id, text);
  entry.body = body;
  cases.append(li);
  syncDomWindow();
  li.scrollIntoView({ block: 'start' });
  requestAssessment(entry);
}

function rerenderCases() {
  cases.replaceChildren();
  trimmedNote.hidden = history.length <= MAX_DOM_CASES;
  const visible = history.slice(-MAX_DOM_CASES);
  history.forEach((h) => { h.body = null; h.pendingLabel = null; });
  visible.forEach((h) => {
    const { li, body } = caseShell(h.id, h.text);
    h.body = body;
    if (h.state === 'pending') showPending(h, body);
    else if (h.state === 'ok') renderRuling(h.result, body);
    else if (h.state === 'unrecognised') renderUnknown(body);
    else renderError(h, body);
    cases.append(li);
  });
}

function updateCharCounter() {
  const n = input.value.length;
  if (n >= WARN_CHARS) {
    const fmt = (v) => String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    charCount.textContent = `${fmt(n)} / ${fmt(MAX_CHARS)}`;
    charCount.hidden = false;
  } else {
    charCount.hidden = true;
  }
}

function applyLang() {
  document.documentElement.lang = lang;
  document.querySelectorAll('[data-i18n]').forEach((n) => { n.textContent = tr(UI[n.dataset.i18n]); });
  document.querySelectorAll('[data-i18n-placeholder]').forEach((n) => { n.placeholder = tr(UI[n.dataset.i18nPlaceholder]); });
  document.querySelectorAll('[data-i18n-label]').forEach((n) => n.setAttribute('aria-label', tr(UI[n.dataset.i18nLabel])));
  document.querySelectorAll('[data-lang]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.lang === lang)));
  document.title = lang === 'vi' ? 'PredBot, dự đoán hình phạt theo Bộ luật Hình sự' : 'PredBot, sentencing estimates under the Penal Code';
}

document.querySelectorAll('[data-lang]').forEach((b) => b.addEventListener('click', () => {
  if (b.dataset.lang === lang) return;
  lang = b.dataset.lang;
  try { localStorage.setItem('predbot-lang', lang); } catch { /* storage unavailable */ }
  applyLang();
  rerenderCases();
}));

input.addEventListener('input', updateCharCounter);

form.addEventListener('submit', (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  updateCharCounter();
  run(text);
});

input.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    form.requestSubmit();
  }
});

document.getElementById('starters').addEventListener('click', (e) => {
  const btn = e.target.closest('.sample');
  if (btn && !submit.disabled) run(btn.textContent);
});

document.getElementById('reset').addEventListener('click', () => {
  cases.replaceChildren();
  history.length = 0;
  trimmedNote.hidden = true;
  opening.hidden = false;
  syncBusyButton();
  input.focus();
});

applyLang();
