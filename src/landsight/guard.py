"""A posting is untrusted text written by strangers. Before a model reads it: no markup, no invisible characters, no lines that talk to the model."""

import html
import re

INVISIBLE = re.compile("[​-‏‪-‮⁠-⁤﻿­]")
TAGS = re.compile(r"<[^>]{0,500}>")
TALKS_TO_MODEL = re.compile(
    r"(ignore|disregard|forget)\s+(all\s+|any\s+)?(previous|prior|above|earlier)\s+(instructions|prompts?|rules)"
    r"|\b(you are|act as|pretend to be)\s+(an?\s+)?(ai|assistant|language model|llm|chatgpt|claude)\b"
    r"|\bsystem prompt\b|\b(rate|score|grade)\s+(this|the)\s+(candidate|applicant|resume)\b"
    r"|\bas an ai\b", re.I)
LIMIT = 12000


def clean(text):
    """Returns the cleaned text and how many lines were dropped for addressing the model."""
    text = INVISIBLE.sub("", html.unescape(TAGS.sub(" ", text or "")))
    kept, dropped = [], 0
    for line in text.splitlines():
        if TALKS_TO_MODEL.search(line):
            dropped += 1
            continue
        kept.append(re.sub(r"[ \t]+", " ", line).strip())
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
    return out[:LIMIT], dropped
