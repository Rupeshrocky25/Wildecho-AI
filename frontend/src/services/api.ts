const API_BASE = import.meta.env.VITE_API_URL || '/api/v1';
const WS_BASE = import.meta.env.VITE_WS_URL || `${typeof window !== 'undefined' && window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${typeof window !== 'undefined' ? window.location.host : 'localhost:8000'}/api/v1/ws`;

class ApiError extends Error {
  constructor(public status: number, public data: any) {
    super(data?.detail || 'API Error');
    this.name = 'ApiError';
  }
}

function getAuthHeaders(): HeadersInit {
  const token = localStorage.getItem('access_token');
  return {
    'Content-Type': 'application/json',
    ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
  };
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE}${endpoint}`;
  const response = await fetch(url, {
    headers: {
      ...getAuthHeaders(),
      ...options.headers,
    },
    ...options,
  });

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(response.status, data);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}

export const api = {
  // Recordings
  recordings: {
    list: (params?: { microphone_id?: number; status?: string; page?: number; page_size?: number }) => {
      const search = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => v !== undefined && search.set(k, String(v)));
      }
      return request<{ recordings: any[]; total: number; page: number; page_size: number }>(`/recordings?${search}`);
    },
    get: (id: number) => request<any>(`/recordings/${id}`),
    getAudio: (id: number) => `${API_BASE}/recordings/${id}/audio`,
    getJobs: (id: number) => request<any[]>(`/recordings/${id}/jobs`),
    getJob: (jobId: string) => request<any>(`/recordings/jobs/${jobId}`),
    getJobStatus: (jobId: string) => request<any>(`/recordings/jobs/${jobId}/status`),
    listAllJobs: (limit = 30) => request<any[]>(`/recordings/jobs/all?limit=${limit}`),
    listActiveJobs: (limit = 30) => request<any[]>(`/recordings/jobs/active?limit=${limit}`),
    cancelJob: (jobId: string) => request<any>(`/recordings/jobs/${jobId}/cancel`, { method: 'POST' }),
    pauseJob: (jobId: string) => request<any>(`/recordings/jobs/${jobId}/pause`, { method: 'POST' }),
    resumeJob: (jobId: string) => request<any>(`/recordings/jobs/${jobId}/resume`, { method: 'POST' }),
    analyze: (id: number, resume = true) => request<any>(`/recordings/${id}/analyze?resume=${resume}`, { method: 'POST' }),
    delete: (id: number, deleteFile = true) => request<any>(`/recordings/${id}?delete_file=${deleteFile}`, { method: 'DELETE' }),
    getStats: () => request<any>(`/recordings/stats/summary`),
  },

  // Species
  species: {
    list: (params?: { status?: string; verification_status?: string; search?: string; page?: number; page_size?: number }) => {
      const search = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => v !== undefined && search.set(k, String(v)));
      }
      return request<{ species: any[]; total: number; page: number; page_size: number }>(`/species?${search}`);
    },
    get: (id: number) => request<any>(`/species/${id}`),
    create: (data: any, createdBy: number) => request<any>(`/species?created_by=${createdBy}`, { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/species/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
    delete: (id: number) => request<any>(`/species/${id}`, { method: 'DELETE' }),
    verify: (id: number, verifiedBy: number) => request<any>(`/species/${id}/verify?verified_by=${verifiedBy}`, { method: 'POST' }),
    reject: (id: number) => request<any>(`/species/${id}/reject`, { method: 'POST' }),
    getLibraryStats: () => request<any>(`/species/stats/library`),

    // Aliases
    addAlias: (speciesId: number, data: any) => request<any>(`/species/${speciesId}/aliases`, { method: 'POST', body: JSON.stringify(data) }),
    removeAlias: (aliasId: number) => request<any>(`/species/aliases/${aliasId}`, { method: 'DELETE' }),

    // Call Types
    listCallTypes: (speciesId: number) => request<any[]>(`/species/${speciesId}/call-types`),
    createCallType: (speciesId: number, data: any) => request<any>(`/species/${speciesId}/call-types`, { method: 'POST', body: JSON.stringify(data) }),
    getCallType: (id: number) => request<any>(`/species/call-types/${id}`),
    updateCallType: (id: number, data: any) => request<any>(`/species/call-types/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
    deleteCallType: (id: number) => request<any>(`/species/call-types/${id}`, { method: 'DELETE' }),

    // References
    listReferences: (params?: { species_id?: number; call_type_id?: number }) => {
      const search = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => v !== undefined && search.set(k, String(v)));
      }
      return request<any[]>(`/species/references?${search}`);
    },
    addReference: (data: any, addedBy: number) => request<any>(`/species/references?added_by=${addedBy}`, { method: 'POST', body: JSON.stringify(data) }),
    getReference: (id: number) => request<any>(`/species/references/${id}`),
    approveReference: (id: number, approvedBy: number) => request<any>(`/species/references/${id}/approve?approved_by=${approvedBy}`, { method: 'POST' }),
  },

  // Detections
  detections: {
    list: (params?: {
      species_id?: number;
      microphone_id?: number;
      zone_id?: number;
      start_time?: string;
      end_time?: string;
      min_confidence?: number;
      max_confidence?: number;
      status?: string;
      detection_method?: string;
      model_version?: string;
      page?: number;
      page_size?: number;
    }) => {
      const search = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => v !== undefined && search.set(k, String(v)));
      }
      return request<{ detections: any[]; total: number; page: number; page_size: number }>(`/detections?${search}`);
    },
    getRecent: (limit = 50, hours = 24) => request<any[]>(`/detections/recent?limit=${limit}&hours=${hours}`),
    get: (id: number) => request<any>(`/detections/${id}`),
    getByMicrophone: (micId: number, limit = 100) => request<any[]>(`/detections/microphone/${micId}?limit=${limit}`),
    getByZone: (zoneId: number, limit = 100) => request<any[]>(`/detections/zone/${zoneId}?limit=${limit}`),
    updateStatus: (id: number, status: string, reviewerId?: number, notes?: string) => {
      const search = new URLSearchParams();
      search.set('status', status);
      if (reviewerId) search.set('reviewer_id', String(reviewerId));
      if (notes) search.set('notes', notes);
      return request<any>(`/detections/${id}/status?${search}`, { method: 'PATCH' });
    },
    getStats: (hours = 24, zoneId?: number) => {
      const search = new URLSearchParams();
      search.set('hours', String(hours));
      if (zoneId) search.set('zone_id', String(zoneId));
      return request<any>(`/detections/stats/summary?${search}`);
    },
  },

  // Unknown Events
  unknownEvents: {
    list: (params?: {
      status?: string;
      microphone_id?: number;
      zone_id?: number;
      start_date?: string;
      end_date?: string;
      page?: number;
      page_size?: number;
    }) => {
      const search = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => v !== undefined && search.set(k, String(v)));
      }
      return request<{ events: any[]; total: number; page: number; page_size: number }>(`/unknown-events?${search}`);
    },
    get: (id: number) => request<any>(`/unknown-events/${id}`),
    submitIdentification: (eventId: number, identification: any, researcherId: number) =>
      request<any>(`/unknown-events/${eventId}/identify?researcher_id=${researcherId}`, {
        method: 'POST',
        body: JSON.stringify(identification),
      }),
    processIdentification: (eventId: number, payload: any, researcherId: number) =>
      request<any>(`/unknown-events/${eventId}/process?researcher_id=${researcherId}`, {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    getStats: () => request<any>(`/unknown-events/stats/summary`),
    getPendingCount: () => request<{ pending_count: number }>(`/unknown-events/pending/count`),
  },

  // Microphones
  microphones: {
    list: (params?: { zone_id?: number; device_id?: number; enabled_only?: boolean }) => {
      const search = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => v !== undefined && search.set(k, String(v)));
      }
      return request<any[]>(`/microphones?${search}`);
    },
    get: (id: number) => request<any>(`/microphones/${id}`),
    getByUuid: (uuid: string) => request<any>(`/microphones/uuid/${uuid}`),
    getStatus: (id: number) => request<any>(`/microphones/${id}/status`),
    create: (data: any) => request<any>(`/microphones`, { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/microphones/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
    heartbeat: (id: number, audioReceived = false) =>
      request<any>(`/microphones/${id}/heartbeat?audio_received=${audioReceived}`, { method: 'POST' }),
    getStats: () => request<any>(`/microphones/stats/summary`),

    // Devices
    devices: {
      list: () => request<any[]>(`/microphones/devices`),
      create: (data: any) => request<any>(`/microphones/devices`, { method: 'POST', body: JSON.stringify(data) }),
      get: (id: number) => request<any>(`/microphones/devices/${id}`),
      getByUuid: (uuid: string) => request<any>(`/microphones/devices/uuid/${uuid}`),
    },

    // Zones
    zones: {
      list: (activeOnly = true) => request<any[]>(`/microphones/zones?active_only=${activeOnly}`),
      create: (data: any) => request<any>(`/microphones/zones`, { method: 'POST', body: JSON.stringify(data) }),
      get: (id: number) => request<any>(`/microphones/zones/${id}`),
      getByUuid: (uuid: string) => request<any>(`/microphones/zones/uuid/${uuid}`),
    },
  },

  // Analysis
  analysis: {
    getRecordingSegments: (recordingId: number) => request<any[]>(`/analysis/recordings/${recordingId}/segments`),
    getSegment: (id: number) => request<any>(`/analysis/segments/${id}`),
    getSegmentAudio: (id: number) => `${API_BASE}/analysis/segments/${id}/audio`,
    getSegmentSpectrogram: (id: number) => request<any>(`/analysis/segments/${id}/spectrogram`),
    getSegmentWaveform: (id: number) => request<any>(`/analysis/segments/${id}/waveform`),
    analyzeSegment: (id: number) => request<any>(`/analysis/segments/${id}/analyze`, { method: 'POST' }),
    getRecordingPatterns: (recordingId: number) => request<any[]>(`/analysis/recordings/${recordingId}/patterns`),
    getRecordingChunks: (recordingId: number) => request<any[]>(`/analysis/recordings/${recordingId}/chunks`),
    getRecordingSilence: (recordingId: number) => request<any[]>(`/analysis/recordings/${recordingId}/silence`),
    getRecordingTimeline: (recordingId: number) => request<any>(`/analysis/recordings/${recordingId}/timeline`),
    getPattern: (id: number) => request<any>(`/analysis/patterns/${id}`),
    findSimilar: (segmentId: number, k = 10, threshold = 0.7) =>
      request<any[]>(`/analysis/segments/${segmentId}/similar?k=${k}&threshold=${threshold}`),
  },

  // Library
  library: {
    getStats: () => request<any>(`/library/stats`),
    approvePattern: (patternId: number, speciesId: number, verifiedBy: number, callTypeId?: number, notes?: string, createReference = true) => {
      const search = new URLSearchParams();
      search.set('species_id', String(speciesId));
      search.set('verified_by', String(verifiedBy));
      if (callTypeId) search.set('call_type_id', String(callTypeId));
      if (notes) search.set('notes', notes);
      search.set('create_reference', String(createReference));
      return request<any>(`/library/patterns/${patternId}/approve?${search}`, { method: 'POST' });
    },
    rejectPattern: (patternId: number, reason?: string) =>
      request<any>(`/library/patterns/${patternId}/reject?reason=${reason || ''}`, { method: 'POST' }),
    archivePattern: (patternId: number) =>
      request<any>(`/library/patterns/${patternId}/archive`, { method: 'POST' }),
    linkPattern: (patternId: number, speciesId: number, callTypeId?: number) => {
      const search = new URLSearchParams();
      search.set('species_id', String(speciesId));
      if (callTypeId) search.set('call_type_id', String(callTypeId));
      return request<any>(`/library/patterns/${patternId}/link?${search}`, { method: 'POST' });
    },
    searchSimilar: (segmentId: number, k = 10, threshold = 0.7) =>
      request<any[]>(`/library/segments/${segmentId}/similar?k=${k}&threshold=${threshold}`),
    getSpeciesFolders: (speciesId: number) =>
      request<any[]>(`/library/species/${speciesId}/folders`),
    listPatterns: (status?: string, activeDiscoveryOnly = false) => {
      const search = new URLSearchParams();
      if (status) search.set('status', status);
      if (activeDiscoveryOnly) search.set('active_discovery_only', 'true');
      return request<any[]>(`/library/patterns?${search}`);
    },
    renamePattern: (patternId: number, name: string) => {
      const search = new URLSearchParams();
      search.set('name', name);
      return request<any>(`/library/patterns/${patternId}/rename?${search}`, { method: 'PATCH' });
    },
    deletePattern: (patternId: number) =>
      request<any>(`/library/patterns/${patternId}`, { method: 'DELETE' }),
    identifyPattern: (
      patternId: number,
      params: {
        label: string;
        is_biological?: boolean;
        sound_category?: string;
        species_id?: number;
        scientific_name?: string;
        call_type_name?: string;
        notes?: string;
        verified_by?: number;
        identification_status?: 'confirmed' | 'provisional';
      }
    ) => {
      const search = new URLSearchParams();
      search.set('label', params.label);
      search.set('verified_by', String(params.verified_by ?? 1));
      if (params.is_biological !== undefined) search.set('is_biological', String(params.is_biological));
      if (params.sound_category) search.set('sound_category', params.sound_category);
      if (params.species_id) search.set('species_id', String(params.species_id));
      if (params.scientific_name) search.set('scientific_name', params.scientific_name);
      if (params.call_type_name) search.set('call_type_name', params.call_type_name);
      if (params.notes) search.set('notes', params.notes);
      if (params.identification_status) search.set('identification_status', params.identification_status);
      return request<any>(`/library/patterns/${patternId}/identify?${search}`, { method: 'POST' });
    },
    splitPattern: (patternId: number, segmentIds: number[], newName?: string) => {
      const search = new URLSearchParams();
      segmentIds.forEach(id => search.append('segment_ids', String(id)));
      if (newName) search.set('new_name', newName);
      return request<any>(`/library/patterns/${patternId}/split?${search}`, { method: 'POST' });
    },
    mergePatterns: (patternIds: number[], mergedName?: string) => {
      const search = new URLSearchParams();
      patternIds.forEach(id => search.append('pattern_ids', String(id)));
      if (mergedName) search.set('merged_name', mergedName);
      return request<any>(`/library/patterns/merge?${search}`, { method: 'POST' });
    },
    searchSimilarPattern: (patternId: number, k = 10, threshold = 0.65) =>
      request<any[]>(`/library/patterns/${patternId}/similar?k=${k}&threshold=${threshold}`),
    reviewLabel: (patternId: number, review: {
      clip_id: number;
      reviewer_id: number;
      action: 'confirm' | 'correct';
      corrected_label?: string;
      reason?: 'listened' | 'incorrect_label' | 'uncertain';
    }) => request<any>(`/library/patterns/${patternId}/label-reviews`, {
      method: 'POST',
      body: JSON.stringify(review),
    }),
    confirmMatch: (patternId: number, speciesId?: number, callTypeId?: number, notes?: string) => {
      const search = new URLSearchParams();
      if (speciesId) search.set('species_id', String(speciesId));
      if (callTypeId) search.set('call_type_id', String(callTypeId));
      if (notes) search.set('notes', notes);
      return request<any>(`/library/patterns/${patternId}/confirm-match?${search}`, { method: 'POST' });
    },
    rejectMatch: (patternId: number, reason?: string) => {
      const search = new URLSearchParams();
      if (reason) search.set('reason', reason);
      return request<any>(`/library/patterns/${patternId}/reject-match?${search}`, { method: 'POST' });
    },
  },

  // Models
  models: {
    list: (params?: { status?: string; model_name?: string }) => {
      const search = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => v !== undefined && search.set(k, String(v)));
      }
      return request<any[]>(`/models?${search}`);
    },
    getProduction: () => request<any>(`/models/production`),
    get: (id: number) => request<any>(`/models/${id}`),
    deploy: (id: number) => request<any>(`/models/${id}/deploy`, { method: 'POST' }),
    rollback: (id: number) => request<any>(`/models/${id}/rollback`, { method: 'POST' }),
    getEvaluations: (versionId: number) => request<any[]>(`/models/${versionId}/evaluations`),
    getStats: () => request<any>(`/models/stats/summary`),

    // Datasets
    datasets: {
      list: (activeOnly = false) => request<any[]>(`/models/datasets?active_only=${activeOnly}`),
      create: (data: any, createdBy: number) => request<any>(`/models/datasets?created_by=${createdBy}`, { method: 'POST', body: JSON.stringify(data) }),
      get: (id: number) => request<any>(`/models/datasets/${id}`),
      approve: (id: number, approvedBy: number) => request<any>(`/models/datasets/${id}/approve?approved_by=${approvedBy}`, { method: 'POST' }),
    },

    // Training Jobs
    trainingJobs: {
      list: (status?: string) => {
        const search = new URLSearchParams();
        if (status) search.set('status', status);
        return request<any[]>(`/models/training-jobs?${search}`);
      },
      create: (data: any, createdBy: number) => request<any>(`/models/training-jobs?created_by=${createdBy}`, { method: 'POST', body: JSON.stringify(data) }),
      get: (id: number) => request<any>(`/models/training-jobs/${id}`),
    },
  },

  // Upload helper
  uploadRecording: async (microphoneId: number, file: File, metadata?: any) => {
    const formData = new FormData();
    formData.append('microphone_id', String(microphoneId));
    formData.append('file', file);
    if (metadata) {
      formData.append('metadata', JSON.stringify(metadata));
    }

    const token = localStorage.getItem('access_token');
    const response = await fetch(`${API_BASE}/recordings/upload`, {
      method: 'POST',
      headers: {
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
      },
      body: formData,
    });

    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new ApiError(response.status, data);
    }

    return response.json();
  },

  // Auth
  auth: {
    login: async (username: string, password: string) => {
      const formData = new FormData();
      formData.append('username', username);
      formData.append('password', password);
      const response = await fetch(`${API_BASE}/auth/login`, {
        method: 'POST',
        body: formData,
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new ApiError(response.status, data);
      }
      return response.json();
    },
    register: async (data: { email: string; username: string; password: string; full_name?: string }) => {
      return request<any>('/auth/register', { method: 'POST', body: JSON.stringify(data) });
    },
    refresh: async (refreshToken: string) => {
      return request<any>('/auth/refresh', { method: 'POST', body: JSON.stringify({ refresh_token: refreshToken }) });
    },
    me: async () => request<any>('/auth/me'),
    logout: async () => request<any>('/auth/logout', { method: 'POST' }),
  },
};

// WebSocket connection manager
export class WebSocketClient {
  private ws: WebSocket | null = null;
  private connectionId: string | null = null;
  private handlers: Map<string, (data: any) => void> = new Map();
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 10;
  private reconnectDelay = 1000;

  constructor(private clientType = 'dashboard') {}

  connect(token?: string): Promise<void> {
    return new Promise((resolve, reject) => {
      const url = `${WS_BASE}/connect?token=${token || ''}&client_type=${this.clientType}`;
      this.ws = new WebSocket(url);

      this.ws.onopen = () => {
        console.log('WebSocket connected');
        this.reconnectAttempts = 0;
        resolve();
      };

      this.ws.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data);
          this.handleMessage(message);
        } catch (e) {
          console.error('Failed to parse WebSocket message:', e);
        }
      };

      this.ws.onclose = () => {
        console.log('WebSocket disconnected');
        this.attemptReconnect(token);
      };

      this.ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        if (this.reconnectAttempts === 0) {
          reject(error);
        }
      };
    });
  }

  private handleMessage(message: any) {
    const type = message.type;

    if (type === 'welcome') {
      this.connectionId = message.connection_id;
    }

    const handler = this.handlers.get(type);
    if (handler) {
      handler(message.payload || message);
    }

    // Also call wildcard handler
    const wildcardHandler = this.handlers.get('*');
    if (wildcardHandler) {
      wildcardHandler(message);
    }
  }

  private async attemptReconnect(token?: string) {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.error('Max reconnection attempts reached');
      return;
    }

    this.reconnectAttempts++;
    const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1);
    console.log(`Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts})`);

    await new Promise(resolve => setTimeout(resolve, delay));
    this.connect(token).catch(() => {});
  }

  subscribe(channels: string[]) {
    this.send({ type: 'subscribe', channels });
  }

  unsubscribe(channels: string[]) {
    this.send({ type: 'unsubscribe', channels });
  }

  on(type: string, handler: (data: any) => void) {
    this.handlers.set(type, handler);
  }

  off(type: string) {
    this.handlers.delete(type);
  }

  send(message: any) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(message));
    }
  }

  disconnect() {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }

  get connected() {
    return this.ws?.readyState === WebSocket.OPEN;
  }
}

// Global WebSocket instance
export const wsClient = new WebSocketClient();

export { ApiError };
