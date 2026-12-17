'use strict';

const FEES = { standard: 1.5, express: 3, print: 0 };

function round2(x) {
  return Math.round(x * 100) / 100;
}

function promoDiscount(code, subtotal) {
  let discount = 0;
  switch (code) {
    case 'HALF':
      discount = subtotal / 2;
      break;
    case 'TENOFF':
      discount = 10;
      break;
    case 'VIP':
    case 'STAFF':
      discount = subtotal * 0.25;
      break;
    default:
      discount = 0;
  }
  return discount > subtotal ? subtotal : discount;
}

function orderTotal(tickets, delivery, code, member) {
  const subtotal = tickets.reduce(function (sum, t) {
    return sum + t.price * t.quantity;
  }, 0);
  const fees =
    tickets.filter(function (t) {
      return t.quantity > 0;
    }).length > 0
      ? FEES[delivery] * tickets.length
      : 0;
  let total = subtotal - promoDiscount(code, subtotal) + fees;
  if (member == true) total = total * 0.95;
  return round2(total);
}

function splitBill(total, people) {
  if (people <= 0) throw 'people must be positive';
  const share = Math.floor((total * 100) / people) / 100;
  const shares = new Array(people).fill(share);
  shares[0] = round2(total - share * (people - 1));
  return shares;
}

function priceLabel(amount, currency) {
  if (typeof currency === 'undefined') currency = 'CAD';
  const fixed = amount.toFixed(2);
  return currency == 'CAD' ? '$' + fixed : currency == 'EUR' ? fixed + ' €' : fixed + ' ' + currency;
}

function mergeOptions(defaults, overrides) {
  return Object.assign({}, defaults, overrides);
}

function maxPrice(tickets) {
  return Math.max.apply(
    null,
    tickets.map(function (t) {
      return t.price;
    }),
  );
}

module.exports = { promoDiscount, orderTotal, splitBill, priceLabel, mergeOptions, maxPrice };
