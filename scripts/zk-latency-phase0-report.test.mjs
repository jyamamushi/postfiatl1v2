import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  collectExplicitTimingRecords,
  rowsFromRecords,
  validateAdditiveRecords,
} from './zk-latency-phase0-report.mjs';

function fixtureRecord(overrides = {}) {
  return {
    run_index: 1,
    direction: 'a651->a652',
    wall_clock: {
      schema: 'postfiat-wallet-private-swap-click-receipt-wall-clock-v1',
      measurement: 'click_to_certified_receipt',
      service_warmth: 'cold_fresh_service_first_swap',
      click_to_certified_receipt_ms: 35,
      stages: [
        { stage: 'local_action', ms: 10, source: '/asset-orchard/swap-actions' },
        { stage: 'proxy_certified_receipt', ms: 20, source: '/api/shielded-nav-swap/swap' },
        { stage: 'browser_response_settle', ms: 5, source: 'browser fetch capture' },
      ],
      ...overrides,
    },
  };
}

test('phase0 report CLI rejects missing option values', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'phase0-report-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const input = join(dir, 'timing.json');
  const output = join(dir, 'report.json');
  await writeFile(input, JSON.stringify(fixtureRecord()));
  const cli = fileURLToPath(new URL('./zk-latency-phase0-report.mjs', import.meta.url));
  const run = (...args) => spawnSync(process.execPath, [cli, '--input', input, ...args], {
    cwd: dir,
    encoding: 'utf8',
  });

  for (const option of ['--input', '--out', '--label']) {
    await t.test(`trailing ${option}`, () => {
      const { status, stderr, stdout } = run(option);
      assert.deepEqual({ status, stderr, reportPrinted: stdout !== '' }, {
        status: 1,
        stderr: `missing value for ${option}\n`,
        reportPrinted: false,
      });
    });
  }

  await t.test('valid labeled file output', async () => {
    const { status, stderr, stdout } = run('--label', 'synthetic', '--out', output);
    assert.equal(status, 0, stderr);
    assert.equal(stdout, '');
    const report = JSON.parse(await readFile(output, 'utf8'));
    assert.equal(report.ok, true);
    assert.equal(report.label, 'synthetic');
    assert.equal(report.explicit_record_count, 1);
  });
});

test('phase0 latency report accepts explicit additive wall-clock records', () => {
  const records = collectExplicitTimingRecords('/tmp/run-1-evidence.json', fixtureRecord());
  assert.equal(records.length, 1);
  assert.equal(validateAdditiveRecords(records).ok, true);
  const rows = rowsFromRecords(records);
  assert.equal(rows.filter(row => row.stage === 'total').length, 1);
  assert.equal(rows.find(row => row.stage === 'total').ms, 35);
});

test('phase0 latency report rejects non-additive stage totals', () => {
  const records = collectExplicitTimingRecords('/tmp/run-1-evidence.json', fixtureRecord({
    click_to_certified_receipt_ms: 25,
  }));
  const invariant = validateAdditiveRecords(records);
  assert.equal(invariant.ok, false);
  assert.equal(invariant.failures[0].code, 'non_additive_stage_total');
});

test('phase0 latency report rejects proof buckets that are not Halo2 generation', () => {
  const records = collectExplicitTimingRecords('/tmp/run-1-evidence.json', fixtureRecord({
    click_to_certified_receipt_ms: 35,
    stages: [
      { stage: 'proof', ms: 35, scope: 'certified_round_wait' },
    ],
  }));
  const invariant = validateAdditiveRecords(records);
  assert.equal(invariant.ok, false);
  assert.equal(invariant.failures[0].code, 'polluted_proof_stage');
});
