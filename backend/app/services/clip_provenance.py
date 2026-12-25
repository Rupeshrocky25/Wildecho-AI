"""Provenance for permitted sample clips, matched by the source catalogue number."""
import re

NOT_RECORDED = "not recorded"

SAMPLES = {
    "XC825550": {
        "sample_clip_id": "WSA-AUD-0003",
        "source": "xeno-canto XC825550 (location redacted)",
        "credit": "Recordist as listed on xeno-canto XC825550",
        "permission_basis": "Creative Commons BY-NC-ND 4.0, checked on the source page 24 Dec 2026",
        "reference_label_source": "xeno-canto species label; call type uncertain",
        "handling_restrictions": "Non-commercial use with credit; do not share edited or trimmed copies",
        "sample_type": "real",
        "scope_confirmation": "Team reports CWS online call, 18 Dec 2026: species in scope, internet datasets may be used",
        "workspace_approval": "Team reports approval on 18 Dec 2026 by CWS Senior Program Manager, Fundraising and Partnership"
    },
}

FIELDS = tuple(SAMPLES["XC825550"])


def clip_provenance(original_filename):
    """Return the fixed provenance fields. The filename itself is never returned."""
    match = re.search(r"(?<![A-Za-z0-9])XC\d+(?!\d)", str(original_filename or ""), re.IGNORECASE)
    entry = SAMPLES.get(match.group(0).upper()) if match else None
    return dict(entry) if entry else {field: NOT_RECORDED for field in FIELDS}
