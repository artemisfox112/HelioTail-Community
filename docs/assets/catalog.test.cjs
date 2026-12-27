const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const script = fs.readFileSync(path.join(__dirname, 'catalog.js'), 'utf8');

// Supply a small slice of the real catalog markup. Run the shipped script unchanged.
function catalog(search = '', extraRows = []) {
  const handlers = {};
  const count = {};
  const form = {
    addEventListener(type, handler) { handlers[type] = handler; },
    querySelector() { return count; }
  };
  const query = { value: '' };
  const profile = { value: 'all', options: ['all', 'desktop', 'read'].map(value => ({ value })) };
  const rows = [
    ['desktop_screenshot', 'Capture the screen', 'desktop full'],
    ['read_file', 'Прочитать файл отчёта', 'read full'],
    ...extraRows
  ].map(([name, description, profiles]) => ({
    cells: [{ textContent: name }, { textContent: description }], dataset: { profiles }
  }));
  const group = { querySelectorAll: () => rows };
  const elements = { '.filters': form, '#query': query, '#profile': profile, '#empty': {}, table: {} };
  const document = {
    querySelector: id => elements[id],
    querySelectorAll: id => id === 'tbody' ? [group] : []
  };
  const location = new URL('https://example.org/tools/' + search);
  const history = { replaceState(_state, _title, url) { location.href = url; } };
  vm.runInNewContext(script, {
    document, location, history, window: { addEventListener() {} }, URL, URLSearchParams,
    requestAnimationFrame: callback => callback()
  });
  return {
    query, location,
    visible() { return rows.filter(r => !r.hidden).map(r => r.cells[0].textContent); },
    type(text) { query.value = text; handlers.input(); return this.visible(); }
  };
}

test('hyphenated tool name finds its snake_case entry', () => {
  assert.deepEqual(catalog().type('desktop-screenshot'), ['desktop_screenshot']);
});
test('case, underscores and extra spaces work', () => {
  const page = catalog();
  for (const text of ['DESKTOP_SCREENSHOT', 'desktop  screenshot', '  DeSkTop _- screenshot '])
    assert.deepEqual(page.type(text), ['desktop_screenshot']);
});
test('profile restrictions still apply', () => {
  const page = catalog('?profile=read');
  assert.deepEqual(page.type('desktop-screenshot'), []);
  assert.deepEqual(page.type(''), ['read_file']);
});
test('multi-word Cyrillic descriptions still match', () => {
  assert.deepEqual(catalog().type('ФАЙЛ прочитать'), ['read_file']);
});
test('a direct link prefills and runs the search', () => {
  const page = catalog('?q=desktop-screenshot');
  assert.equal(page.query.value, 'desktop-screenshot');
  assert.deepEqual(page.visible(), ['desktop_screenshot']);
});
test('typed queries stay out of the address bar', () => {
  const page = catalog();
  page.type('notes from work');
  assert.equal(page.location.search, '');
});
test('Unicode dashes and minus signs act like hyphens', () => {
  const page = catalog('', [['range_tool', 'Pages 1\u20135', 'read full']]);
  for (const dash of ['\u2010', '\u2011', '\u2012', '\u2013', '\u2014', '\u2015', '\u2212'])
    assert.deepEqual(page.type(`desktop${dash}screenshot`), ['desktop_screenshot']);
  assert.deepEqual(page.type(' desktop\u2013_\u2212screenshot '), ['desktop_screenshot']);
  assert.deepEqual(page.type('1-5'), ['range_tool']);
  assert.deepEqual(page.type('1\u20145'), ['range_tool']);
});
test('Cyrillic е and ё match identically in both directions', () => {
  const page = catalog('', [['note_tool', 'Заметка', 'read full']]);
  for (const text of ['ОТЧЕТА', 'отчета', 'отчёта', 'ОТЧЁТА'])
    assert.deepEqual(page.type(text), ['read_file']);
  for (const text of ['замётка', 'ЗАМЁТКА'])
    assert.deepEqual(page.type(text), ['note_tool']);
});
test('punctuation like dots and slashes remains distinct', () => {
  const page = catalog('', [['path_tool', 'Read a/b.txt', 'read full']]);
  assert.deepEqual(page.type('desktop.screenshot'), []);
  assert.deepEqual(page.type('desktop/screenshot'), []);
  assert.deepEqual(page.type('a/b.txt'), ['path_tool']);
  assert.deepEqual(page.type('a-b-txt'), ['path_tool']);
  assert.deepEqual(page.type('a b txt'), ['path_tool']);
  assert.deepEqual(page.type('a.b/txt'), []);
});
test('normalized queries respect profile restrictions and stay private', () => {
  const readOnly = catalog('?profile=read');
  assert.deepEqual(readOnly.type('desktop\u2013screenshot'), []);
  assert.deepEqual(readOnly.type('ОТЧЕТА'), ['read_file']);
  assert.equal(readOnly.location.search, '?profile=read');
  const desktopOnly = catalog('?profile=desktop');
  assert.deepEqual(desktopOnly.type('ОТЧЕТА'), []);
  assert.equal(desktopOnly.location.search, '?profile=desktop');
});
