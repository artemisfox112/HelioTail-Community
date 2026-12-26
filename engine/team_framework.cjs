'use strict';

// Windows AppContainer child. No command line or config from the project.
const fs = require('node:fs');
const path = require('node:path');
const { failureLine, failureKind } = require('./team_line.cjs');
const root = process.cwd();
const [engine, ...files] = process.argv.slice(2);
const modules = new Map();
const report = { ran: 0, skipped: 0, failures: 0, errors: 0, issues: [] };
const write = fs.writeSync;

function discard(data, encoding, callback) {
  const done = typeof encoding === 'function' ? encoding : callback;
  if (typeof done === 'function') process.nextTick(done);
  return true;
}
process.stdout.write = process.stderr.write = discard;
process.env.TMP = process.env.TEMP = process.env.HT_TEST_TEMP;
process.env.CI = 'true';

function jestPaths() {
  // Native realpath may inspect ancestors outside the AppContainer grant.
  // The host creates the immutable tree and the private profile without links.
  const real = fs.realpathSync.native;
  fs.realpathSync.native = function(file, opts) {
    try {
      return real(file, opts);
    } catch (e) {
      if (e.code !== 'EPERM' || typeof file !== 'string') throw e;
      const full = path.resolve(file);
      if (![__dirname, process.env.TEMP].some(p => full === p || full.startsWith(p + path.sep))) throw e;
      fs.statSync(full);
      return opts === 'buffer' || opts?.encoding === 'buffer' ? Buffer.from(full) : full;
    }
  };
  require('node:module').syncBuiltinESMExports();
}

function issue(mod, kind, line = 1) {
  mod.failed = true;
  report[kind === 'AssertionError' ? 'failures' : 'errors']++;
  if (!Number.isInteger(line) || line < 1 || line > 50000) line = 1;
  const label = engine === 'jest' ? 'Jest' : 'Vitest';
  const test = mod.name + ':' + label + '.test_line_' + line;
  if (report.issues.length < 8) report.issues.push({ test, kind, line });
  else if (['NoTests', 'AllSkipped', 'IncompleteSuite'].includes(kind)) {
    report.issues[7] = { test, kind, line };
  }
}

function fileResult(file) {
  const mod = modules.get(path.resolve(file));
  if (!mod || mod.loaded) throw new Error('Unselected or duplicate module');
  mod.loaded = true;
  return mod;
}

function record(mod, skipped, failed, error, line) {
  mod.ran++;
  if (skipped) mod.skipped++;
  else if (failed) {
    issue(mod, failureKind(error), failureLine(error, path.resolve(root, mod.name), line));
  }
}

async function jestChecks() {
  jestPaths();
  const { runCLI } = require('jest');
  const config = {
    rootDir: root, watchman: false, transform: {}, testEnvironment: 'node',
    cache: false, cacheDirectory: process.env.TEMP, reporters: [],
    testRegex: ['\\.[cm]?js$'], testLocationInResults: true,
  };
  const { results } = await runCLI({
    config: JSON.stringify(config), runInBand: true, runTestsByPath: true,
    _: [...modules.keys()], silent: true, ci: true, watch: false,
  }, [root]);
  for (const file of results.testResults) {
    const mod = fileResult(file.testFilePath);
    for (const t of file.testResults) {
      const skipped = ['pending', 'skipped', 'disabled', 'todo'].includes(t.status);
      const error = t.failureDetails?.[0];
      const details = { name: error?.name, code: error?.code, matcherResult: error?.matcherResult,
                        stack: error?.stack || t.failureMessages?.[0] };
      record(mod, skipped, t.status !== 'passed', details, t.location?.line);
    }
    if (file.testExecError && !mod.failed) {
      const empty = file.testExecError.message?.includes('must contain at least one test');
      issue(mod, empty ? 'NoTests' : failureKind(file.testExecError));
    }
  }
  return results.success === true && !results.wasInterrupted;
}

function visit(mod, tasks) {
  for (const t of tasks) {
    if (t.type === 'suite') {
      visit(mod, t.tasks);
      if (t.result?.state === 'fail' && !mod.failed) issue(mod, 'Error');
    } else if (t.type === 'test') {
      const state = t.result?.state;
      const skipped = ['skip', 'todo'].includes(state) || ['skip', 'todo'].includes(t.mode);
      record(mod, skipped, state !== 'pass', t.result?.errors?.[0], t.location?.line);
    }
  }
}

async function vitestChecks() {
  const { startVitest } = await import('vitest/node');
  const { escapePath } = require('tinyglobby');
  const ctx = await startVitest('test', [], {
    config: false, root, watch: false, run: true, globals: true,
    reporters: [], include: files.map(f => escapePath(f)), cache: false,
    pool: 'threads', maxWorkers: 1, fileParallelism: false, isolate: true,
    execArgv: ['--preserve-symlinks', '--preserve-symlinks-main', '--no-warnings'],
    silent: true, includeTaskLocation: true, allowOnly: false,
  }, {
    oxc: { jsx: { runtime: 'automatic' } }, configFile: false, cacheDir: process.env.TEMP, envDir: false,
    server: { watch: null, ws: false, hmr: false },
  });
  try {
    for (const file of ctx.state.getFiles()) {
      const mod = fileResult(file.filepath);
      visit(mod, file.tasks);
      if (file.result?.state === 'fail' && !mod.failed) {
        const empty = file.result.errors?.some(e => e.message?.includes('No test suite found'));
        issue(mod, empty ? 'NoTests' : failureKind(file.result.errors?.[0]));
      }
    }
    return !process.exitCode && ctx.state.getUnhandledErrors().length === 0;
  } finally {
    await ctx.close();
  }
}

async function main() {
  if (!['jest', 'vitest'].includes(engine) || !files.length || files.length > 12) return 2;
  for (const name of files) {
    const full = path.resolve(root, name);
    if (!(engine === "vitest" ? /\.(?:[cm]?js|tsx?|jsx)$/ : /\.[cm]?js$/).test(name) || /[:\\]/.test(name) || !full.startsWith(root + path.sep) ||
        name.split('/').some(p => !p || p === '.' || p === '..') || modules.has(full)) return 2;
    modules.set(full, { name, ran: 0, skipped: 0, loaded: false, failed: false });
  }
  const ok = engine === 'jest' ? await jestChecks() : await vitestChecks();
  for (const mod of modules.values()) {
    report.ran += mod.ran;
    report.skipped += mod.skipped;
    if (!mod.loaded) issue(mod, 'IncompleteSuite');
    else if (!mod.failed && mod.ran === mod.skipped) issue(mod, mod.ran ? 'AllSkipped' : 'NoTests');
  }
  if (!ok && !report.issues.length) issue(modules.values().next().value, 'IncompleteSuite');
  write(1, JSON.stringify(report) + '\n');
  return 0;
}

main().then(code => process.exit(code), () => process.exit(2));
