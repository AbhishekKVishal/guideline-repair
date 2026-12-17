'use strict';

// Behaviour of the web helpers; these must keep passing after any fix. Security-related tests
// check what callers rely on, not the exact algorithm.
const test = require('node:test');
const assert = require('node:assert/strict');

const auth = require('../web/auth');
const dates = require('../web/dates');
const pricing = require('../web/pricing');
const { SeatMap } = require('../web/seatmap');

test('seat map takes, holds, releases and finds blocks', () => {
  const map = new SeatMap(3, 6);
  assert.equal(map.take(['A3', 'A4']), 2);
  assert.throws(() => map.take(['A4', 'A5']), /not free/);
  assert.equal(map.isFree('A5'), true);
  assert.equal(map.hold('B1', 'A3', 'B2'), 2);
  assert.equal(map.release('B1'), true);
  assert.equal(map.release('C9'), false);
  assert.deepEqual(map.held, ['B2']);
  assert.equal(map.freeSeats().length, 15);
  assert.deepEqual(map.bestBlock(2), ['A1', 'A2']);
  assert.deepEqual(map.bestBlock(5), ['C1', 'C2', 'C3', 'C4', 'C5']);
  assert.equal(map.bestBlock(7), null);
  assert.equal(map.takenCount(), 2);
  assert.equal(map.label(1, 4), 'B5');
});

test('pricing totals, discounts and labels', () => {
  assert.equal(
    pricing.orderTotal(
      [
        { price: 40, quantity: 2 },
        { price: 15, quantity: 1 },
      ],
      'standard',
      'TENOFF',
      true,
    ),
    83.6,
  );
  assert.equal(pricing.orderTotal([{ price: 20, quantity: 1 }], 'express', 'HALF', false), 13);
  assert.equal(pricing.orderTotal([{ price: 20, quantity: 0 }], 'print'), 0);
  assert.equal(pricing.promoDiscount('VIP', 100), 25);
  assert.equal(pricing.promoDiscount('STAFF', 100), 25);
  assert.equal(pricing.promoDiscount('TENOFF', 5), 5);
  assert.equal(pricing.promoDiscount('NOPE', 5), 0);
  assert.deepEqual(pricing.splitBill(100, 3), [33.34, 33.33, 33.33]);
  assert.throws(() => pricing.splitBill(10, 0));
  assert.equal(pricing.priceLabel(12.5), '$12.50');
  assert.equal(pricing.priceLabel(12.5, 'EUR'), '12.50 €');
  assert.equal(pricing.priceLabel(3, 'GBP'), '3.00 GBP');
  assert.deepEqual(pricing.mergeOptions({ a: 1, b: 2 }, { b: 3 }), { a: 1, b: 3 });
  assert.equal(pricing.maxPrice([{ price: 3 }, { price: 9 }]), 9);
});

test('dates format, count down and filter weekends', () => {
  assert.equal(dates.formatDay('2026-12-05'), '5 Dec 2026');
  assert.equal(dates.daysBetween('2026-12-01', '2026-12-15'), 14);
  assert.deepEqual(
    ['2026-12-01', '2026-12-02', '2026-12-03', '2026-12-06', '2026-12-29', '2026-11-30'].map((day) =>
      dates.countdown(day, '2026-12-01'),
    ),
    ['today', 'tomorrow', 'in 2 days', 'in 5 days', 'in 4 weeks', 'past'],
  );
  assert.deepEqual(dates.weekendDays(['2026-12-04', '2026-12-05', '2026-12-06', '2026-12-07']), [
    '2026-12-05',
    '2026-12-06',
  ]);
});

test('debounce calls once with the last arguments', async () => {
  const calls = [];
  const record = dates.debounce((...values) => calls.push(values), 20);
  record(1);
  record(2);
  record(3, 4);
  await new Promise((resolve) => setTimeout(resolve, 80));
  assert.deepEqual(calls, [[3, 4]]);
});

test('tokens, reset codes and pins', () => {
  const token = auth.sign({ sub: 'ada', exp: 2000000000 });
  assert.equal(token.split('.').length, 3);
  assert.deepEqual(auth.decode(token), { sub: 'ada', exp: 2000000000 });
  assert.equal(auth.verify(token), true);
  assert.equal(auth.verify(token.slice(0, -2) + 'xx'), false);
  const forged = token.split('.')[0] + '.' + Buffer.from('{"sub":"eve"}').toString('base64') + '.' + token.split('.')[2];
  assert.equal(auth.verify(forged), false);
  assert.equal(auth.decode('not-a-token'), null);
  assert.equal(auth.verify('a.b'), false);
  assert.match(auth.resetCode(), /^[a-z0-9]{1,8}$/);
  assert.notEqual(auth.resetCode(), auth.resetCode());
  assert.equal(auth.isExpired({ exp: 1 }), true);
  assert.equal(auth.isExpired({ exp: 1 }, 0), false);
  assert.equal(auth.isExpired({}), false);
  const stored = auth.hashPin(1234);
  assert.equal(auth.checkPin(1234, stored), true);
  assert.equal(auth.checkPin('1234', stored), true);
  assert.equal(auth.checkPin(4321, stored), false);
});
