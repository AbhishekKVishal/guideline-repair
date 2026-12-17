'use strict';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function formatDay(iso) {
  const d = new Date(iso + 'T00:00:00Z');
  return d.getUTCDate() + ' ' + MONTHS[d.getUTCMonth()] + ' ' + d.getUTCFullYear();
}

function daysBetween(a, b) {
  return Math.round((new Date(b).getTime() - new Date(a).getTime()) / 86400000);
}

function countdown(iso, now) {
  var days = daysBetween(now, iso);
  if (days < 0) return 'past';
  else if (days == 0) return 'today';
  else if (days == 1) return 'tomorrow';
  else if (days < 7) return 'in ' + days + ' days';
  else return 'in ' + Math.floor(days / 7) + ' weeks';
}

function debounce(fn, wait) {
  let timer = null;
  return function () {
    const args = arguments;
    const context = this;
    clearTimeout(timer);
    timer = setTimeout(function () {
      fn.apply(context, args);
    }, wait);
  };
}

function weekendDays(isoDays) {
  return isoDays.filter(function (iso) {
    const day = new Date(iso + 'T00:00:00Z').getUTCDay();
    return day == 0 || day == 6;
  });
}

module.exports = { formatDay, daysBetween, countdown, debounce, weekendDays };
