"""robots.txt по правилам Google / Яндекса: `*` и `$` в путях, побеждает самое длинное правило, Allow при равенстве.

Стандартный urllib.robotparser этого не умеет: `Disallow: /?` он читает как `Disallow: /` и запрещает весь сайт.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit


@dataclass
class _Rule:
    allow: bool
    path: str
    regex: re.Pattern = field(repr=False)

    @classmethod
    def make(cls, allow: bool, path: str) -> "_Rule":
        path = unquote(path.strip())
        if not path.startswith(("/", "*")):
            path = "/" + path
        anchored = path.endswith("$")
        body = path[:-1] if anchored else path
        pattern = "".join(".*" if ch == "*" else re.escape(ch) for ch in body)
        return cls(allow, path, re.compile(pattern + ("$" if anchored else "")))


@dataclass
class Robots:
    groups: list[tuple[list[str], list[_Rule]]] = field(default_factory=list)
    sitemaps: list[str] = field(default_factory=list)

    @classmethod
    def parse(cls, text: str) -> "Robots":
        r = cls()
        agents: list[str] = []
        rules: list[_Rule] = []
        in_rules = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (s.strip() for s in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:                      # новая группа
                    r.groups.append((agents, rules))
                    agents, rules, in_rules = [], [], False
                agents.append(value.lower())
            elif key in ("allow", "disallow"):
                in_rules = True
                if value:                         # пустой Disallow = разрешено всё
                    rules.append(_Rule.make(key == "allow", value))
            elif key == "sitemap" and value:
                r.sitemaps.append(value)
        if agents:
            r.groups.append((agents, rules))
        return r

    def _rules_for(self, user_agent: str) -> list[_Rule]:
        ua = user_agent.lower()
        token = ua.split("/", 1)[0].strip()
        best: list[_Rule] | None = None
        best_len = -1
        for agents, rules in self.groups:
            for a in agents:
                if a == "*":
                    if best_len < 0:
                        best, best_len = rules, 0
                elif a and (a in ua or token.startswith(a)) and len(a) > best_len:
                    best, best_len = rules, len(a)
        return best or []

    def can_fetch(self, user_agent: str, url: str) -> bool:
        parts = urlsplit(url)
        path = unquote(parts.path or "/") + (f"?{unquote(parts.query)}" if parts.query else "")
        match: _Rule | None = None
        for rule in self._rules_for(user_agent):
            if rule.regex.match(path):
                if (match is None or len(rule.path) > len(match.path)
                        or (len(rule.path) == len(match.path) and rule.allow)):
                    match = rule
        return match is None or match.allow
