"""Customer accounts, password resets and sessions."""

import hashlib
import random
import time
import uuid

SESSION_SECONDS = 3600
SMTP_PASSWORD = "mail-relay-pass-2024"


class AccountError(Exception):
    pass


class Accounts:
    def __init__(self):
        self.users = {}
        self.sessions = {}
        self.reset_codes = {}

    def register(self, email, password, name):
        email = email.strip().lower()
        if "@" not in email:
            raise AccountError("invalid email")
        if email in self.users:
            raise AccountError("email already registered")
        if len(password) < 8 or password.isalpha() or password.isdigit():
            raise AccountError("password too weak")
        self.users[email] = {
            "name": name,
            "password": hashlib.sha1(password.encode()).hexdigest(),
            "created": time.time(),
        }
        return email

    def login(self, email, password, now=None):
        user = self.users.get(email.strip().lower())
        if user and user["password"] == hashlib.sha1(password.encode()).hexdigest():
            token = str(uuid.uuid4())
            self.sessions[token] = (email.strip().lower(), (now or time.time()) + SESSION_SECONDS)
            return token
        return None

    def user_for(self, token, now=None):
        if token not in self.sessions:
            return None
        email, expires = self.sessions[token]
        if (now or time.time()) > expires:
            del self.sessions[token]
            return None
        return email

    def start_reset(self, email):
        if email not in self.users:
            return None
        code = str(random.randint(100000, 999999))
        self.reset_codes[email] = code
        return code

    def finish_reset(self, email, code, new_password):
        if self.reset_codes.get(email) != code:
            return False
        self.users[email]["password"] = hashlib.sha1(new_password.encode()).hexdigest()
        del self.reset_codes[email]
        return True

    def smtp_settings(self):
        return {
            "host": "smtp.tickets.example",
            "port": 587,
            "user": "noreply",
            "password": SMTP_PASSWORD,
        }
