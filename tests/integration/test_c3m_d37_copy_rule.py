"""D37's bullet "Step 4 labels the delivered text" (integration/DECISIONS.md) states the copy rule's exemptions as the code
makes them (stage 2b, fix-c3m, rulings R-28 item 1, R-29 item 1 and R-33 item 5).

Rule (c) of the copy rule leaves a member of a structured report unread when the whole member is a note whose fixed words frame
its slot as a quotation of the response (``selfcert.pieces._QUOTATION_SLOT_PATTERNS``): a quotation note OR a correction note,
its slot word for word one of the response's own quotations and every id it names a supplied text's document id. A record that
names only the quotation note understates what the label leaves out; this test fails when the bullet names fewer kinds of note
than the code exempts, or when the code exempts a kind of note the test does not know how to name.
"""
from __future__ import annotations

import re
from pathlib import Path

from epinoic_logic.selfcert import pieces

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / "integration" / "DECISIONS.md").read_text(encoding="utf-8")

#: How the record names each kind of note rule (c) exempts, keyed by the fixed words that make a shape that kind.
_KINDS = {"quotation with no supplied text to check it against": "quotation note",
          "is a half of the answer\\'s own correction": "correction note"}


def _bullet() -> str:
    start = TEXT.index("- **Step 4 labels the delivered text")
    end = TEXT.index("\n- **", start + 1)
    return " ".join(TEXT[start:end].split())


def _kind(pattern: str) -> str:
    named = [name for words, name in _KINDS.items() if words in pattern]
    assert len(named) == 1, f"rule (c) exempts a note shape this record does not name: {pattern[:80]!r}"
    return named[0]


def test_every_kind_of_note_rule_c_exempts_is_named_in_the_step_4_bullet():
    kinds = {_kind(p) for p in pieces._QUOTATION_SLOT_PATTERNS}
    assert kinds == {"quotation note", "correction note"}
    bullet = _bullet()
    for name in sorted(kinds):
        assert name in bullet, name
    assert "_QUOTATION_SLOT_PATTERNS" in bullet
    # Both conditions of rule (c): the slot is one of the response's own quotations word for word, and every id is a supplied
    # text's document id (ruling R-28 item 1).
    assert "word for word one of the response's own quotations" in bullet
    assert re.search(r"every id of which is the document id of a supplied text", bullet)
    assert "exempts nothing" in bullet


def test_the_correction_note_the_bullet_names_is_left_out_by_the_code_and_its_bare_words_are_read():
    # The behaviour the bullet records: a structured report whose assumption is the correction note on one of the response's own
    # quotations yields nothing to read, while the same words written bare are the specialist's and are read.
    response = 'The text says "the war ended in 1918" and not "the war ended in 1919".'
    note = ('"the war ended in 1919" is a half of the answer\'s own correction (read with the sentence next to it): '
            "the writer's own words, not checked as a quotation of a text")
    assert pieces.report_texts({"original_response": response, "assumptions": [note]}) == []
    bare = pieces.report_texts({"original_response": response, "assumptions": ["the war ended in 1919"]})
    assert [t for _w, _c, t in bare] == ["the war ended in 1919"]
