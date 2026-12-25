# Label review evidence

Result: PASS

The example contains exactly these 12 fields:
- review_id
- pattern_id
- clip_id
- action
- reference_label
- previous_label
- label
- decision
- reviewer_id
- recorded_at
- reason
- provenance

The provenance object contains exactly these fields:
- sample_clip_id
- source
- credit
- permission_basis
- reference_label_source
- handling_restrictions
- sample_type
- scope_confirmation
- workspace_approval

Checks performed:
- Parsed the example JSON and checked field names and key value types.
- Compared the example field names with the backend record definition.
- Checked for the record append, metadata assignment and commit call.
- Checked that the reviewer panel references every field and offers Confirm label and Correct label.
- Checked that the README lists every field.
- The exact top-level and nested field allowlists exclude location, coordinate, filename and path fields.

The example is synthetic. These are source and example checks. They do not verify a live database transaction or a browser session.
