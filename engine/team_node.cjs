'use strict';

// Child only. The caller stages selected files in a disposable AppContainer
// and enforces the process lifetime, including synchronous loops.
const { writeSync } = require('node:fs');
const path = require('node:path');
const { run } = require('node:test');
const { failureLine } = require('./team_line.cjs');
const root = process.cwd();
const files = process.argv.slice(2);
const modules = new Map();
const report = { ran: 0, skipped: 0, failures: 0, errors: 0, issues: [] };

// Keep ordinary test logs, warnings and diagnostics out of the report.
function discard(chunk, encoding, callback) {
  const done = typeof encoding === 'function' ? encoding : callback;
  if (typeof done === 'function') process.nextTick(done);
  return true;
}
process.stdout.write = process.stderr.write = discard;

function issue(mod, kind, line = 1) {
  mod.failed = true;
  report[kind === 'AssertionError' ? 'failures' : 'errors']++;
  if (report.issues.length >= 8) return;
  if (!Number.isInteger(line) || line < 1 || line > 50000) line = 1;
  const test = mod.name + ':Node.test_line_' + line;
  report.issues.push({ test, kind, line });
}

function classify(error) {
  const cause = error?.code === 'ERR_TEST_FAILURE' ? error.cause : error;
  switch (cause?.code) {
    case 'ERR_ASSERTION': return 'AssertionError';
    case 'MODULE_NOT_FOUND':
    case 'ERR_MODULE_NOT_FOUND': return 'ModuleNotFoundError';
  }
  if (cause instanceof SyntaxError) return 'SyntaxError';
  if (cause instanceof TypeError) return 'TypeError';
  if (cause instanceof ReferenceError) return 'NameError';
  return 'Error';
}

async function main() {
  if (!files.length || files.length > 12) return 2;
  for (const name of files) {
    const full = path.resolve(root, name);
    if (!/\.[cm]?js$/.test(name) || /[:\\]/.test(name) ||
        name.split('/').some(part => !part || part === '.' || part === '..') ||
        modules.has(full)) return 2;
    modules.set(full, { name, ran: 0, skipped: 0, failed: false });
  }

  let success = false;
  const stream = run({ files, isolation: 'none', concurrency: 1, timeout: 20000 });
  for await (const { type, data } of stream) {
    if (type === 'test:summary') success = data.success === true;
    if (type !== 'test:pass' && type !== 'test:fail') continue;
    const mod = modules.get(path.resolve(root, data.file || ''));
    if (!mod) {
      if (type === 'test:fail') issue(modules.values().next().value, 'IncompleteSuite');
      continue;
    }
    const { error, type: kind } = data.details;
    // Node synthesizes a successful file-level test for an empty module.
    const synthetic = data.nesting === 0 && data.line === 1 && data.column === 1 &&
      (data.name === mod.name || data.name === path.relative(root, data.file));
    const skipped = data.skip === true || typeof data.skip === 'string' ||
      data.todo === true || typeof data.todo === 'string';
    if (synthetic && !skipped && type === 'test:pass') continue;
    if (error?.failureType === 'subtestsFailed') continue;
    if ((!synthetic && kind === 'test') || skipped) {
      mod.ran++;
      if (skipped) mod.skipped++;
    }
    if (!skipped && type === 'test:fail') {
      const cause = error?.code === 'ERR_TEST_FAILURE' ? error.cause : error;
      const line = failureLine(cause, path.resolve(root, mod.name), data.line);
      issue(mod, classify(error), line);
    }
  }
  for (const mod of modules.values()) {
    report.ran += mod.ran;
    report.skipped += mod.skipped;
    if (!mod.failed && mod.ran === mod.skipped) {
      issue(mod, mod.ran ? 'AllSkipped' : 'NoTests');
    }
  }
  if (!success && !report.issues.length) issue(modules.values().next().value, 'IncompleteSuite');
  writeSync(1, JSON.stringify(report) + '\n');
  return 0;
}

main().then(code => process.exit(code), () => process.exit(2));
