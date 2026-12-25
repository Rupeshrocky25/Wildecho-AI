# Clip Viewer evidence

## Controls

The viewer lists only clip IDs configured by the project owner. Set
`VITE_PERMITTED_CLIP_IDS` in the frontend build environment to a comma-separated
list of IDs with confirmed permission. An empty or missing value shows no
clips. For local development, use `frontend/.env.local` and restart Vite after
changing it. Rebuild the frontend for deployment after changing the list.
Keep approval references in the private project record.

This setting curates the viewer UI. It does not establish permission by itself
or restrict other application APIs. Do not add an ID until its permission has
been confirmed.

Open a discovered sound folder in Pattern Inspector. Each file entry shows its clip ID and an Open clip button. The selected clip panel keeps the ID visible and provides Play and Pause controls alongside its spectrogram. Opening or playing an entry updates the spectrogram for that segment.

The viewer requests the segment spectrogram endpoint and renders either its PNG response or its normalized data. Time runs left to right and frequency increases upward. The clip list displays IDs and durations in place of recording filenames and source paths. The existing pattern API still returns recording metadata, so viewer display changes alone do not establish API-wide confidentiality.

## Verification

- The frontend production build passed (`npm run build` in `frontend`).
- A local browser demonstration used the actual Pattern Inspector with a fixture adapter and a locally supplied wildlife audio sample. Play changed to Pause, Pause returned to Play, and the spectrogram was visible for clip 26.
- The demonstration supplied a linear spectrogram computed from the first eight seconds of the local sample. The production endpoint can supply a stored image or generated mel-spectrogram data. The demonstration did not verify the live backend or its permission handling.

## Demonstration with a permitted clip

Use a clip whose permission has been confirmed by the project owner. Open its sound folder, select Open clip, and verify the clip ID. Press Play and Pause and confirm the plot remains associated with the selected ID. Capture only the viewer area and exclude recording locations, filenames, paths and personal details.

Keep the approval reference in the appropriate private record. The local demonstration does not establish licensing or approval for any particular recording.
