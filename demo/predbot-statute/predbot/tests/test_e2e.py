import json
import os
import re
import subprocess
import threading
import unittest
import urllib.request

from predbot.server import DEFAULT_STATIC_DIR, create_server

MODEL_DIR = os.environ.get("PREDBOT_MODEL_DIR", os.path.expanduser("~/data/ban-an-model-v2"))


class StaticAssetsE2ETest(unittest.TestCase):
    def setUp(self):
        self.httpd = create_server("127.0.0.1", 0, lambda _: {"unrecognised": True})
        self.base_url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def test_static_assets_and_design_tokens_served(self):
        checks = [
            ("/", ['id="composer"', 'maxlength="12000"', 'id="trimmed-note"', 'id="char-count"']),
            ("/tokens.css", ["--color-paper:", "--font-display:", "--radius-card: 0"]),
            ("/base.css", ["prefers-reduced-motion", "overflow-x: clip"]),
            ("/statute.css", [".ruling__meta", ".composer__count", ".cases__trimmed"]),
            ("/statute.js", ["fetch('/assess'", "stillReading", "netErr", "retry", "an_treo", "khong_tuoc_tu_do"]),
        ]
        for path, markers in checks:
            with urllib.request.urlopen(self.base_url + path, timeout=5) as r:
                self.assertEqual(r.status, 200)
                text = r.read().decode("utf-8")
                for marker in markers:
                    self.assertIn(marker, text, f"Missing {marker!r} in {path}")
            if path == "/statute.css":
                self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b", text), "Literal hex color found in statute.css")

    def test_frontend_js_interactions_lang_toggle_retry_and_20_case_cap(self):
        static_dir = DEFAULT_STATIC_DIR
        js_harness = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const staticDir = process.argv[1];
const jsCode = fs.readFileSync(path.join(staticDir, 'statute.js'), 'utf8');

class Elem {
  constructor(tag, id = null, cls = '') {
    this.tagName = tag.toUpperCase();
    this.id = id;
    this.className = cls;
    this.dataset = {};
    this.attributes = {};
    this.children = [];
    this.parentNode = null;
    this.hidden = false;
    this.disabled = false;
    this.value = '';
    this.placeholder = '';
    this.lang = '';
    this.type = '';
    this.scope = '';
    this._text = '';
    this.listeners = {};
  }
  get textContent() {
    if (this.children.length === 0) return this._text;
    return this._text + this.children.map((c) => (typeof c === 'string' ? c : c.textContent)).join('');
  }
  set textContent(v) {
    this.children = [];
    this._text = v == null ? '' : String(v);
  }
  get firstElementChild() {
    return this.children.find((c) => typeof c !== 'string') || null;
  }
  append(...nodes) {
    for (const n of nodes) {
      if (typeof n === 'object' && n !== null) n.parentNode = this;
      this.children.push(n);
    }
  }
  removeChild(child) {
    const i = this.children.indexOf(child);
    if (i >= 0) this.children.splice(i, 1);
  }
  replaceChildren(...nodes) {
    this.children = [];
    this._text = '';
    this.append(...nodes);
  }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return this.attributes[k] ?? null; }
  removeAttribute(k) { delete this.attributes[k]; }
  addEventListener(ev, fn) { (this.listeners[ev] = this.listeners[ev] || []).push(fn); }
  dispatchEvent(ev, payload = {}) {
    const e = { target: this, preventDefault() { this.defaultPrevented = true; }, ...payload };
    for (const fn of (this.listeners[ev] || [])) fn(e);
    if (this.parentNode && ev === 'click') this.parentNode.dispatchEvent('click', { ...e, target: e.target });
  }
  click() { this.dispatchEvent('click', { target: this }); }
  closest(sel) {
    if (sel.startsWith('.') && this.className.split(/\s+/).includes(sel.slice(1))) return this;
    return this.parentNode && this.parentNode.closest ? this.parentNode.closest(sel) : null;
  }
  scrollIntoView() {}
  focus() {}
  querySelectorAll(sel) {
    const out = [];
    const visit = (node) => {
      if (typeof node !== 'object' || !node) return;
      if (matches(node, sel)) out.push(node);
      for (const c of (node.children || [])) visit(c);
    };
    for (const c of this.children) visit(c);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

function matches(el, sel) {
  if (sel === 'button[type="submit"]') return el.tagName === 'BUTTON' && el.type === 'submit';
  if (sel === '[data-i18n]') return 'i18n' in el.dataset;
  if (sel === '[data-i18n-placeholder]') return 'i18nPlaceholder' in el.dataset;
  if (sel === '[data-i18n-label]') return 'i18nLabel' in el.dataset;
  if (sel === '[data-lang]') return 'lang' in el.dataset;
  if (sel.startsWith('.')) return (el.className || '').split(/\s+/).includes(sel.slice(1));
  if (sel === 'tr[aria-current="true"]') return el.tagName === 'TR' && el.getAttribute('aria-current') === 'true';
  return el.tagName === sel.toUpperCase();
}

const root = new Elem('html');
const byId = {};
function reg(el) { if (el.id) byId[el.id] = el; return el; }

const scopeP = new Elem('p', null, 'bar__scope'); scopeP.dataset.i18n = 'scope';
const langBox = new Elem('div', null, 'lang'); langBox.dataset.i18nLabel = 'langLabel';
const btnVi = new Elem('button'); btnVi.dataset.lang = 'vi';
const btnEn = new Elem('button'); btnEn.dataset.lang = 'en';
langBox.append(btnVi, btnEn);
const btnReset = reg(new Elem('button', 'reset', 'btn btn--secondary')); btnReset.dataset.i18n = 'reset';

const opening = reg(new Elem('section', 'opening', 'opening'));
const starters = reg(new Elem('ul', 'starters'));
const s1 = new Elem('button', null, 'sample'); s1.dataset.i18n = 's1';
const li1 = new Elem('li'); li1.append(s1); starters.append(li1);
opening.append(starters);

const trimmed = reg(new Elem('p', 'trimmed-note', 'cases__trimmed')); trimmed.hidden = true; trimmed.dataset.i18n = 'trimmed';
const cases = reg(new Elem('ol', 'cases', 'cases'));

const form = reg(new Elem('form', 'composer', 'composer'));
const input = reg(new Elem('textarea', 'facts')); input.dataset.i18nPlaceholder = 'placeholder';
const submit = new Elem('button', null, 'btn btn--primary'); submit.type = 'submit'; submit.dataset.i18n = 'submit';
const charCount = reg(new Elem('span', 'char-count', 'composer__count')); charCount.hidden = true;
form.append(input, submit, charCount);
form.requestSubmit = () => form.dispatchEvent('submit');

root.append(scopeP, langBox, btnReset, opening, trimmed, cases, form);

let fetchCalls = 0;
let nextMode = 's1';
const mock250 = {
  offence: { article: 250, name: { vi: 'vận chuyển trái phép chất ma túy', en: 'illegal transport of narcotics' }, nameVi: 'Vận chuyển trái phép chất ma túy' },
  clause: 4,
  why: { vi: 'Khối lượng heroin là 150 gam.', en: 'The weight of heroin is 150 g.' },
  ladder: [
    { min: 2, max: 7, life: false, death: false, when: { vi: 'k1', en: 'c1' } },
    { min: 7, max: 15, life: false, death: false, when: { vi: 'k2', en: 'c2' } },
    { min: 15, max: 20, life: false, death: false, when: { vi: 'k3', en: 'c3' } },
    { min: 20, max: 20, life: true, death: true, when: { vi: 'k4', en: 'c4' } },
  ],
  mitigating: [{ vi: 'thành khẩn khai báo', en: 'honest confession' }, { vi: 'phạm tội lần đầu', en: 'first offence' }],
  aggravating: [],
  penaltyType: 'an_treo',
  probabilities: { tu_co_thoi_han: 0.25, an_treo: 0.70, khong_tuoc_tu_do: 0.05 },
  estimateMonths: 24,
  estimateYears: 2.0,
};

const store = {};
const sandbox = {
  console,
  setTimeout: (fn) => { return 1; },
  clearTimeout: () => {},
  localStorage: { getItem: (k) => store[k] || null, setItem: (k, v) => { store[k] = v; } },
  document: {
    title: '',
    documentElement: { lang: 'vi' },
    getElementById: (id) => byId[id] || null,
    createElement: (t) => new Elem(t),
    querySelectorAll: (s) => root.querySelectorAll(s),
  },
  fetch: async () => {
    fetchCalls += 1;
    if (nextMode === 'fail') throw new Error('offline');
    if (nextMode === 'unknown') return { ok: true, json: async () => ({ unrecognised: true }) };
    return { ok: true, json: async () => mock250 };
  },
};

vm.runInNewContext(jsCode, sandbox);

(async () => {
  const assert = (cond, msg) => { if (!cond) { console.error('FAIL:', msg); process.exit(1); } };

  // 1. Starter click -> suspended sentence, 20-year fixed clause, Article 54 note
  s1.click();
  await new Promise((r) => setImmediate(r));
  assert(fetchCalls === 1, 'expected 1 fetch call');
  assert(opening.hidden === true, 'opening should hide');
  const viText = cases.textContent;
  assert(viText.includes('hưởng án treo'), 'expected VI suspended label');
  assert(viText.includes('20 năm tù, tù chung thân hoặc tử hình'), 'expected fixed 20y VI clause formatting');
  assert(viText.includes('Điều 54'), 'expected Article 54 finding for 2 mitigating');
  assert(cases.querySelectorAll('tr[aria-current="true"]').length === 1, 'expected 1 active clause row');
  const origFacts = cases.querySelector('.facts').textContent;

  // 2. Toggle to English -> re-renders without calling fetch again, preserves user facts verbatim
  btnEn.click();
  assert(fetchCalls === 1, 'lang toggle must NOT call fetch again');
  assert(sandbox.document.documentElement.lang === 'en', 'html lang must update');
  const enText = cases.textContent;
  assert(enText.includes('(suspended)'), 'expected EN suspended label');
  assert(enText.includes('20 years, life or death'), 'expected fixed 20y EN clause formatting');
  assert(enText.includes('Penalty probabilities:'), 'expected EN probability meta');
  assert(cases.querySelector('.facts').textContent === origFacts, 'facts quotation must stay untranslated');

  // 3. Service error + Retry recovery
  btnVi.click();
  nextMode = 'fail';
  input.value = 'Trộm 10 triệu';
  form.dispatchEvent('submit');
  await new Promise((r) => setImmediate(r));
  assert(cases.textContent.includes('Không thể kết nối'), 'expected VI network error');
  const retryBtn = cases.querySelector('.error-retry');
  assert(retryBtn !== null, 'expected retry button');
  nextMode = 's1';
  retryBtn.click();
  await new Promise((r) => setImmediate(r));
  assert(!cases.textContent.includes('Không thể kết nối'), 'retry should replace error with ruling');

  // 4. Character counter at >= 10,000 chars
  input.value = 'x'.repeat(10500);
  input.dispatchEvent('input');
  assert(charCount.hidden === false && charCount.textContent === '10 500 / 12 000', 'expected formatted char counter');

  // 5. 20-case DOM cap
  nextMode = 'unknown';
  for (let k = 0; k < 21; k++) {
    input.value = 'case ' + k;
    form.dispatchEvent('submit');
    await new Promise((r) => setImmediate(r));
  }
  assert(cases.children.length === 20, 'DOM cases must cap at 20');
  assert(trimmed.hidden === false, 'trimmed note must show above 20 cases');
  console.log('JS_UI_OK');
})();
"""
        proc = subprocess.run(["node", "-e", js_harness, static_dir], capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("JS_UI_OK", proc.stdout)


@unittest.skipUnless(os.path.isdir(MODEL_DIR), f"Model directory not present: {MODEL_DIR}")
class LiveModelE2ETest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from predbot.engine import ModelEngine

        cls.engine = ModelEngine(MODEL_DIR)
        cls.httpd = create_server("127.0.0.1", 0, cls.engine.assess_text)
        cls.base_url = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_four_crime_group_starters_and_bilingual_contract(self):
        prompts = [
            ("Trộm xe máy trị giá 60 triệu đồng, phạm tội lần đầu, thành khẩn khai báo và đã trả lại tài sản, đang tại ngoại", 173, 2),
            ("Bị bắt quả tang tàng trữ trái phép 12 gam heroin để sử dụng, đang bị tạm giam", 249, 2),
            ("Uống rượu say lái xe ô tô gây tai nạn làm chết 1 người rồi bỏ chạy khỏi hiện trường", 260, 2),
            ("Đánh bạc bằng hình thức xóc đĩa với tổng số tiền trên chiếu bạc 65 triệu đồng, thành khẩn khai báo, đang tại ngoại", 321, 2),
            ("Caught transporting 150 grams of heroin across provinces", 250, 4),
        ]
        for facts, exp_art, exp_clause in prompts:
            req = urllib.request.Request(
                self.base_url + "/assess",
                data=json.dumps({"facts": facts}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read())
            self.assertEqual((data["offence"]["article"], data["clause"]), (exp_art, exp_clause))
            self.assertEqual(set(data["why"].keys()), {"vi", "en"})
            self.assertGreaterEqual(len(data["ladder"]), 2)
            self.assertIn(data["penaltyType"], ("tu_co_thoi_han", "an_treo", "khong_tuoc_tu_do"))


if __name__ == "__main__":
    unittest.main()
