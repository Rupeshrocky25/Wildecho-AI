# Label decisions and saved reviews

Pattern Inspector retains the clip viewer and offers **Confirmed Identification**
and **Provisional / Descriptive Name** in the label form for fully approved
folders. The researcher can enter optional notes.

Saving sends the selected decision to the library API. The service records the
label, decision, verifier ID, timestamp and optional notes in identification
history. The inspector remains open and reloads the saved record. Its panel
shows the label, decision, verifier ID and recorded time. Older records may
lack fields, which are shown as not recorded. Free-text notes are not displayed
in this panel.

The verifier ID is the ID recorded by the existing API. The current client
defaults it to 1, so it is not proof of the signed-in researcher's identity.

The test in `backend/tests/test_label_review_record.py` checks that a
provisional sound label preserves history and records the decision, verifier,
time and notes. It passed when run directly with a mock session. A local
browser fixture also demonstrated selecting a provisional decision and
displaying the saved record. These checks do not establish a live database
review record.
