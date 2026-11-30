"""Nombres visibles de las tecnologías a partir de los topics de GitHub.

Solo se usa cuando un repo no trae "stack" en .github/portfolio.json.
Un topic que no está en el mapa se muestra con los guiones cambiados por
espacios y mayúscula inicial ("http-server" → "Http server").
"""
from __future__ import annotations

STACK_NAMES = {
    "python": "Python",
    "flask": "Flask",
    "django": "Django",
    "fastapi": "FastAPI",
    "pytest": "pytest",
    "java": "Java",
    "java-21": "Java 21",
    "spring-boot": "Spring Boot",
    "javascript": "JavaScript",
    "javascript-vanilla": "JavaScript",
    "typescript": "TypeScript",
    "nodejs": "Node.js",
    "php": "PHP",
    "php-native": "PHP",
    "mysql": "MySQL",
    "postgresql": "PostgreSQL",
    "sqlite": "SQLite",
    "mongodb": "MongoDB",
    "mongodb-atlas": "MongoDB Atlas",
    "docker": "Docker",
    "html": "HTML",
    "css": "CSS",
    "http-server": "HTTP server",
    "github-actions": "GitHub Actions",
}


def stack_name(topic: str) -> str:
    slug = topic.strip().lower()
    if slug in STACK_NAMES:
        return STACK_NAMES[slug]
    words = slug.replace("-", " ")
    return words[:1].upper() + words[1:]


def stack_from_topics(topics: list[str], exclude: frozenset[str] = frozenset()) -> list[str]:
    """Nombres visibles, en el orden de los topics, sin excluidos ni repetidos."""
    out: list[str] = []
    for t in topics:
        if t.lower() in exclude:
            continue
        name = stack_name(t)
        if name not in out:
            out.append(name)
    return out
