# Label review provenance

Status: the team reports that CWS confirmed scope and data sources on an online call on 18 December 2026, and approved the workspace. Written evidence is held by the college and is not in this repository. The team reports that CWS agreed verbally. There is no written agreement for this field list.

| Field | Meaning |
| --- | --- |
| review_id | Unique ID of this review |
| pattern_id | Sound pattern reviewed |
| clip_id | Clip identifier |
| action | confirm or correct |
| reference_label | Linked verified species name, or null |
| previous_label | Label before the review |
| label | Label after the review |
| decision | confirmed or provisional |
| reviewer_id | Reviewer ID as entered (not a signed-in identity) |
| recorded_at | UTC time |
| reason | listened, incorrect_label, uncertain, or null |
| provenance | sample_clip_id, source, credit, permission_basis, reference_label_source, handling_restrictions, sample_type, scope_confirmation, workspace_approval |

## Location details

The record has no location or filename fields. Corrections containing coordinates,
degree notation or GPS wording are rejected, and such text in older labels is
replaced with `[location removed]`. Place names are not detected.

Provenance is filled for listed samples, matched by the catalogue number in the uploaded filename. Other clips show `not recorded`.
