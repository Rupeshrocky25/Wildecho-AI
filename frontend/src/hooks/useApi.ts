import { useState, useEffect, useCallback } from 'react';
import { api, WebSocketClient, type ApiError } from '../services/api';

// Generic hook for API calls
export function useApiCall<T>(apiCall: () => Promise<T>, deps: any[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiError | null>(null);

  const execute = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await apiCall();
      setData(result);
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setLoading(false);
    }
  }, deps);

  useEffect(() => {
    execute();
  }, [execute]);

  return { data, loading, error, refetch: execute };
}

// Recordings hooks
export function useRecordings(params?: { microphone_id?: number; status?: string; page?: number; page_size?: number }) {
  return useApiCall(() => api.recordings.list(params), [params?.microphone_id, params?.status, params?.page, params?.page_size]);
}

export function useRecording(id: number | null) {
  return useApiCall(() => id ? api.recordings.get(id) : Promise.resolve(null), [id]);
}

export function useRecordingJobs(recordingId: number | null) {
  return useApiCall(() => recordingId ? api.recordings.getJobs(recordingId) : Promise.resolve([]), [recordingId]);
}

export function useRecordingJobStatus(jobId: string | null) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (!jobId) {
      setData(null);
      setError(null);
      return;
    }

    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const poll = async () => {
      if (cancelled) return;
      setLoading(true);
      try {
        const status = await api.recordings.getJobStatus(jobId);
        if (cancelled) return;
        setData(status);
        setError(null);
        if (status.status === 'completed' || status.status === 'failed' || status.status === 'cancelled') {
          setLoading(false);
          return;
        }
      } catch (e) {
        if (!cancelled) setError(e as ApiError);
      } finally {
        if (!cancelled) setLoading(false);
      }

      if (!cancelled) {
        timer = setTimeout(poll, 1500);
      }
    };

    poll();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [jobId]);

  return { data, loading, error };
}

// Species hooks
export function useSpeciesList(params?: { status?: string; verification_status?: string; search?: string; page?: number; page_size?: number }) {
  return useApiCall(() => api.species.list(params), [params?.status, params?.verification_status, params?.search, params?.page, params?.page_size]);
}

export function useSpecies(id: number | null) {
  return useApiCall(() => id ? api.species.get(id) : Promise.resolve(null), [id]);
}

export function useLibraryStats() {
  return useApiCall(() => api.species.getLibraryStats(), []);
}

export function useCallTypes(speciesId: number | null) {
  return useApiCall(() => speciesId ? api.species.listCallTypes(speciesId) : Promise.resolve([]), [speciesId]);
}

export function useReferences(params?: { species_id?: number; call_type_id?: number }) {
  return useApiCall(() => api.species.listReferences(params), [params?.species_id, params?.call_type_id]);
}

// Detections hooks
export function useDetections(params?: any) {
  return useApiCall(() => api.detections.list(params), [
    params?.species_id, params?.microphone_id, params?.zone_id,
    params?.start_time, params?.end_time, params?.status,
    params?.page, params?.page_size
  ]);
}

export function useRecentDetections(limit = 50, hours = 24) {
  return useApiCall(() => api.detections.getRecent(limit, hours), [limit, hours]);
}

export function useDetectionsByMicrophone(micId: number | null, limit = 100) {
  return useApiCall(() => micId ? api.detections.getByMicrophone(micId, limit) : Promise.resolve([]), [micId, limit]);
}

export function useDetectionsByZone(zoneId: number | null, limit = 100) {
  return useApiCall(() => zoneId ? api.detections.getByZone(zoneId, limit) : Promise.resolve([]), [zoneId, limit]);
}

export function useDetectionStats(hours = 24, zoneId?: number) {
  return useApiCall(() => api.detections.getStats(hours, zoneId), [hours, zoneId]);
}

// Unknown Events hooks
export function useUnknownEvents(params?: any) {
  return useApiCall(() => api.unknownEvents.list(params), [
    params?.status, params?.microphone_id, params?.zone_id,
    params?.page, params?.page_size
  ]);
}

export function useUnknownEvent(id: number | null) {
  return useApiCall(() => id ? api.unknownEvents.get(id) : Promise.resolve(null), [id]);
}

export function useUnknownEventStats() {
  return useApiCall(() => api.unknownEvents.getStats(), []);
}

export function usePendingUnknownCount() {
  return useApiCall(() => api.unknownEvents.getPendingCount(), []);
}

// Microphones hooks
export function useMicrophones(params?: { zone_id?: number; device_id?: number; enabled_only?: boolean }) {
  return useApiCall(() => api.microphones.list(params), [params?.zone_id, params?.device_id, params?.enabled_only]);
}

export function useMicrophone(id: number | null) {
  return useApiCall(() => id ? api.microphones.get(id) : Promise.resolve(null), [id]);
}

export function useMicrophoneStatus(id: number | null) {
  return useApiCall(() => id ? api.microphones.getStatus(id) : Promise.resolve(null), [id]);
}

export function useMicrophoneStats() {
  return useApiCall(() => api.microphones.getStats(), []);
}

export function useDevices() {
  return useApiCall(() => api.microphones.devices.list(), []);
}

export function useZones(activeOnly = true) {
  return useApiCall(() => api.microphones.zones.list(activeOnly), [activeOnly]);
}

// Analysis hooks
export function useRecordingSegments(recordingId: number | null) {
  return useApiCall(() => recordingId ? api.analysis.getRecordingSegments(recordingId) : Promise.resolve([]), [recordingId]);
}

export function useAudioSegment(id: number | null) {
  return useApiCall(() => id ? api.analysis.getSegment(id) : Promise.resolve(null), [id]);
}

export function useSegmentSpectrogram(id: number | null) {
  return useApiCall(() => id ? api.analysis.getSegmentSpectrogram(id) : Promise.resolve(null), [id]);
}

export function useSegmentWaveform(id: number | null) {
  return useApiCall(() => id ? api.analysis.getSegmentWaveform(id) : Promise.resolve(null), [id]);
}

export function useRecordingPatterns(recordingId: number | null) {
  return useApiCall(() => recordingId ? api.analysis.getRecordingPatterns(recordingId) : Promise.resolve([]), [recordingId]);
}

export function usePattern(id: number | null) {
  return useApiCall(() => id ? api.analysis.getPattern(id) : Promise.resolve(null), [id]);
}

export function useSimilarSounds(segmentId: number | null, k = 10, threshold = 0.7) {
  return useApiCall(() => segmentId ? api.analysis.findSimilar(segmentId, k, threshold) : Promise.resolve([]), [segmentId, k, threshold]);
}

// Library hooks
export function useLibraryStatsSummary() {
  return useApiCall(() => api.library.getStats(), []);
}

export function useLibraryPatterns(status?: string) {
  return useApiCall(() => api.library.listPatterns(status), [status]);
}

// Models hooks
export function useModelVersions(params?: { status?: string; model_name?: string }) {
  return useApiCall(() => api.models.list(params), [params?.status, params?.model_name]);
}

export function useProductionModel() {
  return useApiCall(() => api.models.getProduction(), []);
}

export function useModelStats() {
  return useApiCall(() => api.models.getStats(), []);
}

export function useDatasets(activeOnly = false) {
  return useApiCall(() => api.models.datasets.list(activeOnly), [activeOnly]);
}

export function useTrainingJobs(status?: string) {
  return useApiCall(() => api.models.trainingJobs.list(status), [status]);
}

// Patterns hooks
export function usePatterns(status?: string, activeDiscoveryOnly = false) {
  return useApiCall(
    () => api.library.listPatterns(status, activeDiscoveryOnly),
    [status, activeDiscoveryOnly]
  );
}

// WebSocket hook
export function useWebSocket(clientType = 'dashboard') {
  const [wsClient, setWsClient] = useState<WebSocketClient | null>(null);
  const [connected, setConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<any>(null);

  useEffect(() => {
    const client = new WebSocketClient(clientType);
    setWsClient(client);

    client.on('welcome', () => setConnected(true));
    client.on('*', (msg) => setLastMessage(msg));

    client.connect().catch(console.error);

    return () => {
      client.disconnect();
      setConnected(false);
    };
  }, [clientType]);

  const subscribe = useCallback((channels: string[]) => {
    wsClient?.subscribe(channels);
  }, [wsClient]);

  const unsubscribe = useCallback((channels: string[]) => {
    wsClient?.unsubscribe(channels);
  }, [wsClient]);

  const on = useCallback((type: string, handler: (data: any) => void) => {
    wsClient?.on(type, handler);
  }, [wsClient]);

  const off = useCallback((type: string) => {
    wsClient?.off(type);
  }, [wsClient]);

  return { connected, lastMessage, subscribe, unsubscribe, on, off };
}