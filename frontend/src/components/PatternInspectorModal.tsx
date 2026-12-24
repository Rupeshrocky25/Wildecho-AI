import React, { useState, useEffect, useRef } from 'react';
import {
  X, Play, Pause, Volume2, Clock, Tag, CheckCircle2,
  AudioLines, Sparkles, AlertCircle, Layers, FolderOpen, FileAudio, Trash2
} from 'lucide-react';
import { api } from '../services/api';
import { permittedSampleIds } from '../permittedSamples';
import { useSpecies } from '../contexts/SpeciesContext';

interface PatternInspectorModalProps {
  patternId: number | null;
  initialMode?: 'inspect' | 'identify';
  onClose: () => void;
  onIdentified: () => void;
}

function ClipSpectrogram({ segmentId }: { segmentId: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [imageUrl, setImageUrl] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = '';
    setImageUrl('');
    setError('');
    const url = api.analysis.getSegmentAudio(segmentId).replace(/\/audio$/, '/spectrogram');
    fetch(url, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Spectrogram unavailable');
      if (response.headers.get('content-type')?.includes('image/')) {
        const blob = await response.blob();
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob);
        setImageUrl(objectUrl);
        return;
      }
      const { data } = await response.json();
      if (controller.signal.aborted || !Array.isArray(data) || !data.length || !data[0]?.length) return;
      const context = canvas.current?.getContext('2d');
      if (!context) return;
      const height = data.length, width = data[0].length;
      const pixels = context.createImageData(width, height);
      for (let y = 0; y < height; y++) {
        for (let x = 0; x < width; x++) {
          const v = Math.max(0, Math.min(1, Number(data[height - 1 - y][x]) || 0));
          const i = (y * width + x) * 4;
          pixels.data[i] = Math.round(255 * v);
          pixels.data[i + 1] = Math.round(220 * v * v);
          pixels.data[i + 2] = Math.round(75 + 100 * (1 - v));
          pixels.data[i + 3] = 255;
        }
      }
      if (canvas.current) { canvas.current.width = width; canvas.current.height = height; }
      context.putImageData(pixels, 0, 0);
    }).catch(() => { if (!controller.signal.aborted) setError('Spectrogram unavailable'); });
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [segmentId]);
  return <div style={{ background: '#0b1826', padding: '8px 12px', borderRadius: 10, flex: 'none' }}>
    <strong>Spectrogram for clip ID {segmentId}</strong>
    {error ? <p>{error}</p> : imageUrl
      ? <img src={imageUrl} alt={`Spectrogram for clip ${segmentId}`} style={{ width: '100%', maxHeight: 150, objectFit: 'contain' }} />
      : <canvas ref={canvas} aria-label={`Spectrogram for clip ${segmentId}`} style={{ display: 'block', width: '100%', height: 110, imageRendering: 'pixelated' }} />}
    <small>Time → · Frequency ↑</small>
  </div>;
}

export function PatternInspectorModal({
  patternId,
  initialMode = 'inspect',
  onClose,
  onIdentified,
}: PatternInspectorModalProps) {
  const { species, refreshSpecies } = useSpecies();
  const [pattern, setPattern] = useState<any>(null);
  const [timeline, setTimeline] = useState<any>(null);
  const [similar, setSimilar] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [playingSegmentId, setPlayingSegmentId] = useState<number | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioSegmentRef = useRef<number | null>(null);
  const [selectedSegmentId, setSelectedSegmentId] = useState<number | null>(null);
  const [playbackError, setPlaybackError] = useState('');
  const [reviewAction, setReviewAction] = useState<'confirm' | 'correct' | null>(null);
  const [reviewerId, setReviewerId] = useState('');
  const [correctedLabel, setCorrectedLabel] = useState('');
  const [reviewReason, setReviewReason] = useState<'' | 'listened' | 'incorrect_label' | 'uncertain'>('');
  const [reviewMessage, setReviewMessage] = useState('');
  useEffect(() => {
    setSelectedSegmentId(null); setPlayingSegmentId(null); setPlaybackError('');
    setReviewAction(null); setCorrectedLabel(''); setReviewReason(''); setReviewMessage('');
  }, [patternId]);

  // Identification form state
  const [label, setLabel] = useState('');
  const [isBiological, setIsBiological] = useState(true);
  const [saveMode, setSaveMode] = useState<'new' | 'existing'>('new');
  const [soundCategory, setSoundCategory] = useState('wildlife');
  const [scientificName, setScientificName] = useState('');
  const [callTypeName, setCallTypeName] = useState('');
  const [selectedSpeciesId, setSelectedSpeciesId] = useState<number | ''>('');
  const [existingSearch, setExistingSearch] = useState('');
  const [notes, setNotes] = useState('');
  const [identificationStatus, setIdentificationStatus] = useState<'confirmed' | 'provisional'>('confirmed');
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState('');

  const handleDeletePattern = async () => {
    if (!patternId) return;
    const displayName = pattern?.human_label || pattern?.name || `Sound Folder #${patternId}`;
    if (!window.confirm(`Delete "${displayName}" from Discovered Sound Patterns? Your original uploaded recording will be kept.`)) {
      return;
    }
    setDeleting(true);
    setError('');
    try {
      await api.library.deletePattern(patternId);
      audioRef.current?.pause();
      onIdentified();
      onClose();
    } catch (e: any) {
      setError(e?.message || 'Failed to delete discovered sound');
    } finally {
      setDeleting(false);
    }
  };

  const handleConfirmSuggested = async () => {
    if (!patternId) return;
    setSaving(true);
    setError('');
    try {
      const res = await api.library.confirmMatch(patternId);
      await refreshSpecies();
      onIdentified();
      const reloaded = await api.analysis.getPattern(patternId);
      setPattern(reloaded);
      setSaveSuccess(`Confirmed match (${res.additional_references_saved || 0} additional reference clip(s) added to Species Library).`);
    } catch (e: any) {
      setError(e?.message || 'Failed to confirm match');
    } finally {
      setSaving(false);
    }
  };

  const handleRejectSuggested = async () => {
    if (!patternId) return;
    setSaving(true);
    setError('');
    try {
      await api.library.rejectMatch(patternId, 'Rejected by researcher');
      await refreshSpecies();
      onIdentified();
      const reloaded = await api.analysis.getPattern(patternId);
      setPattern(reloaded);
      setSaveSuccess('Suggested match rejected. Acoustic group retained as unidentified.');
    } catch (e: any) {
      setError(e?.message || 'Failed to reject match');
    } finally {
      setSaving(false);
    }
  };

  useEffect(() => {
    if (!patternId) return;
    let mounted = true;
    setPattern(null);
    setTimeline(null);
    setLoading(true);
    setError('');
    setSaveSuccess('');

    api.analysis
      .getPattern(patternId)
      .then(async (pat) => {
        if (!mounted) return;
        setPattern(pat);
        setLabel(pat.human_label || '');
        setIdentificationStatus(pat.metadata?.identification_status === 'provisional' ? 'provisional' : 'confirmed');
        setIsBiological(pat.is_biological !== false);
        setSoundCategory(pat.sound_category || (pat.is_biological === false ? 'machinery' : 'wildlife'));
        setSelectedSpeciesId(pat.verified_species_id || '');
        setSaveMode(pat.verified_species_id ? 'existing' : 'new');

        const recId = pat.metadata?.recording_id || pat.occurrences?.[0]?.audio_segment?.recording_id;
        if (recId) {
          try {
            const tl = await api.analysis.getRecordingTimeline(recId);
            if (mounted) setTimeline(tl);
          } catch {
            // Optional timeline
          }
        }

        try {
          const sim = await api.library.searchSimilarPattern(patternId, 5, 0.5);
          if (mounted) setSimilar(sim || []);
        } catch {
          // Optional similarity
        }
      })
      .catch((e) => {
        if (mounted) setError(e?.message || 'Failed to load pattern details');
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });

    return () => {
      mounted = false;
      if (audioRef.current) {
        audioRef.current.pause();
      }
    };
  }, [patternId]);

  if (!patternId) return null;

  const permittedOccurrences = (pattern?.occurrences || []).filter(
    (occ: any) => permittedSampleIds.has(occ.audio_segment?.id)
  );
  const availableClipIds = new Set<number>(
    permittedOccurrences.map((occ: any) => occ.audio_segment.id)
  );
  const representativeId = pattern?.representative_segment_id;
  if (permittedSampleIds.has(representativeId)) availableClipIds.add(representativeId);
  const folderFullyPermitted = availableClipIds.size > 0
    && (pattern?.occurrences || []).length === permittedOccurrences.length
    && (!representativeId || permittedSampleIds.has(representativeId));
  const activeClipId = selectedSegmentId && availableClipIds.has(selectedSegmentId)
    ? selectedSegmentId
    : availableClipIds.values().next().value;
  const history = Array.isArray(pattern?.metadata?.identification_history)
    ? pattern.metadata.identification_history : [];
  const reviewEntry = [...history].reverse().find((entry: any) =>
    ['label_decision', 'identified_sound', 'approved_species'].includes(entry?.action)
  );
  const savedReview = reviewEntry || (pattern?.verified_at ? {
    human_label: pattern.human_label,
    verified_by: pattern.verified_by,
    timestamp: pattern.verified_at,
    identification_status: pattern.metadata?.identification_status,
  } : null);
  const labelReviews = Array.isArray(pattern?.metadata?.label_review_records)
    ? pattern.metadata.label_review_records : [];
  const latestLabelReview = labelReviews[labelReviews.length - 1];

  const submitLabelReview = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!patternId || !activeClipId || !reviewAction) return;
    const id = Number(reviewerId);
    if (!Number.isSafeInteger(id) || id < 1) {
      setReviewMessage('Enter a valid reviewer ID.');
      return;
    }
    setSaving(true);
    setReviewMessage('');
    try {
      await api.library.reviewLabel(patternId, {
        clip_id: activeClipId, reviewer_id: id, action: reviewAction,
        corrected_label: reviewAction === 'correct' ? correctedLabel.trim() : undefined,
        reason: reviewReason || undefined,
      });
      setReviewAction(null);
      setReviewMessage('Review saved.');
      try {
        setPattern(await api.analysis.getPattern(patternId));
        onIdentified();
      } catch {
        setReviewMessage('Review saved. Reopen the folder to reload it.');
      }
    } catch (e: any) {
      setReviewMessage(e?.message || 'Could not save review.');
    } finally {
      setSaving(false);
    }
  };

  const openClip = (segmentId: number) => {
    if (!availableClipIds.has(segmentId)) return;
    audioRef.current?.pause();
    setPlayingSegmentId(null);
    setPlaybackError('');
    setSelectedSegmentId(segmentId);
  };

  const togglePlaySegment = (segmentId: number) => {
    if (!availableClipIds.has(segmentId)) return;
    setSelectedSegmentId(segmentId);
    setPlaybackError('');
    if (playingSegmentId === segmentId) {
      audioRef.current?.pause();
      setPlayingSegmentId(null);
      return;
    }
    if (audioSegmentRef.current !== segmentId || !audioRef.current) {
      audioRef.current?.pause();
      audioRef.current = new Audio(api.analysis.getSegmentAudio(segmentId));
      audioSegmentRef.current = segmentId;
    }
    const player = audioRef.current;
    const failed = () => {
      if (audioRef.current === player) {
        setPlayingSegmentId(null);
        setPlaybackError('Clip playback unavailable.');
      }
    };
    player.onended = () => { if (audioRef.current === player) setPlayingSegmentId(null); };
    player.onerror = failed;
    setPlayingSegmentId(segmentId);
    player.play().catch(failed);
  };

  const handleIdentifySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!folderFullyPermitted) return;
    const isAddingToExisting = isBiological && saveMode === 'existing';
    const chosenSpecies = isAddingToExisting && selectedSpeciesId
      ? species.find(s => s.id === Number(selectedSpeciesId))
      : null;

    if (isAddingToExisting && !chosenSpecies) {
      setError('Please select an existing Species Library entry.');
      return;
    }

    const finalLabel = isAddingToExisting
      ? chosenSpecies!.common_name.trim()
      : label.trim();

    if (!finalLabel) {
      setError('Please enter a name for the new Species Library entry.');
      return;
    }

    setSaving(true);
    setError('');
    try {
      await api.library.identifyPattern(patternId, {
        label: finalLabel,
        is_biological: isBiological,
        sound_category: isBiological ? 'wildlife' : soundCategory,
        species_id: isAddingToExisting && chosenSpecies ? chosenSpecies.id : undefined,
        scientific_name: isBiological && !isAddingToExisting ? (scientificName.trim() || finalLabel) : undefined,
        call_type_name: isBiological && callTypeName.trim() ? callTypeName.trim() : undefined,
        notes: notes.trim() || undefined,
        identification_status: identificationStatus,
      });
      setSaveSuccess('Label decision saved.');
      await refreshSpecies();
      onIdentified();
      try {
        setPattern(await api.analysis.getPattern(patternId));
      } catch {
        setError('Decision saved. Reopen the folder to reload the review record.');
      }
    } catch (e: any) {
      setError(e?.message || 'Failed to save identification');
    } finally {
      setSaving(false);
    }
  };

  const formatTime = (sec?: number) => {
    if (sec === undefined || sec === null) return '—';
    const m = Math.floor(sec / 60);
    const s = (sec % 60).toFixed(2).padStart(5, '0');
    return `${m}:${s}`;
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <section
        className="species-modal-card"
        role="dialog"
        aria-modal="true"
        onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: '920px', width: '94vw', maxHeight: '90vh', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}
      >
        <header className="species-modal-header" style={{ flex: 'none', padding: '12px 16px' }}>
          <div className="species-modal-title">
            <div className="modal-icon-badge">
              <FolderOpen size={20} />
            </div>
            <div>
              <h2 style={{ fontSize: '16px', margin: 0 }}>{`Sound Folder #${patternId}`}</h2>
              <p style={{ fontSize: '11px', margin: 0 }}>
                {pattern?.is_unique ? '1 audio file (unique sound)' : `${pattern?.occurrences?.length || pattern?.occurrence_count || 0} audio files in this folder`}
                {pattern?.avg_spectral_centroid ? ` · ${Math.round(pattern.avg_spectral_centroid)} Hz centroid` : ''}
                {pattern?.embedding_model ? ` · ${pattern.embedding_model}` : ''}
              </p>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <button
              type="button"
              className="action-icon-btn delete-btn"
              disabled={deleting || saving}
              onClick={handleDeletePattern}
              title="Delete this discovered sound folder"
              style={{ padding: '6px 10px', fontSize: '11px', display: 'flex', alignItems: 'center', gap: '5px' }}
            >
              <Trash2 size={13} /> {deleting ? 'Deleting...' : 'Delete'}
            </button>
            <button className="modal-close" onClick={onClose} aria-label="Close">
              <X size={18} />
            </button>
          </div>
        </header>

        <div style={{ padding: '12px 16px', display: 'grid', gap: '10px', flex: 1, minHeight: 0, overflow: 'hidden' }}>
          {loading && <div style={{ color: 'var(--muted)' }}>Loading acoustic group details...</div>}
          {error && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#ff8a8a', background: 'rgba(255,80,80,0.1)', padding: '10px 12px', borderRadius: '8px', fontSize: '12px' }}>
              <AlertCircle size={16} /> <span>{error}</span>
            </div>
          )}
          {saveSuccess && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#3bf0b8', background: 'rgba(13,226,162,0.12)', padding: '10px 12px', borderRadius: '8px', fontSize: '12px' }}>
              <CheckCircle2 size={16} /> <span>{saveSuccess}</span>
            </div>
          )}

          {/* Suggested / Auto-Matched Species Banner */}
          {folderFullyPermitted && (pattern?.candidate_species_id || pattern?.metadata?.auto_matched) && pattern?.status !== 'verified' && (
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '10px', flexWrap: 'wrap', padding: '10px 12px', borderRadius: '8px', background: pattern?.metadata?.auto_matched ? 'rgba(13,226,162,0.1)' : 'rgba(255,169,39,0.12)', border: `1px solid ${pattern?.metadata?.auto_matched ? '#0de2a2' : '#ffa927'}`, fontSize: '12px' }}>
              <div>
                <strong>
                  {pattern?.metadata?.auto_matched ? 'Auto-Matched to Species: ' : 'Suggested Match (Needs Review): '}
                  {pattern?.candidate_species?.common_name || pattern?.verified_species?.common_name || pattern?.metadata?.suggested_species_name || pattern?.metadata?.matched_species_name || pattern?.human_label}
                </strong>
                {pattern?.metadata?.match_confidence !== undefined && (
                  <span style={{ color: 'var(--muted)', marginLeft: '8px' }}>
                    ({Math.round(pattern.metadata.match_confidence * 100)}% acoustic similarity)
                  </span>
                )}
              </div>
              <div style={{ display: 'flex', gap: '8px' }}>
                <button type="button" className="listen-button" style={{ borderColor: '#0de2a2', color: '#0de2a2' }} disabled={saving} onClick={handleConfirmSuggested}>
                  Confirm Match
                </button>
                <button type="button" className="listen-button" style={{ borderColor: '#ff7b7b', color: '#ff7b7b' }} disabled={saving} onClick={handleRejectSuggested}>
                  Reject
                </button>
              </div>
            </div>
          )}

          {/* Two-column compact fit-screen body */}
          <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1.15fr) minmax(0, 0.85fr)', gap: '12px', flex: 1, minHeight: 0, overflow: 'hidden' }}>
          {/* Left column: Sample player + Save form */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', minHeight: 0, overflowY: 'auto' }}>
          {activeClipId && (() => {
            const clipId = activeClipId;
            return <section aria-label="Selected clip viewer" style={{ display: 'grid', gap: 8 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 12px', background: '#0b1826', borderRadius: 10 }}>
                <strong>Selected clip</strong>
                <span aria-label="Selected clip identifier" style={{ display: 'inline-block', padding: '4px 9px', border: '1px solid #54e9df', borderRadius: 6, color: '#54e9df', fontFamily: 'monospace', fontWeight: 700 }}>
                  Clip ID: {clipId}
                </span>
                <button type="button" className="listen-button" onClick={() => togglePlaySegment(clipId)}>
                  {playingSegmentId === clipId ? <Pause size={12} /> : <Play size={12} />}
                  {playingSegmentId === clipId ? 'Pause' : 'Play'}
                </button>
              </div>
              {playbackError && <p role="alert">{playbackError}</p>}
              <ClipSpectrogram key={clipId} segmentId={clipId} />
              <small>Open only samples approved for your use.</small>
            </section>;
          })()}

          {pattern && !activeClipId && <p role="status">No approved clips are configured for this folder.</p>}

          <section aria-label="Saved review record" style={{ background: '#0b1826', border: '1px solid #1b3a52', borderRadius: 10, padding: 12 }}>
            <strong>Saved review record</strong>
            {latestLabelReview ? (
              <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '5px 12px', fontSize: 12, marginBottom: 0, overflowWrap: 'anywhere' }}>
                <dt>Review ID</dt><dd>{latestLabelReview.review_id}</dd>
                <dt>Pattern ID</dt><dd>{latestLabelReview.pattern_id}</dd>
                <dt>Clip ID</dt><dd>{latestLabelReview.clip_id}</dd>
                <dt>Action</dt><dd>{latestLabelReview.action}</dd>
                <dt>Previous label</dt><dd>{latestLabelReview.previous_label || 'Not recorded'}</dd>
                <dt>Label</dt><dd>{latestLabelReview.label}</dd>
                <dt>Decision</dt><dd>{latestLabelReview.decision}</dd>
                <dt>Reviewer ID</dt><dd>{latestLabelReview.reviewer_id}</dd>
                <dt>Recorded time</dt><dd>{latestLabelReview.recorded_at}</dd>
                <dt>Reason</dt><dd>{latestLabelReview.reason || 'Not provided'}</dd>
              </dl>
            ) : savedReview ? (
              <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '5px 12px', fontSize: 12, marginBottom: 0 }}>
                <dt>Label</dt><dd>{savedReview.human_label || savedReview.species_name || 'Not recorded'}</dd>
                <dt>Decision</dt><dd>{savedReview.identification_status || 'Not recorded'}</dd>
                <dt>Verifier ID</dt><dd>{savedReview.verified_by ?? 'Not recorded'}</dd>
                <dt>Recorded time</dt><dd>{savedReview.timestamp || 'Not recorded'}</dd>
              </dl>
            ) : <p style={{ fontSize: 12 }}>No saved review record available.</p>}
            {pattern?.human_label && activeClipId && (
              <div style={{ display: 'grid', gap: 8, marginTop: 10 }}>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button type="button" className="listen-button" onClick={() => { setReviewAction('confirm'); setReviewMessage(''); }}>Confirm label</button>
                  <button type="button" className="listen-button" onClick={() => { setReviewAction('correct'); setCorrectedLabel(''); setReviewMessage(''); }}>Correct label</button>
                </div>
                {reviewAction && <form onSubmit={submitLabelReview} style={{ display: 'grid', gap: 6 }}>
                  <label>Reviewer ID <input type="number" min="1" required value={reviewerId} onChange={e => setReviewerId(e.target.value)} /></label>
                  {reviewAction === 'correct' && <label>Corrected label <input required maxLength={255} value={correctedLabel} onChange={e => setCorrectedLabel(e.target.value)} /></label>}
                  <label>Reason
                    <select value={reviewReason} onChange={e => setReviewReason(e.target.value as typeof reviewReason)}>
                      <option value="">Not provided</option>
                      <option value="listened">Listened to clip</option>
                      <option value="incorrect_label">Incorrect label</option>
                      <option value="uncertain">Uncertain</option>
                    </select>
                  </label>
                  <button type="submit" className="listen-button" disabled={saving}>{reviewAction === 'confirm' ? 'Save confirmation' : 'Save correction'}</button>
                  {reviewAction === 'correct' && <small>Corrections are provisional labels. Species links remain unchanged.</small>}
                </form>}
                {reviewMessage && <p role="status">{reviewMessage}</p>}
              </div>
            )}
          </section>

          {/* Identification / Save Folder Form */}
          {folderFullyPermitted && <form onSubmit={handleIdentifySubmit} style={{ background: '#0b1826', border: '1px solid #1b3a52', borderRadius: '10px', padding: '12px', display: 'grid', gap: '8px', alignContent: 'start' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <strong style={{ fontSize: '13px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <Tag size={14} /> Name & Save Entire Folder to Species Library
              </strong>
              <div style={{ display: 'flex', gap: '8px', fontSize: '11px' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: '4px', cursor: 'pointer' }}>
                  <input type="radio" checked={isBiological} onChange={() => setIsBiological(true)} />
                  Biological Species
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: '4px', cursor: 'pointer' }}>
                  <input type="radio" checked={!isBiological} onChange={() => setIsBiological(false)} />
                  Non-Biological Sound
                </label>
              </div>
            </div>

            {isBiological && (
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={() => { setSaveMode('new'); setSelectedSpeciesId(''); setError(''); }}
                  style={{
                    flex: '1 1 180px',
                    padding: '8px 10px',
                    borderRadius: '7px',
                    border: `1px solid ${saveMode === 'new' ? '#54e9df' : '#244a66'}`,
                    background: saveMode === 'new' ? 'rgba(84, 233, 223, 0.14)' : '#07121c',
                    color: saveMode === 'new' ? '#e8ffff' : 'var(--muted)',
                    fontSize: '12px',
                    fontWeight: saveMode === 'new' ? 600 : 500,
                    cursor: 'pointer',
                  }}
                >
                  Create New Entry
                </button>
                <button
                  type="button"
                  disabled={species.length === 0}
                  onClick={() => { setSaveMode('existing'); setError(''); }}
                  style={{
                    flex: '1 1 180px',
                    padding: '8px 10px',
                    borderRadius: '7px',
                    border: `1px solid ${saveMode === 'existing' ? '#54e9df' : '#244a66'}`,
                    background: saveMode === 'existing' ? 'rgba(84, 233, 223, 0.14)' : '#07121c',
                    color: species.length === 0 ? 'rgba(143,163,176,0.45)' : (saveMode === 'existing' ? '#e8ffff' : 'var(--muted)'),
                    fontSize: '12px',
                    fontWeight: saveMode === 'existing' ? 600 : 500,
                    cursor: species.length === 0 ? 'not-allowed' : 'pointer',
                  }}
                >
                  Add to Existing Entry ({species.length})
                </button>
              </div>
            )}

            {isBiological && saveMode === 'existing' ? (
              <div style={{ display: 'grid', gap: '8px' }}>
                <input
                  type="text"
                  placeholder="Search existing Species Library entries..."
                  value={existingSearch}
                  onChange={(e) => setExistingSearch(e.target.value)}
                  style={{ padding: '7px 10px', borderRadius: '6px', background: '#07121c', border: '1px solid #244a66', color: 'inherit', fontSize: '12px' }}
                />
                <div style={{ display: 'grid', gap: '6px', maxHeight: '150px', overflowY: 'auto' }}>
                  {species
                    .filter(s => {
                      const q = existingSearch.trim().toLowerCase();
                      if (!q) return true;
                      return (
                        s.common_name.toLowerCase().includes(q) ||
                        (s.scientific_name && s.scientific_name.toLowerCase().includes(q))
                      );
                    })
                    .map(s => {
                      const isSelected = Number(selectedSpeciesId) === s.id;
                      return (
                        <button
                          type="button"
                          key={s.id}
                          onClick={() => { setSelectedSpeciesId(s.id); setLabel(s.common_name); setError(''); }}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: '10px',
                            padding: '8px 10px',
                            borderRadius: '7px',
                            border: `1px solid ${isSelected ? '#0de2a2' : '#1b3a52'}`,
                            background: isSelected ? 'rgba(13, 226, 162, 0.14)' : '#07121c',
                            color: '#edf4fa',
                            fontSize: '12px',
                            cursor: 'pointer',
                            textAlign: 'left',
                          }}
                        >
                          <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                            <span>{s.emoji || '🐾'}</span>
                            <span>
                              <b>{s.common_name}</b>
                              {s.scientific_name ? <small style={{ color: 'var(--muted)', marginLeft: '6px', fontStyle: 'italic' }}>{s.scientific_name}</small> : null}
                            </span>
                          </span>
                          <span style={{ fontSize: '11px', color: 'var(--muted)', whiteSpace: 'nowrap' }}>
                            {s.count !== undefined ? `${s.count} clip${s.count === 1 ? '' : 's'}` : 'Existing entry'}
                          </span>
                        </button>
                      );
                    })}
                </div>
                <input
                  type="text"
                  placeholder="Call type (optional, e.g. Alarm, Contact)"
                  value={callTypeName}
                  onChange={(e) => setCallTypeName(e.target.value)}
                  style={{ padding: '7px 10px', borderRadius: '6px', background: '#07121c', border: '1px solid #244a66', color: 'inherit', fontSize: '12px' }}
                />
                <div style={{ fontSize: '11px', color: '#8ad8ce' }}>
                  This folder will be added as a separate sub-folder inside the selected entry without overwriting or merging existing folders.
                </div>
              </div>
            ) : (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '8px' }}>
                <input
                  type="text"
                  placeholder={isBiological ? 'New species name (e.g. Asian Koel)' : 'Sound name (e.g. Diesel Generator, Rain, Speech)'}
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  style={{ padding: '7px 10px', borderRadius: '6px', background: '#07121c', border: '1px solid #244a66', color: 'inherit', fontSize: '12px' }}
                />

                {isBiological ? (
                  <>
                    <input
                      type="text"
                      placeholder="Scientific name (optional)"
                      value={scientificName}
                      onChange={(e) => setScientificName(e.target.value)}
                      style={{ padding: '7px 10px', borderRadius: '6px', background: '#07121c', border: '1px solid #244a66', color: 'inherit', fontSize: '12px' }}
                    />
                    <input
                      type="text"
                      placeholder="Call type (e.g. Caw, Alarm)"
                      value={callTypeName}
                      onChange={(e) => setCallTypeName(e.target.value)}
                      style={{ padding: '7px 10px', borderRadius: '6px', background: '#07121c', border: '1px solid #244a66', color: 'inherit', fontSize: '12px' }}
                    />
                  </>
                ) : (
                  <select
                    value={soundCategory}
                    onChange={(e) => setSoundCategory(e.target.value)}
                    style={{ padding: '7px 10px', borderRadius: '6px', background: '#07121c', border: '1px solid #244a66', color: 'inherit', fontSize: '12px' }}
                  >
                    <option value="machinery">Machinery / Industrial</option>
                    <option value="vehicle">Vehicle / Traffic</option>
                    <option value="voice">Human Voice / Speech</option>
                    <option value="music">Music / Instrument</option>
                    <option value="weather">Weather / Water</option>
                    <option value="other">Other Environmental</option>
                  </select>
                )}
              </div>
            )}

            <div role="group" aria-label="Label decision" style={{ display: 'flex', gap: '12px', alignItems: 'center', fontSize: '11px' }}>
              <span style={{ color: 'var(--muted)' }}>Label Status:</span>
              <label style={{ display: 'flex', alignItems: 'center', gap: '4px', cursor: 'pointer' }}>
                <input type="radio" checked={identificationStatus === 'confirmed'} onChange={() => setIdentificationStatus('confirmed')} />
                Confirmed Identification
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: '4px', cursor: 'pointer' }}>
                <input type="radio" checked={identificationStatus === 'provisional'} onChange={() => setIdentificationStatus('provisional')} />
                Provisional / Descriptive Name
              </label>
            </div>

            <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
              <input
                type="text"
                placeholder="Notes (optional)"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                style={{ flex: 1, padding: '7px 10px', borderRadius: '6px', background: '#07121c', border: '1px solid #244a66', color: 'inherit', fontSize: '12px' }}
              />
              <button
                type="submit"
                disabled={saving || !!saveSuccess || (isBiological && saveMode === 'existing' && !selectedSpeciesId)}
                className="upload-btn"
                style={{ padding: '7px 14px', fontSize: '12px', marginTop: 0 }}
              >
                {saving
                  ? 'Moving Folder...'
                  : (isBiological
                      ? (saveMode === 'existing'
                          ? `Add Folder (${pattern?.occurrences?.length || pattern?.occurrence_count || 1} files) to Existing Entry`
                          : `Save Folder (${pattern?.occurrences?.length || pattern?.occurrence_count || 1} files) to Species Library`)
                      : 'Save Sound Label')}
              </button>
            </div>
            <div style={{ fontSize: '10.5px', color: 'var(--muted)' }}>
              All audio files, timestamps, and embeddings move together and leave active Sound Discovery.
            </div>
          </form>}
          {pattern && !folderFullyPermitted && <p role="status">Folder actions require all clips to be approved.</p>}
          </div>

          {/* Right column: Folder Contents + Compact Source Info */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', minHeight: 0, overflow: 'hidden' }}>
          {/* Folder Contents: Individual Audio Files */}
          {permittedOccurrences.length > 0 && (
            <div style={{ background: '#0b1826', border: '1px solid #1b3a52', borderRadius: '10px', padding: '10px', display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0, overflow: 'hidden' }}>
              <strong style={{ fontSize: '12px', display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '6px', flex: 'none' }}>
                <FileAudio size={14} color="#54e9df" /> Approved clips ({permittedOccurrences.length})
              </strong>
              <div style={{ display: 'grid', gap: '5px', flex: 1, minHeight: 0, overflowY: 'auto', alignContent: 'start' }}>
                {permittedOccurrences.map((occ: any) => {
                  const seg = occ.audio_segment;
                  if (!seg) return null;
                  const isPlaying = playingSegmentId === seg.id;
                  const clipName = `Clip ID: ${seg.id}`;
                  return (
                    <div key={occ.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', padding: '6px 8px', background: '#07121c', borderRadius: '6px', fontSize: '10.5px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', minWidth: 0 }}>
                        <button
                          type="button"
                          className="pattern-play"
                          onClick={() => togglePlaySegment(seg.id)}
                          title={isPlaying ? 'Pause clip' : 'Play clip'}
                        >
                          {isPlaying ? <Pause size={11} /> : <Play size={11} />}
                        </button>
                        <div style={{ minWidth: 0 }}>
                          <div style={{ color: '#edf4fa', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {clipName}
                          </div>
                          <div style={{ color: 'var(--muted)', fontSize: '9.5px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {seg.duration_seconds?.toFixed(2)}s
                          </div>
                        </div>
                      </div>
                      <button type="button" className="listen-button" onClick={() => openClip(seg.id)}>Open clip</button>
                      <span style={{ color: 'var(--muted)', whiteSpace: 'nowrap', fontSize: '10px' }}>
                        {Math.round((occ.similarity_score || 1) * 100)}%
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Compact Source Recording Metadata */}
          {timeline && (
            <div style={{ background: '#0b1826', border: '1px solid #1b3a52', borderRadius: '10px', padding: '8px 10px', fontSize: '10.5px', flex: 'none', color: 'var(--muted)', display: 'flex', flexWrap: 'wrap', gap: '10px' }}>
              <span><Clock size={11} style={{ verticalAlign: 'middle', marginRight: '3px' }} /><b style={{ color: '#e0f8ff' }}>{formatTime(timeline.duration_seconds)}</b></span>
              <span>First: <b style={{ color: '#e0f8ff' }}>{formatTime(timeline.timeline?.first_sound_time)}</b></span>
              <span>Last: <b style={{ color: '#e0f8ff' }}>{formatTime(timeline.timeline?.last_sound_time)}</b></span>
              <span>Silence: <b style={{ color: '#e0f8ff' }}>{timeline.silence_intervals?.length || 0}</b></span>
            </div>
          )}
          </div>
          </div>
        </div>
      </section>
    </div>
  );
}
