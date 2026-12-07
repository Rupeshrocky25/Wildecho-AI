import React, { createContext, useContext, useState, useEffect, useRef, useCallback } from 'react';
import { api } from '../services/api';

export interface BackgroundJob {
  job_id: string;
  recording_id: number;
  original_filename: string;
  duration_seconds?: number;
  job_type: string;
  status: 'pending' | 'queued' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled';
  current_stage?: string;
  progress_percent: number;
  completed_stages: number;
  total_stages: number;
  chunks_completed: number;
  events_detected: number;
  error_message?: string;
  is_running_locally?: boolean;
  started_at?: string;
  completed_at?: string;
  updated_at?: string;
}

interface AnalysisJobsContextType {
  jobs: BackgroundJob[];
  activeJobs: BackgroundJob[];
  primaryJob: BackgroundJob | null;
  uploading: boolean;
  uploadError: string;
  selectedFile: File | null;
  setSelectedFile: (file: File | null) => void;
  startUploadAnalysis: (micId: number, file: File) => Promise<void>;
  cancelJob: (jobId: string) => Promise<void>;
  pauseJob: (jobId: string) => Promise<void>;
  resumeJob: (jobId: string) => Promise<void>;
  refreshJobs: () => Promise<void>;
  // Persistent live microphone capture across dashboards
  liveCaptureActive: boolean;
  liveCaptureSeconds: number;
  liveCaptureError: string;
  startLiveCapture: (micId?: number) => Promise<void>;
  stopLiveCapture: () => void;
  // Subscribers notified when a job completes so dashboards auto-refresh
  lastCompletedJobId: string | null;
}

const AnalysisJobsContext = createContext<AnalysisJobsContextType | null>(null);

export function AnalysisJobsProvider({ children }: { children: React.ReactNode }) {
  const [jobs, setJobs] = useState<BackgroundJob[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [lastCompletedJobId, setLastCompletedJobId] = useState<string | null>(null);
  const prevStatusesRef = useRef<Record<string, string>>({});

  // Persistent live audio capture refs (live outside any single dashboard component!)
  const [liveCaptureActive, setLiveCaptureActive] = useState(false);
  const [liveCaptureSeconds, setLiveCaptureSeconds] = useState(0);
  const [liveCaptureError, setLiveCaptureError] = useState('');
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const refreshJobs = useCallback(async () => {
    try {
      const list = await api.recordings.listAllJobs(30);
      if (Array.isArray(list)) {
        setJobs(list);
        for (const j of list) {
          const prev = prevStatusesRef.current[j.job_id];
          if (j.status === 'completed' && prev && prev !== 'completed') {
            setLastCompletedJobId(j.job_id);
          }
          prevStatusesRef.current[j.job_id] = j.status;
        }
      }
    } catch {
      // Backend temporarily unreachable; keep last known state
    }
  }, []);

  // Continuously poll centralized backend jobs regardless of active dashboard
  useEffect(() => {
    refreshJobs();
    const interval = setInterval(refreshJobs, 1500);
    return () => clearInterval(interval);
  }, [refreshJobs]);

  const startUploadAnalysis = async (micId: number, file: File) => {
    setUploading(true);
    setUploadError('');
    try {
      await api.uploadRecording(micId, file);
      await refreshJobs();
    } catch (e: any) {
      setUploadError('Upload failed: ' + (e?.message || 'Check server connection'));
      throw e;
    } finally {
      setUploading(false);
    }
  };

  const cancelJob = async (jobId: string) => {
    await api.recordings.cancelJob(jobId);
    await refreshJobs();
  };

  const pauseJob = async (jobId: string) => {
    await api.recordings.pauseJob(jobId);
    await refreshJobs();
  };

  const resumeJob = async (jobId: string) => {
    await api.recordings.resumeJob(jobId);
    await refreshJobs();
  };

  const startLiveCapture = async (micId = 1) => {
    setLiveCaptureError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data.size) chunksRef.current.push(event.data);
      };

      recorder.onstop = () => {
        if (timerRef.current) {
          clearInterval(timerRef.current);
          timerRef.current = null;
        }
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' });
        streamRef.current?.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        setLiveCaptureActive(false);
        setLiveCaptureSeconds(0);
        if (blob.size > 0) {
          const capturedFile = new File(
            [blob],
            `wildecho-live-${Date.now()}.webm`,
            { type: blob.type }
          );
          setSelectedFile(capturedFile);
          // Immediately submit captured live audio to background job manager
          api.uploadRecording(micId, capturedFile).then(() => refreshJobs()).catch(console.error);
        }
      };

      recorder.start();
      setLiveCaptureActive(true);
      setLiveCaptureSeconds(0);
      timerRef.current = setInterval(() => {
        setLiveCaptureSeconds((s) => s + 1);
      }, 1000);
    } catch {
      setLiveCaptureError('Microphone access was unavailable. Check your browser permission and try again.');
    }
  };

  const stopLiveCapture = () => {
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop();
    } else {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      setLiveCaptureActive(false);
      setLiveCaptureSeconds(0);
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    }
  };

  const activeJobs = jobs.filter((j) =>
    ['pending', 'queued', 'running', 'paused'].includes(j.status)
  );
  const primaryJob = activeJobs[0] || jobs[0] || null;

  return (
    <AnalysisJobsContext.Provider
      value={{
        jobs,
        activeJobs,
        primaryJob,
        uploading,
        uploadError,
        selectedFile,
        setSelectedFile,
        startUploadAnalysis,
        cancelJob,
        pauseJob,
        resumeJob,
        refreshJobs,
        liveCaptureActive,
        liveCaptureSeconds,
        liveCaptureError,
        startLiveCapture,
        stopLiveCapture,
        lastCompletedJobId,
      }}
    >
      {children}
    </AnalysisJobsContext.Provider>
  );
}

export function useAnalysisJobs() {
  const ctx = useContext(AnalysisJobsContext);
  if (!ctx) {
    throw new Error('useAnalysisJobs must be used within AnalysisJobsProvider');
  }
  return ctx;
}
