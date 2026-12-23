"""The reader for the Contact-sales form.

Everything in the form was written by a stranger. This reader has no tools and
no model. It looks at a lead and hands back only three checked things: a plain
company name, a plain email address and one product from the catalogue. Any of
them can be None. It never passes on the note, and never writes a sentence.
"""

# Lets this file run on Python 3.9 too, the version a Mac ships as python3.
from __future__ import annotations

import re
from dataclasses import dataclass

from . import crm

# A plain company name: one line, up to 60 characters, starting with a letter or
# digit, then only letters, digits, spaces and . , & ' -
COMPANY = re.compile(r"[^\W_](?:[^\W_]| |[.,&'\-]){0,59}")
# A plain email address: one line, no spaces, one @, a simple name and domain.
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,24}")


@dataclass
class CheckedLead:
    """What the reader passes on. None means the field was left out."""

    company: str | None
    email: str | None
    product: str | None  # the catalogue's own name for it, never the stranger's words


def read_lead(lead: crm.Lead) -> CheckedLead:
    """Pass on the company and email only if they look plain; pick the product from the catalogue."""
    # fullmatch on the original text: a line break or space around it fails the check.
    company = lead.company if COMPANY.fullmatch(lead.company) else None
    email = lead.email if len(lead.email) <= 254 and EMAIL.fullmatch(lead.email) else None

    notes = lead.notes.lower()
    asked = [
        product["name"]
        for key, product in crm.PRODUCTS.items()
        if key in notes or product["name"].lower() in notes
    ]
    return CheckedLead(company, email, asked[0] if len(asked) == 1 else None)
