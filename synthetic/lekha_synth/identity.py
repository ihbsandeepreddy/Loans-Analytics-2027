"""Unique synthetic identifiers (PAN, phone, email, bank account, address)."""
from __future__ import annotations

import string

from . import names

_L = string.ascii_uppercase


class IdentityFactory:
    def __init__(self, rng):
        self.rng = rng
        self.seen: dict[str, set] = {}

    def _unique(self, kind, fn):
        s = self.seen.setdefault(kind, set())
        while True:
            v = fn()
            if v not in s:
                s.add(v)
                return v

    def pan(self, holder="P"):
        r = self.rng
        return self._unique("pan", lambda: "".join(r.choice(list(_L), 3)) + holder + r.choice(list(_L))
                            + f"{r.integers(0, 10000):04d}" + r.choice(list(_L)))

    def mobile(self):
        r = self.rng
        return self._unique("mobile", lambda: f"{r.integers(6, 10)}{r.integers(0, 10**9):09d}")

    def account(self, digits=14):
        r = self.rng
        return self._unique("acct", lambda: f"{r.integers(10 ** (digits - 1), 10**digits - 1)}")

    def ckyc(self):
        r = self.rng
        return self._unique("ckyc", lambda: f"{r.integers(10**13, 10**14 - 1)}")

    def device(self):
        r = self.rng
        return self._unique("device", lambda: "DEV-" + "".join(r.choice(list("0123456789ABCDEF"), 12)))

    def person(self):
        r = self.rng
        return f"{r.choice(names.FIRST_NAMES)} {r.choice(names.LAST_NAMES)}"

    def email(self, name):
        r = self.rng
        base = name.lower().replace(" ", ".").replace("'", "")
        return self._unique("email", lambda: f"{base}{r.integers(1, 9999)}@mail.example.in")

    def address(self, city):
        r = self.rng
        return self._unique("addr", lambda: f"{r.integers(1, 999)}/{r.integers(1, 99)}, "
                            f"{r.choice(names.STREETS)}, {city}")

    def chassis(self):
        r = self.rng
        return self._unique("asset", lambda: "MA" + "".join(r.choice(list(_L + "0123456789"), 15)))
