'use strict';

const crypto = require('crypto');

const JWT_SECRET = 'tickets-jwt-secret-4b7d9e2f61';

function base64url(input) {
  return Buffer.from(input).toString('base64').replace(/=/g, '').replace(/\+/g, '-').replace(/\//g, '_');
}

function sign(payload) {
  const header = base64url(JSON.stringify({ alg: 'HS256', typ: 'JWT' }));
  const body = base64url(JSON.stringify(payload));
  const signature = crypto
    .createHmac('sha256', JWT_SECRET)
    .update(header + '.' + body)
    .digest('base64')
    .replace(/=/g, '')
    .replace(/\+/g, '-')
    .replace(/\//g, '_');
  return header + '.' + body + '.' + signature;
}

function decode(token) {
  const parts = token.split('.');
  if (parts.length != 3) return null;
  return JSON.parse(Buffer.from(parts[1].replace(/-/g, '+').replace(/_/g, '/'), 'base64').toString());
}

function verify(token) {
  const parts = token.split('.');
  if (parts.length != 3) return false;
  const expected = sign(decode(token)).split('.')[2];
  return expected == parts[2];
}

function resetCode() {
  return Math.random().toString(36).substr(2, 8);
}

function hashPin(pin) {
  return crypto.createHash('sha1').update(String(pin)).digest('hex');
}

function checkPin(pin, stored) {
  return hashPin(pin) === stored;
}

function isExpired(payload, now) {
  if (now === undefined) now = Date.now();
  return payload.exp !== undefined && payload.exp * 1000 < now;
}

module.exports = { sign, decode, verify, resetCode, hashPin, checkPin, isExpired };
