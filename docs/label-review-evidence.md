# Label review evidence

## Reviewer decision controls

Pattern Inspector provides **Confirm label** and **Correct label** for a permitted clip with an initial label. The reviewer enters an ID and may select a reason. Confirm records a confirmed decision. Correct records the replacement label as provisional.

[Reviewer controls](../frontend/src/components/LabelReviewPanel.tsx) · [Panel screenshot](label-review-panel.png)

## Complete saved review record

This is the complete synthetic example from [label-review-record.example.json](label-review-record.example.json). Permission and approval statements are supplied sample claims. A reference label may be null when unavailable.

```json
{
  "review_id": "119000c7-6f52-401b-971a-ef5dee17d538",
  "pattern_id": 3,
  "clip_id": 26,
  "action": "correct",
  "reference_label": "Indian Flying Fox",
  "previous_label": "Unknown call",
  "label": "Indian Flying Fox",
  "decision": "provisional",
  "reviewer_id": 7,
  "recorded_at": "2026-12-25T03:10:00Z",
  "reason": "incorrect_label",
  "provenance": {
    "sample_clip_id": "WSA-AUD-0003",
    "source": "xeno-canto XC825550 (location redacted)",
    "credit": "Recordist as listed on xeno-canto XC825550",
    "permission_basis": "Creative Commons BY-NC-ND 4.0, checked on the source page 24 Dec 2026",
    "reference_label_source": "xeno-canto species label; call type uncertain",
    "handling_restrictions": "Non-commercial use with credit; do not share edited or trimmed copies",
    "sample_type": "real",
    "scope_confirmation": "Team reports CWS online call, 18 Dec 2026: species in scope, internet datasets may be used",
    "workspace_approval": "Team reports approval on 18 Dec 2026 by CWS Senior Program Manager, Fundraising and Partnership"
  }
}
```

## Sensitive location details are excluded

The saved-record schema excludes recording locations, GPS coordinates, filenames and file paths. The record retains the clip identifier and provenance fields shown above. The example contains no sensitive recording location. Place names in free text are not automatically detected.

## Verification

[Backend tests](../backend/tests/test_label_review_actions.py) · [Source verification report](label-review-verification.md) · [Panel verification report](label-review-panel-verification.md)

The example and panel preview use synthetic review values. Live database persistence was not verified in the local checks. Reviewer IDs are entered manually.
