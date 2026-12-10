'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const [previous, current] = process.argv.slice(2).map(path => JSON.parse(fs.readFileSync(path, 'utf8')));
assert.deepEqual(current.observed, previous.observed, 'Product regression observations differ');
console.log('PASS: usage, result, selected visual styles and pagination observations match');
