import React, { useState, useRef, useEffect } from 'react';
import { 
  X, Search, Plus, Trash2, Edit2, Check, PawPrint, 
  Volume2, AlertTriangle, Tag, Folder, FolderOpen, FileAudio, Play, Pause
} from 'lucide-react';
import { useSpecies, SpeciesItem } from '../contexts/SpeciesContext';
import { api } from '../services/api';

interface SpeciesLibraryModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectSpecies?: (species: SpeciesItem) => void;
}

export function SpeciesLibraryModal({ isOpen, onClose, onSelectSpecies }: SpeciesLibraryModalProps) {
  const { species, updateSpecies, deleteSpecies, addCallType, deleteCallType } = useSpecies();
  const [search, setSearch] = useState('');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editForm, setEditForm] = useState<{ common_name: string; scientific_name: string; taxonomy_family: string; emoji: string }>({
    common_name: '',
    scientific_name: '',
    taxonomy_family: '',
    emoji: '',
  });

  const [newCallTypeInputs, setNewCallTypeInputs] = useState<{ [speciesId: number]: string }>({});
  const [expandedSpeciesId, setExpandedSpeciesId] = useState<number | null>(null);
  const [foldersBySpecies, setFoldersBySpecies] = useState<{ [speciesId: number]: any[] }>({});
  const [loadingFoldersId, setLoadingFoldersId] = useState<number | null>(null);
  const [playingSegId, setPlayingSegId] = useState<number | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    return () => {
      audioRef.current?.pause();
    };
  }, []);

  const toggleFolders = async (speciesId: number) => {
    if (expandedSpeciesId === speciesId) {
      setExpandedSpeciesId(null);
      return;
    }
    setExpandedSpeciesId(speciesId);
    setLoadingFoldersId(speciesId);
    try {
      const folders = await api.library.getSpeciesFolders(speciesId);
      setFoldersBySpecies(prev => ({ ...prev, [speciesId]: folders || [] }));
    } catch {
      setFoldersBySpecies(prev => ({ ...prev, [speciesId]: [] }));
    } finally {
      setLoadingFoldersId(null);
    }
  };

  const togglePlayClip = (segId: number) => {
    if (playingSegId === segId) {
      audioRef.current?.pause();
      setPlayingSegId(null);
      return;
    }
    audioRef.current?.pause();
    const player = new Audio(api.analysis.getSegmentAudio(segId));
    player.onended = () => setPlayingSegId(null);
    player.onerror = () => setPlayingSegId(null);
    player.play().catch(() => setPlayingSegId(null));
    audioRef.current = player;
    setPlayingSegId(segId);
  };

  const formatTime = (sec?: number) => {
    if (sec === undefined || sec === null) return '—';
    const m = Math.floor(sec / 60);
    const s = (sec % 60).toFixed(2).padStart(5, '0');
    return `${m}:${s}`;
  };

  if (!isOpen) return null;

  const filteredSpecies = species.filter(s => 
    s.common_name.toLowerCase().includes(search.toLowerCase()) ||
    (s.scientific_name && s.scientific_name.toLowerCase().includes(search.toLowerCase())) ||
    (s.taxonomy_family && s.taxonomy_family.toLowerCase().includes(search.toLowerCase()))
  );

  const startEditing = (s: SpeciesItem) => {
    setEditingId(s.id);
    setEditForm({
      common_name: s.common_name,
      scientific_name: s.scientific_name || '',
      taxonomy_family: s.taxonomy_family || '',
      emoji: s.emoji || '🐾',
    });
  };

  const handleSaveEdit = async (id: number) => {
    if (!editForm.common_name.trim()) return;
    await updateSpecies(id, {
      common_name: editForm.common_name.trim(),
      scientific_name: editForm.scientific_name.trim(),
      taxonomy_family: editForm.taxonomy_family.trim(),
      emoji: editForm.emoji.trim() || '🐾',
    });
    setEditingId(null);
  };

  const handleDelete = async (id: number, name: string) => {
    if (window.confirm(`Are you sure you want to delete "${name}" from the species sound library?`)) {
      await deleteSpecies(id);
      if (editingId === id) setEditingId(null);
    }
  };

  const handleAddCallType = async (speciesId: number) => {
    const name = newCallTypeInputs[speciesId]?.trim();
    if (!name) return;
    await addCallType(speciesId, name);
    setNewCallTypeInputs(prev => ({ ...prev, [speciesId]: '' }));
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <section 
        className="species-modal-card" 
        role="dialog" 
        aria-modal="true" 
        onClick={e => e.stopPropagation()}
      >
        <header className="species-modal-header">
          <div className="species-modal-title">
            <div className="modal-icon-badge">
              <PawPrint size={22} />
            </div>
            <div>
              <h2>Species Library Manager</h2>
              <p>Rename, edit call types, or remove audio-backed species ({species.length} total)</p>
            </div>
          </div>
          <button className="modal-close" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </header>

        {/* Toolbar */}
        <div className="species-modal-toolbar">
          <div className="species-search-box" style={{ flex: 1 }}>
            <Search size={16} />
            <input 
              type="text" 
              placeholder="Search by common, scientific or family name..." 
              value={search} 
              onChange={e => setSearch(e.target.value)}
            />
            {search && <button className="clear-search" onClick={() => setSearch('')}>×</button>}
          </div>
          <span style={{ fontSize: '11px', color: 'var(--muted)', whiteSpace: 'nowrap' }}>
            Species are added from analyzed audio only
          </span>
        </div>

        {/* Species List */}
        <div className="species-list-container">
          {filteredSpecies.length > 0 ? (
            filteredSpecies.map(s => {
              const isEditing = editingId === s.id;
              return (
                <article className={`species-manager-card ${isEditing ? 'editing' : ''}`} key={s.id}>
                  <div className="species-card-main">
                    <div className={`species-avatar ${s.color || 'deer'}`}>
                      {isEditing ? (
                        <input 
                          type="text" 
                          value={editForm.emoji} 
                          onChange={e => setEditForm({...editForm, emoji: e.target.value})} 
                          maxLength={3} 
                          className="avatar-emoji-input"
                        />
                      ) : (
                        <span>{s.emoji || s.common_name[0] || '🐾'}</span>
                      )}
                    </div>

                    <div className="species-details">
                      {isEditing ? (
                        <div className="species-edit-inputs">
                          <input 
                            type="text" 
                            className="edit-input name-input"
                            value={editForm.common_name} 
                            onChange={e => setEditForm({...editForm, common_name: e.target.value})}
                            placeholder="Common Name (Rename)"
                            autoFocus
                          />
                          <div className="edit-row-sub">
                            <input 
                              type="text" 
                              className="edit-input sub-input"
                              value={editForm.scientific_name} 
                              onChange={e => setEditForm({...editForm, scientific_name: e.target.value})}
                              placeholder="Scientific Name"
                            />
                            <input 
                              type="text" 
                              className="edit-input sub-input"
                              value={editForm.taxonomy_family} 
                              onChange={e => setEditForm({...editForm, taxonomy_family: e.target.value})}
                              placeholder="Family"
                            />
                          </div>
                        </div>
                      ) : (
                        <div>
                          <div className="species-title-row">
                            <h3>{s.common_name}</h3>
                            {s.count !== undefined && <span className="species-rec-count">{s.count} samples</span>}
                          </div>
                          <p className="species-meta">
                            {s.scientific_name && <i>{s.scientific_name}</i>}
                            {s.scientific_name && s.taxonomy_family && ' · '}
                            {s.taxonomy_family && <span>{s.taxonomy_family}</span>}
                          </p>
                        </div>
                      )}
                    </div>

                    {/* Action buttons: Rename & Delete */}
                    <div className="species-card-actions">
                      {isEditing ? (
                        <>
                          <button 
                            className="action-icon-btn save-btn" 
                            onClick={() => handleSaveEdit(s.id)} 
                            title="Save Changes"
                          >
                            <Check size={16} /> Save
                          </button>
                          <button 
                            className="action-icon-btn cancel-btn" 
                            onClick={() => setEditingId(null)}
                            title="Cancel Edit"
                          >
                            <X size={15} />
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            className="action-icon-btn edit-btn"
                            onClick={() => toggleFolders(s.id)}
                            title="View sound-pattern folders inside this species"
                          >
                            {expandedSpeciesId === s.id ? <FolderOpen size={15} /> : <Folder size={15} />} Folders
                          </button>
                          <button 
                            className="action-icon-btn edit-btn" 
                            onClick={() => startEditing(s)}
                            title="Rename / Edit Species"
                          >
                            <Edit2 size={15} /> Rename
                          </button>
                          <button 
                            className="action-icon-btn delete-btn" 
                            onClick={() => handleDelete(s.id, s.common_name)}
                            title="Delete Species from Library"
                          >
                            <Trash2 size={15} /> Delete
                          </button>
                        </>
                      )}
                    </div>
                  </div>

                  {/* Call Types Section */}
                  <div className="species-call-types">
                    <div className="call-types-header">
                      <span><Volume2 size={13} /> Call Types:</span>
                      <div className="add-call-type-inline">
                        <input 
                          type="text" 
                          placeholder="+ Add call type (e.g. Alarm Call)" 
                          value={newCallTypeInputs[s.id] || ''}
                          onChange={e => setNewCallTypeInputs({ ...newCallTypeInputs, [s.id]: e.target.value })}
                          onKeyDown={e => e.key === 'Enter' && (e.preventDefault(), handleAddCallType(s.id))}
                        />
                        <button 
                          type="button" 
                          onClick={() => handleAddCallType(s.id)} 
                          disabled={!newCallTypeInputs[s.id]?.trim()}
                        >
                          <Plus size={12} />
                        </button>
                      </div>
                    </div>
                    <div className="call-type-tags">
                      {s.call_types && s.call_types.length > 0 ? (
                        s.call_types.map(ct => (
                          <span className="call-type-tag" key={ct.id}>
                            <Tag size={10} />
                            {ct.name}
                            <button 
                              type="button" 
                              onClick={() => deleteCallType(s.id, ct.id)}
                              title={`Remove ${ct.name}`}
                            >
                              ×
                            </button>
                          </span>
                        ))
                      ) : (
                        <span className="no-call-types">No specific call types registered</span>
                      )}
                    </div>
                  </div>

                  {/* Transferred Sound-Pattern Folders */}
                  {expandedSpeciesId === s.id && (
                    <div style={{ marginTop: '10px', padding: '10px', background: '#07121c', border: '1px solid #1b3a52', borderRadius: '8px', display: 'grid', gap: '8px' }}>
                      {loadingFoldersId === s.id ? (
                        <div style={{ fontSize: '11px', color: 'var(--muted)' }}>Loading folders...</div>
                      ) : (foldersBySpecies[s.id] || []).length > 0 ? (
                        (foldersBySpecies[s.id] || []).map((folder: any) => (
                          <div key={folder.id} style={{ background: '#0b1826', border: '1px solid #244a66', borderRadius: '8px', padding: '8px 10px' }}>
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '6px', fontSize: '12px' }}>
                              <span style={{ display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 600 }}>
                                <FolderOpen size={14} color="#54e9df" />
                                {folder.folder_name}
                              </span>
                              <span style={{ fontSize: '10px', color: 'var(--muted)' }}>
                                {folder.occurrence_count} file{folder.occurrence_count === 1 ? '' : 's'} · {folder.identification_status}
                              </span>
                            </div>
                            <div style={{ display: 'grid', gap: '4px', maxHeight: '140px', overflowY: 'auto' }}>
                              {(folder.files || []).map((f: any) => {
                                const isPlaying = playingSegId === f.segment_id;
                                return (
                                  <div key={f.segment_id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', padding: '4px 6px', background: '#07121c', borderRadius: '5px', fontSize: '10.5px' }}>
                                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', minWidth: 0 }}>
                                      <button
                                        type="button"
                                        className="pattern-play"
                                        onClick={() => togglePlayClip(f.segment_id)}
                                        title={isPlaying ? 'Pause' : 'Play audio clip'}
                                      >
                                        {isPlaying ? <Pause size={10} /> : <Play size={10} />}
                                      </button>
                                      <FileAudio size={11} color="#7b95a6" style={{ flexShrink: 0 }} />
                                      <span style={{ color: '#edf4fa', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                        {f.clip_name}
                                      </span>
                                    </div>
                                    <span style={{ color: 'var(--muted)', whiteSpace: 'nowrap' }}>
                                      {formatTime(f.start_time_seconds)} → {formatTime(f.end_time_seconds)}
                                    </span>
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        ))
                      ) : (
                        <div style={{ fontSize: '11px', color: 'var(--muted)' }}>No sound-pattern folders linked yet.</div>
                      )}
                    </div>
                  )}
                </article>
              );
            })
          ) : (
            <div className="empty-species-state">
              <AlertTriangle size={36} />
              <h4>No species in library yet</h4>
              <p>Upload and analyze an audio recording in Setup, then identify a discovered sound pattern to add it to the Species Library.</p>
            </div>
          )}
        </div>

        <footer className="species-modal-footer">
          <span className="footer-status-pill">
            <span className="live-dot" /> Dynamic Library Synced
          </span>
          <button className="done-btn" onClick={onClose}>Done</button>
        </footer>
      </section>
    </div>
  );
}
