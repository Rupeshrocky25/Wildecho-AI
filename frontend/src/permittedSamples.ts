// Populate only with clip IDs whose permission has been confirmed by the owner.
// An empty list displays no samples.
export const permittedSampleIds = new Set(
  (import.meta.env.VITE_PERMITTED_CLIP_IDS || '')
    .split(',')
    .map((value: string) => value.trim())
    .filter((value: string) => /^\d+$/.test(value))
    .map(Number)
    .filter((id: number) => Number.isSafeInteger(id) && id > 0)
);
