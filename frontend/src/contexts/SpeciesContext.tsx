import React, { createContext, useContext, useState, useEffect } from 'react';
import { api } from '../services/api';

export interface CallTypeItem {
  id: number;
  name: string;
}

export interface SpeciesItem {
  id: number;
  common_name: string;
  scientific_name?: string;
  taxonomy_family?: string;
  emoji: string;
  color: string;
  call_types?: CallTypeItem[];
  description?: string;
  count?: number;
  status?: string;
}

const DEFAULT_SPECIES: SpeciesItem[] = [];

const STORAGE_KEY = 'wildecho_species_library_v2';

interface SpeciesContextType {
  species: SpeciesItem[];
  loading: boolean;
  addSpecies: (item: Omit<SpeciesItem, 'id'>) => Promise<SpeciesItem>;
  updateSpecies: (id: number, updates: Partial<SpeciesItem>) => Promise<void>;
  deleteSpecies: (id: number) => Promise<void>;
  addCallType: (speciesId: number, name: string) => Promise<void>;
  deleteCallType: (speciesId: number, callTypeId: number) => Promise<void>;
  resetToDefaults?: () => void;
  getSpeciesByName: (name?: string) => SpeciesItem | undefined;
}

const SpeciesContext = createContext<SpeciesContextType | null>(null);

export function SpeciesProvider({ children }: { children: React.ReactNode }) {
  const [species, setSpecies] = useState<SpeciesItem[]>(() => {
    try {
      // Clear legacy storage containing sample data
      localStorage.removeItem('wildecho_species_library_v1');
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) {
          return parsed;
        }
      }
    } catch (e) {
      console.warn('Failed to load species from storage:', e);
    }
    return DEFAULT_SPECIES;
  });
  const [loading, setLoading] = useState(false);

  // Sync to localStorage
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(species));
    } catch (e) {
      console.error('Failed to save species to storage:', e);
    }
  }, [species]);

  // Attempt to sync from backend API if available
  useEffect(() => {
    let mounted = true;
    api.species
      .list({ page_size: 50 })
      .then((res) => {
        if (!mounted || !res?.species || res.species.length === 0) return;
        setSpecies((prev) => {
          // Merge API species into local
          const existingIds = new Set(prev.map((s) => s.id));
          const newFromApi = res.species
            .filter((s: any) => !existingIds.has(s.id))
            .map((s: any) => ({
              id: s.id,
              common_name: s.common_name,
              scientific_name: s.scientific_name,
              taxonomy_family: s.taxonomy_family,
              emoji: s.common_name?.[0] || '🐦',
              color: 'peafowl',
              call_types: s.call_types || [],
              count: s.reference_count || 0,
            }));
          return [...prev, ...newFromApi];
        });
      })
      .catch(() => {
        // Backend not running, use local state seamlessly
      });

    return () => {
      mounted = false;
    };
  }, []);

  const addSpecies = async (item: Omit<SpeciesItem, 'id'>): Promise<SpeciesItem> => {
    const newId = Date.now();
    const newSpecies: SpeciesItem = {
      ...item,
      id: newId,
      call_types: item.call_types || [{ id: Date.now() + 1, name: 'General Call' }],
      count: item.count || 0,
    };

    // Try backend
    try {
      const apiResult = await api.species.create(
        {
          common_name: item.common_name,
          scientific_name: item.scientific_name || item.common_name,
          taxonomy_family: item.taxonomy_family || 'Wildlife',
        },
        1
      );
      if (apiResult?.id) {
        newSpecies.id = apiResult.id;
      }
    } catch {
      // Offline / fallback to local ID
    }

    setSpecies((prev) => [newSpecies, ...prev]);
    return newSpecies;
  };

  const updateSpecies = async (id: number, updates: Partial<SpeciesItem>): Promise<void> => {
    // Try backend
    try {
      await api.species.update(id, {
        common_name: updates.common_name,
        scientific_name: updates.scientific_name,
        taxonomy_family: updates.taxonomy_family,
      });
    } catch {
      // Offline fallback
    }

    setSpecies((prev) =>
      prev.map((item) => (item.id === id ? { ...item, ...updates } : item))
    );
  };

  const deleteSpecies = async (id: number): Promise<void> => {
    // Try backend
    try {
      await api.species.delete(id);
    } catch {
      // Offline fallback
    }

    setSpecies((prev) => prev.filter((item) => item.id !== id));
  };

  const addCallType = async (speciesId: number, name: string): Promise<void> => {
    const callTypeId = Date.now();
    try {
      await api.species.createCallType(speciesId, { call_type_name: name });
    } catch {
      // Offline fallback
    }

    setSpecies((prev) =>
      prev.map((s) => {
        if (s.id !== speciesId) return s;
        const currentTypes = s.call_types || [];
        return {
          ...s,
          call_types: [...currentTypes, { id: callTypeId, name }],
        };
      })
    );
  };

  const deleteCallType = async (speciesId: number, callTypeId: number): Promise<void> => {
    try {
      await api.species.deleteCallType(callTypeId);
    } catch {
      // Offline fallback
    }

    setSpecies((prev) =>
      prev.map((s) => {
        if (s.id !== speciesId) return s;
        return {
          ...s,
          call_types: (s.call_types || []).filter((ct) => ct.id !== callTypeId),
        };
      })
    );
  };

  const resetToDefaults = () => {
    setSpecies(DEFAULT_SPECIES);
    localStorage.removeItem(STORAGE_KEY);
  };

  const getSpeciesByName = (name?: string) => {
    if (!name) return undefined;
    const lower = name.toLowerCase().trim();
    return species.find((s) => s.common_name.toLowerCase().trim() === lower);
  };

  return (
    <SpeciesContext.Provider
      value={{
        species,
        loading,
        addSpecies,
        updateSpecies,
        deleteSpecies,
        addCallType,
        deleteCallType,
        resetToDefaults,
        getSpeciesByName,
      }}
    >
      {children}
    </SpeciesContext.Provider>
  );
}

export function useSpecies() {
  const context = useContext(SpeciesContext);
  if (!context) {
    throw new Error('useSpecies must be used within a SpeciesProvider');
  }
  return context;
}
