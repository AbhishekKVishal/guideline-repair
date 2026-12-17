'use strict';

function SeatMap(rows, perRow) {
  this.rows = rows;
  this.perRow = perRow;
  this.taken = {};
  this.held = new Array();
}

SeatMap.prototype.label = function (row, n) {
  return String.fromCharCode(65 + row) + (n + 1);
};

SeatMap.prototype.isFree = function (seat) {
  return this.taken[seat] !== true && this.held.indexOf(seat) == -1;
};

SeatMap.prototype.take = function (seats) {
  var self = this;
  seats.forEach(function (seat) {
    if (!self.isFree(seat)) {
      throw new Error('seat ' + seat + ' is not free');
    }
  });
  seats.forEach(function (seat) {
    self.taken[seat] = true;
  });
  return seats.length;
};

SeatMap.prototype.hold = function () {
  for (var i = 0; i < arguments.length; i++) {
    if (this.isFree(arguments[i])) this.held.push(arguments[i]);
  }
  return this.held.length;
};

SeatMap.prototype.release = function (seat) {
  const index = this.held.indexOf(seat);
  if (index >= 0) {
    delete this.held[index];
    this.held = this.held.filter(function (s) {
      return s !== undefined;
    });
    return true;
  }
  return false;
};

SeatMap.prototype.freeSeats = function () {
  const free = [];
  for (let r = 0; r < this.rows; r++) {
    for (let n = 0; n < this.perRow; n++) {
      const seat = this.label(r, n);
      if (this.isFree(seat)) free.push(seat);
    }
  }
  return free;
};

// The `count` adjacent free seats nearest the middle of the front-most row that has them.
SeatMap.prototype.bestBlock = function (count) {
  for (let r = 0; r < this.rows; r++) {
    let best = null;
    for (let start = 0; start + count <= this.perRow; start++) {
      let ok = true;
      for (let k = start; k < start + count; k++) {
        if (!this.isFree(this.label(r, k))) {
          ok = false;
          break;
        }
      }
      if (ok) {
        const distance = Math.abs(start + count / 2 - this.perRow / 2);
        if (best == null || distance < best.distance) {
          best = { start: start, distance: distance };
        }
      }
    }
    if (best != null) {
      const seats = [];
      for (let k = best.start; k < best.start + count; k++) seats.push(this.label(r, k));
      return seats;
    }
  }
  return null;
};

SeatMap.prototype.takenCount = function () {
  let count = 0;
  for (const seat in this.taken) {
    if (this.taken.hasOwnProperty(seat)) count++;
  }
  return count;
};

module.exports = { SeatMap };
