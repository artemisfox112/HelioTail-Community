'use strict';

const { pathToFileURL } = require('node:url');

// node:test reports the registration line. Prefer an actual frame from the
// selected module. Only the line number leaves the process.
function failureLine(error, file, fallback) {
  try {
    const stack = error?.stack;
    if (typeof stack !== 'string') return fallback;
    const message = error.message;
    const start = typeof message === 'string' && message && stack.includes(message)
      ? stack.indexOf(message) + message.length : 0;
    const targets = [file, pathToFileURL(file).href];
    for (const row of stack.slice(start).split(/\r?\n/).slice(1)) {
      if (!/^\s+at\s/.test(row)) continue;
      const frame = row.trim().replace(/^at\s+(?:async\s+)?/, '');
      const match = /:(\d+):\d+(\)?)$/.exec(frame);
      if (!match) continue;
      const name = frame.slice(0, match.index);
      const matches = targets.some(path => match[2] ? name.endsWith(' (' + path) : name === path);
      if (!matches) continue;
      const line = Number(match[1]);
      return line >= 1 && line <= 50000 ? line : fallback;
    }
  } catch {
    // Custom errors may throw when their properties are read.
  }
  return fallback;
}

function failureKind(error) {
  try {
    if (!error || typeof error !== 'object') return 'Error';
    if (error.matcherResult) return 'AssertionError';
    const name = error.name;
    if (name === 'JestAssertionError' || name === 'AssertionError') return 'AssertionError';
    if (name === 'TypeError' || name === 'SyntaxError') return name;
    if (name === 'ReferenceError') return 'NameError';
    const code = error.code;
    if (code === 'MODULE_NOT_FOUND' || code === 'ERR_MODULE_NOT_FOUND') return 'ModuleNotFoundError';
  } catch {
    // Custom errors may throw when their properties are read.
  }
  return 'Error';
}

module.exports = { failureLine, failureKind };
