import React from 'react';

export type LabelReviewAction = 'confirm' | 'correct';
export type LabelReviewReason = '' | 'listened' | 'incorrect_label' | 'uncertain';

export interface LabelReviewRecord {
  review_id: string;
  pattern_id: number;
  clip_id: number;
  action: LabelReviewAction;
  reference_label?: string | null;
  previous_label: string;
  label: string;
  decision: 'confirmed' | 'provisional';
  reviewer_id: number;
  recorded_at: string;
  reason: LabelReviewReason | null;
  provenance?: Record<string, string>;
}

interface Props {
  record?: LabelReviewRecord;
  legacyReview?: { human_label?: string; species_name?: string; identification_status?: string; verified_by?: number; timestamp?: string };
  canReview: boolean;
  action: LabelReviewAction | null;
  onAction: (action: LabelReviewAction) => void;
  reviewerId: string;
  onReviewerId: (value: string) => void;
  correctedLabel: string;
  onCorrectedLabel: (value: string) => void;
  reason: LabelReviewReason;
  onReason: (value: LabelReviewReason) => void;
  onSubmit: (event: React.FormEvent) => void;
  saving: boolean;
  message: string;
}

export function LabelReviewPanel(props: Props) {
  const { record, legacyReview, canReview, action } = props;
  return <section aria-label="Label reviewer controls and saved record"
    style={{ background: '#0b1826', border: '1px solid #1b3a52', borderRadius: 10, padding: 12 }}>
    <strong>Label reviewer controls</strong>
    <div style={{ display: 'grid', gap: 8, marginTop: 10 }}>
      <div style={{ display: 'flex', gap: 8 }}>
        <button type="button" className="listen-button" disabled={!canReview || props.saving}
          onClick={() => props.onAction('confirm')}>Confirm label</button>
        <button type="button" className="listen-button" disabled={!canReview || props.saving}
          onClick={() => props.onAction('correct')}>Correct label</button>
      </div>
      {!canReview && <small>Save an initial label and open a permitted clip to review it.</small>}
      {action && canReview && <form onSubmit={props.onSubmit} style={{ display: 'grid', gap: 6 }}>
        <label>Reviewer ID <input type="number" min="1" required value={props.reviewerId}
          onChange={e => props.onReviewerId(e.target.value)} /></label>
        {action === 'correct' && <label>Corrected label <input required maxLength={255}
          value={props.correctedLabel} onChange={e => props.onCorrectedLabel(e.target.value)} /></label>}
        <label>Reason <select value={props.reason}
          onChange={e => props.onReason(e.target.value as LabelReviewReason)}>
          <option value="">Not provided</option>
          <option value="listened">Listened to clip</option>
          <option value="incorrect_label">Incorrect label</option>
          <option value="uncertain">Uncertain</option>
        </select></label>
        <button type="submit" className="listen-button" disabled={props.saving}>
          {action === 'confirm' ? 'Save confirmation' : 'Save correction'}
        </button>
        {action === 'correct' && <small>Corrections are provisional labels. Species links remain unchanged.</small>}
      </form>}
      {props.message && <p role="status">{props.message}</p>}
    </div>
    <h3>Saved review record</h3>
    {record ? <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '5px 12px', fontSize: 12, overflowWrap: 'anywhere' }}>
      <dt>Review ID</dt><dd>{record.review_id}</dd>
      <dt>Pattern ID</dt><dd>{record.pattern_id}</dd>
      <dt>Clip ID</dt><dd>{record.clip_id}</dd>
      <dt>Action</dt><dd>{record.action}</dd>
      <dt>Reference label</dt><dd>{record.reference_label || 'Not available'}</dd>
      <dt>Previous label</dt><dd>{record.previous_label}</dd>
      <dt>Label</dt><dd>{record.label}</dd>
      <dt>Decision</dt><dd>{record.decision}</dd>
      <dt>Reviewer ID</dt><dd>{record.reviewer_id}</dd>
      <dt>Recorded time (UTC)</dt><dd>{record.recorded_at}</dd>
      <dt>Reason</dt><dd>{record.reason || 'Not provided'}</dd>
      {Object.entries(record.provenance || {}).map(([field, value]) => <React.Fragment key={field}>
        <dt>{field.replace(/_/g, ' ')}</dt><dd>{value}</dd>
      </React.Fragment>)}
    </dl> : legacyReview ? <dl>
      <dt>Label</dt><dd>{legacyReview.human_label || legacyReview.species_name || 'Not recorded'}</dd>
      <dt>Decision</dt><dd>{legacyReview.identification_status || 'Not recorded'}</dd>
      <dt>Verifier ID</dt><dd>{legacyReview.verified_by ?? 'Not recorded'}</dd>
      <dt>Recorded time</dt><dd>{legacyReview.timestamp || 'Not recorded'}</dd>
    </dl> : <p>No saved review record available.</p>}
  </section>;
}
