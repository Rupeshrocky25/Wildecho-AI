import React, { useState } from 'react';
import { 
  X, Search, Plus, Trash2, Edit2, Check, PawPrint, 
  Volume2, AlertTriangle, Tag, Sparkles 
} from 'lucide-react';
import { useSpecies, SpeciesItem } from '../contexts/SpeciesContext';

interface SpeciesLibraryModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectSpecies?: (species: SpeciesItem) => void;
}

export function SpeciesLibraryModal({ isOpen, onClose, onSelectSpecies }: SpeciesLibraryModalProps) {
  const { species, addSpecies, updateSpecies, deleteSpecies, addCallType, deleteCallType } = useSpecies();
  const [search, setSearch] = useState('');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editForm, setEditForm] = useState<{ common_name: string; scientific_name: string; taxonomy_family: string; emoji: string }>({
    common_name: '',
    scientific_name: '',
    taxonomy_family: '',
    emoji: '',
  });

  const [newCallTypeInputs, setNewCallTypeInputs] = useState<{ [speciesId: number]: string }>({});
  const [isAddingNew, setIsAddingNew] = useState(false);
  const [newSpeciesForm, setNewSpeciesForm] = useState({
    common_name: '',
    scientific_name: '',
    taxonomy_family: '',
    emoji: '🐾',
    color: 'peafowl',
  });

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

  const handleCreateSpecies = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSpeciesForm.common_name.trim()) return;
    await addSpecies({
      common_name: newSpeciesForm.common_name.trim(),
      scientific_name: newSpeciesForm.scientific_name.trim() || undefined,
      taxonomy_family: newSpeciesForm.taxonomy_family.trim() || 'Wildlife',
      emoji: newSpeciesForm.emoji.trim() || '🐾',
      color: newSpeciesForm.color || 'deer',
      call_types: [{ id: Date.now(), name: 'General Call' }],
    });
    setNewSpeciesForm({
      common_name: '',
      scientific_name: '',
      taxonomy_family: '',
      emoji: '🐾',
      color: 'peafowl',
    });
    setIsAddingNew(false);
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
              <p>Manage, rename, delete and expand species & call type references ({species.length} total)</p>
            </div>
          </div>
          <button className="modal-close" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </header>

        {/* Toolbar */}
        <div className="species-modal-toolbar">
          <div className="species-search-box">
            <Search size={16} />
            <input 
              type="text" 
              placeholder="Search by common, scientific or family name..." 
              value={search} 
              onChange={e => setSearch(e.target.value)}
            />
            {search && <button className="clear-search" onClick={() => setSearch('')}>×</button>}
          </div>

          <div className="species-toolbar-actions">
            <button 
              className={`toolbar-btn add-btn ${isAddingNew ? 'active' : ''}`}
              onClick={() => setIsAddingNew(!isAddingNew)}
            >
              <Plus size={16} /> Add Species
            </button>
          </div>
        </div>

        {/* Add New Form Collapse */}
        {isAddingNew && (
          <form className="add-species-panel" onSubmit={handleCreateSpecies}>
            <h3><Sparkles size={16} /> Add New Wildlife Species</h3>
            <div className="add-species-grid">
              <div>
                <label>Common Name *</label>
                <input 
                  type="text" 
                  placeholder="e.g. Indian Grey Hornbill" 
                  value={newSpeciesForm.common_name} 
                  onChange={e => setNewSpeciesForm({...newSpeciesForm, common_name: e.target.value})}
                  required 
                />
              </div>
              <div>
                <label>Scientific Name</label>
                <input 
                  type="text" 
                  placeholder="e.g. Ocyceros birostris" 
                  value={newSpeciesForm.scientific_name} 
                  onChange={e => setNewSpeciesForm({...newSpeciesForm, scientific_name: e.target.value})}
                />
              </div>
              <div>
                <label>Taxonomy / Family</label>
                <input 
                  type="text" 
                  placeholder="e.g. Bucerotidae" 
                  value={newSpeciesForm.taxonomy_family} 
                  onChange={e => setNewSpeciesForm({...newSpeciesForm, taxonomy_family: e.target.value})}
                />
              </div>
              <div style={{ maxWidth: '100px' }}>
                <label>Emoji Icon</label>
                <input 
                  type="text" 
                  value={newSpeciesForm.emoji} 
                  onChange={e => setNewSpeciesForm({...newSpeciesForm, emoji: e.target.value})}
                  maxLength={4}
                  style={{ textAlign: 'center', fontSize: '18px' }}
                />
              </div>
            </div>
            <div className="add-species-footer">
              <button type="submit" className="save-species-btn"><Plus size={15} /> Save to Library</button>
              <button type="button" className="cancel-btn" onClick={() => setIsAddingNew(false)}>Cancel</button>
            </div>
          </form>
        )}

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
                </article>
              );
            })
          ) : (
            <div className="empty-species-state">
              <AlertTriangle size={36} />
              <h4>No species found</h4>
              <p>Try searching for a different name or add a new species above.</p>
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
