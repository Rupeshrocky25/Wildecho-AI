# Clip Viewer evidence

## Controls

Open a discovered sound folder in Pattern Inspector. The representative sample has Play and Pause controls. Each file entry shows its clip ID and a View spectrogram button. Selecting an entry or playing it updates the spectrogram for that segment.

The viewer requests the segment spectrogram endpoint and renders either its PNG response or its normalized data. Time runs left to right and frequency increases upward. The clip list displays IDs and durations in place of recording filenames and source paths.

## Verification

- The frontend production build passed (`npm run build` in `frontend`).
- A local browser demonstration used the actual Pattern Inspector with a fixture adapter and a locally supplied wildlife audio sample. Play changed to Pause, Pause returned to Play, and the spectrogram was visible for clip 26.
- The demonstration supplied a linear spectrogram computed from the first eight seconds of the local sample. The production endpoint can supply a stored image or generated mel-spectrogram data. The demonstration did not verify the live backend or its permission handling.

## Demonstration with a permitted clip

Use a clip whose permission has been confirmed by the project owner. Open its sound folder, select View spectrogram, and verify the clip ID. Press Play and Pause and confirm the plot remains associated with the selected ID. Capture only the viewer area and exclude recording locations, filenames, paths and personal details.

Keep the approval reference in the appropriate private record. The local demonstration does not establish licensing or approval for any particular recording.
