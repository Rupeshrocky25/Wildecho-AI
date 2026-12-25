import React, { useState, useEffect, useCallback, useRef, useContext, createContext } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity, AlertTriangle, ArrowRight, AudioLines, BarChart3, BookOpen, BrainCircuit, Bird,
  Check, CheckCircle2, ChevronRight, CircleHelp, CircleDot, Clock3, CloudUpload,
  Headphones, Leaf, List, Mic, Pause, PawPrint, Play, Radio, Settings2, Target, Volume2, X,
  Upload, RefreshCw, Trash2, Edit, Eye, Search, Filter, MoreHorizontal, Wifi, WifiOff,
  Lock, User, Mail, Unlock, Sliders, Plus, Folder, FolderOpen, FileAudio,
} from 'lucide-react';
import { api, wsClient } from './services/api';
import { 
  useRecordings, useRecordingJobStatus, useSpeciesList, useLibraryStats, 
  useMicrophones, useMicrophoneStats, useRecentDetections, useUnknownEvents, 
  usePendingUnknownCount, useDetections, useWebSocket, usePatterns 
} from './hooks/useApi';
import { SpeciesProvider, useSpecies, SpeciesItem } from './contexts/SpeciesContext';
import { AnalysisJobsProvider, useAnalysisJobs } from './contexts/AnalysisJobsContext';
import { SpeciesLibraryModal } from './components/SpeciesLibraryModal';
import { PatternInspectorModal } from './components/PatternInspectorModal';
import './styles.css';

const MAX_UPLOAD_SIZE_MB = 10240;

// Auth Context
interface AuthContextType {
  user: { username: string; email: string; full_name?: string } | null;
  login: (username: string, password: string) => Promise<void>;
  register: (data: { email: string; username: string; password: string; full_name?: string }) => Promise<void>;
  logout: () => void;
  loading: boolean;
}

const AuthContext = createContext<AuthContextType | null>(null);

function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<{ username: string; email: string; full_name?: string } | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (token) {
      api.auth.me().then(u => setUser(u)).catch(() => localStorage.removeItem('access_token')).finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, []);

  const login = async (username: string, password: string) => {
    const res = await api.auth.login(username, password);
    localStorage.setItem('access_token', res.access_token);
    localStorage.setItem('refresh_token', res.refresh_token);
    const me = await api.auth.me();
    setUser(me);
  };

  const register = async (data: { email: string; username: string; password: string; full_name?: string }) => {
    await api.auth.register(data);
    await login(data.username, data.password);
  };

  const logout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, login, register, logout, loading }}>
      {children}
    </AuthContext.Provider>
  );
}

function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within AuthProvider');
  return context;
}

function LoginPage({ onLogin }: { onLogin: () => void }) {
  const [isLogin, setIsLogin] = useState(true);
  const [form, setForm] = useState({ username: '', password: '', email: '', full_name: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { login, register } = useAuth();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (isLogin) {
        await login(form.username, form.password);
      } else {
        await register(form);
      }
      onLogin();
    } catch (e: any) {
      setError(e.data?.detail || 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-header">
          <div className="brand-mark"><Leaf size={45} strokeWidth={1.7}/><span className="mark-dot"/></div>
          <h1>WildEcho AI</h1>
          <p>{isLogin ? 'Sign in to continue' : 'Create your account'}</p>
        </div>
        {error && <div className="login-error">{error}</div>}
        <form onSubmit={handleSubmit}>
          {!isLogin && (
            <>
              <div className="form-group">
                <label>Email</label>
                <input type="email" value={form.email} onChange={e => setForm({...form, email: e.target.value})} required />
              </div>
              <div className="form-group">
                <label>Full Name</label>
                <input type="text" value={form.full_name} onChange={e => setForm({...form, full_name: e.target.value})} />
              </div>
            </>
          )}
          <div className="form-group">
            <label>Username</label>
            <input type="text" value={form.username} onChange={e => setForm({...form, username: e.target.value})} required />
          </div>
          <div className="form-group">
            <label>Password</label>
            <input type="password" value={form.password} onChange={e => setForm({...form, password: e.target.value})} required />
          </div>
          <button type="submit" disabled={loading} className="login-btn">
            {loading ? 'Please wait...' : (isLogin ? 'Sign In' : 'Create Account')}
          </button>
        </form>
        <button className="toggle-mode" onClick={() => { setIsLogin(!isLogin); setForm({ username: '', password: '', email: '', full_name: '' }); setError(''); }}>
          {isLogin ? "Don't have an account? Sign up" : 'Already have an account? Sign in'}
        </button>
      </div>
    </div>
  );
}

function Spectrogram({ audioData = null }: { audioData?: any }) {
  const canvas = useRef<HTMLCanvasElement | null>(null);
  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const ctx = el.getContext('2d');
    if (!ctx) return;

    const w = (el.width = el.clientWidth * devicePixelRatio);
    const h = (el.height = el.clientHeight * devicePixelRatio);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.scale(devicePixelRatio, devicePixelRatio);
    const cw = el.clientWidth;
    const ch = el.clientHeight;
    ctx.fillStyle = '#07142a';
    ctx.fillRect(0, 0, cw, ch);

    if (audioData && audioData.data && audioData.data.length > 0) {
      const data = audioData.data;
      const rows = data.length;
      const cols = data[0]?.length || 1;
      for (let x = 0; x < cols; x++) {
        const xx = (x * cw) / cols;
        for (let y = 0; y < rows; y++) {
          const v = data[y][x] || 0;
          if (v < 0.05) continue;
          const hue = v < 0.34 ? 240 - v * 110 : v < 0.57 ? 203 - v * 230 : v < 0.76 ? 45 : 15;
          ctx.fillStyle = `hsla(${hue}, 100%, ${34 + v * 29}%, ${0.28 + v * 0.65})`;
          ctx.fillRect(xx, (y * ch) / rows, cw / cols + 1, ch / rows + 1);
        }
      }
    } else {
      // Honest empty state — no simulated/sample signal
      ctx.strokeStyle = 'rgba(55, 156, 166, 0.14)';
      ctx.lineWidth = 1;
      for (let i = 1; i <= 4; i++) {
        const y = (ch / 5) * i;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(cw, y);
        ctx.stroke();
      }
      ctx.fillStyle = 'rgba(143, 163, 176, 0.75)';
      ctx.font = '12px system-ui, -apple-system, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('No audio signal yet — waiting for live stream or detected audio', cw / 2, ch / 2);
    }
  }, [audioData]);

  return <canvas ref={canvas} className="spectrogram-canvas" aria-label="Audio spectrogram" />;
}

function Waveform({ muted = false, audioData = null }: { muted?: boolean; audioData?: any }) {
  if (audioData && audioData.amplitude && audioData.amplitude.length > 0) {
    return (
      <div className={`waveform${muted ? ' muted' : ''}`} aria-label="Audio waveform">
        {audioData.amplitude.map((h: number, i: number) => (
          <i key={i} style={{ ['--i' as any]: i, ['--h' as any]: `${Math.max(2, h * 100)}px` }} />
        ))}
      </div>
    );
  }
  return (
    <div className={`waveform${muted ? ' muted' : ''}`} aria-label="No waveform data">
      {Array.from({ length: 24 }, (_, i) => (
        <i key={i} style={{ ['--i' as any]: i, ['--h' as any]: '3px', opacity: 0.35 }} />
      ))}
    </div>
  );
}

function ForestArt() {
  return <svg className="forest-art" viewBox="0 0 270 630" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <defs>
      <linearGradient id="sky" x2="0" y2="1"><stop stopColor="#91b1b0"/><stop offset=".42" stopColor="#344e54"/><stop offset="1" stopColor="#081920"/></linearGradient>
      <linearGradient id="mount" x2="0" y2="1"><stop stopColor="#527279"/><stop offset="1" stopColor="#102c31"/></linearGradient>
      <linearGradient id="pine" x2="0" y2="1"><stop stopColor="#234e48"/><stop offset="1" stopColor="#031a18"/></linearGradient>
    </defs>
    <rect width="270" height="630" fill="url(#sky)"/>
    <path d="M0 225L67 139l34 47 37-69 58 102 29-52 45 63v146H0Z" fill="url(#mount)" opacity=".86"/>
    <path d="M0 317l74-121 47 75 50-106 99 148v158H0Z" fill="#1b3a3c"/>
    <path d="M0 388l50-97 32 59 38-101 49 90 42-117 59 148v175H0Z" fill="#112c2a"/>
    {Array.from({ length: 17 }, (_, i) => {
      const x = ((i * 73 + 18) % 310) - 20; const y = 350 + (i % 6) * 34; const h = 140 + (i % 4) * 56;
      return <g key={i} opacity={.55 + (i % 4) * .1}>
        <path d={`M${x} ${y + h}L${x + 25} ${y}L${x + 51} ${y + h}Z`} fill="url(#pine)"/>
        <path d={`M${x + 8} ${y + h * .61}L${x + 25} ${y + h * .23}L${x + 44} ${y + h * .61}Z`} fill="#24513f"/>
        <path d={`M${x + 23} ${y + h * .48}v${h * .52}`} stroke="#152d25" strokeWidth="5"/>
      </g>;
    })}
    <g fill="#050c12"><path d="M47 137c-10-13-21-19-35-19 8-1 16 3 22 9-7-12-16-19-27-21 15 2 28 11 37 25 3-9 10-15 20-18-7 6-10 13-11 23 8-5 16-6 24-4-12 1-19 6-25 14Z"/><path d="M72 140l-8 15 9-4 6-11Z"/></g>
  </svg>;
}

function Sidebar({ active, setActive }: { active: string; setActive: (s: string) => void }) {
  const { activeJobs, liveCaptureActive, liveCaptureSeconds } = useAnalysisJobs();
  const runningJob = activeJobs.find((j) => j.status === 'running' || j.status === 'queued' || j.status === 'pending');

  return <aside className="sidebar">
    <div className="brand"><div className="brand-mark"><Leaf size={45} strokeWidth={1.7}/><span className="mark-dot"/></div>
      <strong>WildEcho AI</strong><span>Wildlife Acoustic<br/>Intelligence</span></div>
    <nav className="side-nav" aria-label="Main navigation">
      <button className={active === 'Live Analysis' ? 'nav-item selected' : 'nav-item'} onClick={() => setActive('Live Analysis')}><AudioLines/><span><b>Live Analysis</b><small>Monitor Wildlife</small></span></button>
      <button className={active === 'Setup' ? 'nav-item selected' : 'nav-item'} onClick={() => setActive('Setup')}><Settings2/><span><b>Setup</b><small>Analyse & Learn</small></span></button>
    </nav>
    <div className="side-forest"><ForestArt/><div className="forest-shade"/></div>
    <button
      type="button"
      className="side-foot"
      onClick={() => setActive('Setup')}
      style={{ background: 'transparent', border: 0, width: '100%', cursor: 'pointer', textAlign: 'left' }}
      title="View background analysis status"
    >
      <span className="live-dot"/>
      {runningJob
        ? `Analyzing ${Math.round(runningJob.progress_percent || 0)}%`
        : liveCaptureActive
          ? `Live capture ${liveCaptureSeconds}s`
          : 'Ecosystem monitoring'}
      <span>●</span>
    </button>
  </aside>;
}

function SetupDashboard({ setPlaying, playing, onOpenSpeciesModal }: { setPlaying: (s: string | null) => void; playing: string | null; onOpenSpeciesModal: () => void }) {
  const { species, refreshSpecies } = useSpecies();
  const {
    activeJobs,
    primaryJob,
    uploading,
    uploadError,
    selectedFile: file,
    setSelectedFile: setFile,
    startUploadAnalysis,
    cancelJob,
    pauseJob,
    resumeJob,
    liveCaptureActive,
    liveCaptureSeconds,
    liveCaptureError,
    startLiveCapture,
    stopLiveCapture,
    lastCompletedJobId,
  } = useAnalysisJobs();

  const [mode, setMode] = useState<'upload' | 'live'>(liveCaptureActive ? 'live' : 'upload');
  const [speciesOffset, setSpeciesOffset] = useState(0);
  const [analysisError, setAnalysisError] = useState('');
  const [selectedMicId, setSelectedMicId] = useState<number | null>(null);
  const [inspectPatternId, setInspectPatternId] = useState<number | null>(null);
  const [inspectMode, setInspectMode] = useState<'inspect' | 'identify'>('inspect');
  const [dismissedJobId, setDismissedJobId] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const { data: recordings, loading: recordingsLoading, refetch: refetchRecordings } = useRecordings({ status: 'completed' });
  const { data: patterns, refetch: refetchPatterns } = usePatterns(undefined, true);
  const { data: libraryStats } = useLibraryStats();
  const { data: mics } = useMicrophones({ enabled_only: true });
  const { data: speciesList } = useSpeciesList({ verification_status: 'expert_verified', page_size: 20 });
  const [playingPatternId, setPlayingPatternId] = useState<number | null>(null);
  const audioPlayerRef = useRef<HTMLAudioElement | null>(null);

  // Sync view mode with persistent live capture state
  useEffect(() => {
    if (liveCaptureActive) {
      setMode('live');
    } else if (mode === 'live') {
      setMode('upload');
    }
  }, [liveCaptureActive]);

  // Auto-refresh recordings & patterns when any background job finishes
  useEffect(() => {
    if (lastCompletedJobId) {
      refetchRecordings();
      refetchPatterns();
    }
  }, [lastCompletedJobId, refetchRecordings, refetchPatterns]);

  // Derive progress and status strictly from centralized backend job state
  const activeOrRecentJob = primaryJob;
  const progress = activeOrRecentJob ? Math.round(activeOrRecentJob.progress_percent || 0) : 0;
  const currentError = analysisError || uploadError || (activeOrRecentJob?.status === 'failed' ? activeOrRecentJob.error_message || 'Audio analysis failed.' : '');
  const completed = !uploading && activeOrRecentJob?.status === 'completed' && progress >= 100;
  const isJobRunning = uploading || (activeOrRecentJob && ['pending', 'queued', 'running'].includes(activeOrRecentJob.status));
  const isJobPaused = activeOrRecentJob?.status === 'paused';
  const showCompletedInline = completed && !!activeOrRecentJob?.job_id && activeOrRecentJob.job_id !== dismissedJobId;

  // Automatically reset drop-zone back to normal upload state after completion
  useEffect(() => {
    if (!showCompletedInline || !activeOrRecentJob?.job_id) return;
    const completedId = activeOrRecentJob.job_id;
    const timer = setTimeout(() => {
      setDismissedJobId(completedId);
      setFile(null);
    }, 4000);
    return () => clearTimeout(timer);
  }, [showCompletedInline, activeOrRecentJob?.job_id, setFile]);

  const togglePlayPattern = (pattern: any) => {
    if (!pattern.representative_segment_id) return;
    if (playingPatternId === pattern.id) {
      if (audioPlayerRef.current) {
        audioPlayerRef.current.pause();
      }
      setPlayingPatternId(null);
    } else {
      if (audioPlayerRef.current) {
        audioPlayerRef.current.pause();
      }
      const audioUrl = `/api/v1/analysis/segments/${pattern.representative_segment_id}/audio`;
      const player = new Audio(audioUrl);
      player.onended = () => setPlayingPatternId(null);
      player.onerror = () => setPlayingPatternId(null);
      player.play().catch(console.error);
      audioPlayerRef.current = player;
      setPlayingPatternId(pattern.id);
    }
  };

  useEffect(() => {
    return () => {
      if (audioPlayerRef.current) {
        audioPlayerRef.current.pause();
      }
    };
  }, []);

  useEffect(() => {
    if (mics && mics.length > 0 && !selectedMicId) {
      setSelectedMicId(mics[0].id);
    }
  }, [mics, selectedMicId]);

  const handleFile = (fileList: FileList | null) => {
    const next = fileList?.[0];
    if (next) {
      if (next.size > MAX_UPLOAD_SIZE_MB * 1024 * 1024) {
        setAnalysisError(`File too large. Max size: ${MAX_UPLOAD_SIZE_MB}MB`);
        return;
      }
      if (activeOrRecentJob?.job_id && completed) {
        setDismissedJobId(activeOrRecentJob.job_id);
      }
      setFile(next);
      setMode('upload');
      setAnalysisError('');
    }
  };

  const handleUpload = async () => {
    if (!file) {
      inputRef.current?.click();
      return;
    }
    const micId = selectedMicId || mics?.[0]?.id || 1;
    setAnalysisError('');
    setDismissedJobId(null);
    try {
      await startUploadAnalysis(micId, file);
    } catch (e: any) {
      setAnalysisError('Upload failed: ' + (e?.message || 'Check server connection'));
    }
  };

  const handleResumeAnalysis = async () => {
    if (!activeOrRecentJob) return;
    setAnalysisError('');
    try {
      await resumeJob(activeOrRecentJob.job_id);
    } catch (e: any) {
      setAnalysisError('Resume failed: ' + (e?.message || 'Unable to resume analysis'));
    }
  };

  const handleLiveAudio = async () => {
    if (liveCaptureActive) {
      stopLiveCapture();
      return;
    }
    const micId = selectedMicId || mics?.[0]?.id || 1;
    await startLiveCapture(micId);
  };

  const visibleSpecies = species.slice(speciesOffset, speciesOffset + 6);
  const liveError = liveCaptureError;

  return <>
    <header className="setup-header"><div className="setup-heading"><div className="setup-heading-icon"><AudioLines size={39}/></div><div><h1>Setup & Training</h1><p>Upload recordings, discover species and build the sound library</p></div></div><AudioLines className="setup-header-wave" size={45}/><div className="header-swoosh"/></header>
    <div className="setup-content">
      <section className="setup-workspace">
        <div className="mode-switch" role="tablist" aria-label="Audio input mode">
          <button className={mode === 'upload' ? 'mode-button selected' : 'mode-button'} onClick={() => { setMode('upload'); }}><CloudUpload size={24}/>{file ? 'Upload Another' : 'Upload Audio'}</button>
          <button className={liveCaptureActive ? 'mode-button selected' : 'mode-button'} onClick={handleLiveAudio}><Mic size={24}/>{liveCaptureActive ? `Stop Live Audio (${liveCaptureSeconds}s)` : 'Live Audio'}</button>
        </div>
        {mode === 'upload' ? (
          <div
            className={`drop-zone${file || isJobRunning || isJobPaused || showCompletedInline ? ' has-file' : ''}`}
            role="button"
            tabIndex={0}
            onClick={() => {
              if (showCompletedInline && activeOrRecentJob?.job_id) {
                setDismissedJobId(activeOrRecentJob.job_id);
                setFile(null);
              }
              inputRef.current?.click();
            }}
            onKeyDown={e => e.key === 'Enter' && inputRef.current?.click()}
            onDragOver={e => e.preventDefault()}
            onDrop={e => { e.preventDefault(); handleFile(e.dataTransfer.files); }}
          >
            <input ref={inputRef} type="file" accept="audio/*,.wav,.flac,.mp3,.ogg,.m4a,.aac,.opus,.wma,.aiff" onChange={e => handleFile(e.target.files)} hidden/>

            {isJobRunning || isJobPaused ? (
              <div style={{ width: '100%', maxWidth: '460px', display: 'grid', gap: '8px', justifyItems: 'center' }} onClick={e => e.stopPropagation()}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '14px', fontWeight: 650, color: '#e6fbff' }}>
                  <Activity size={18} color="#54e9df" />
                  <span>{isJobPaused ? 'Analysis Paused' : 'Analyzing Audio...'} ({progress}%)</span>
                </div>
                <div style={{ width: '100%', height: '8px', borderRadius: '999px', background: 'rgba(255,255,255,0.1)', overflow: 'hidden' }}>
                  <div style={{ width: `${progress}%`, height: '100%', background: isJobPaused ? '#ffa927' : 'linear-gradient(90deg, #0de2a2, #13c6ef)', transition: 'width 0.35s ease' }} />
                </div>
                <small style={{ color: 'var(--muted)' }}>
                  {activeOrRecentJob?.original_filename || file?.name}
                  {activeOrRecentJob?.current_stage ? ` · ${String(activeOrRecentJob.current_stage).replace('_', ' ')}` : ''}
                  {activeOrRecentJob?.events_detected > 0 ? ` · ${activeOrRecentJob.events_detected} events` : ''}
                  {activeJobs.length > 1 ? ` · ${activeJobs.length} active jobs` : ''}
                </small>
                <div style={{ display: 'flex', gap: '8px', marginTop: '2px' }}>
                  {activeOrRecentJob && isJobRunning && (
                    <>
                      <button type="button" className="listen-button" onClick={() => pauseJob(activeOrRecentJob.job_id)}>Pause</button>
                      <button type="button" className="listen-button" style={{ borderColor: '#ff7b7b', color: '#ff9a9a' }} onClick={() => cancelJob(activeOrRecentJob.job_id)}>Cancel</button>
                    </>
                  )}
                  {activeOrRecentJob && isJobPaused && (
                    <button type="button" className="listen-button" style={{ borderColor: '#0de2a2', color: '#0de2a2' }} onClick={() => resumeJob(activeOrRecentJob.job_id)}>Resume</button>
                  )}
                </div>
              </div>
            ) : showCompletedInline ? (
              <div style={{ display: 'grid', gap: '6px', justifyItems: 'center' }}>
                <CheckCircle2 size={36} color="#0de2a2" />
                <strong style={{ color: '#e6fbff' }}>Analysis Complete</strong>
                <b style={{ color: '#8ad8ce', fontWeight: 500 }}>
                  {activeOrRecentJob?.original_filename}
                  {activeOrRecentJob?.events_detected > 0 ? ` · ${activeOrRecentJob.events_detected} sound events discovered` : ''}
                </b>
                <small>Returning to upload view automatically — click to upload a new file now</small>
              </div>
            ) : (
              <>
                <CloudUpload className="drop-icon" size={56}/>
                <strong>{file ? file.name : 'Drag & drop your audio file here'}</strong>
                <b>{file ? `${(file.size / (1024 * 1024)).toFixed(1)} MB · Click to choose another file` : 'or click to browse'}</b>
                <small>Supported formats: WAV, MP3, FLAC, M4A, AAC, OGG <i className="live-dot"/> Max size: {MAX_UPLOAD_SIZE_MB}MB</small>
                {file && (
                  <button
                    className="upload-btn"
                    onClick={e => {
                      e.stopPropagation();
                      handleUpload();
                    }}
                    disabled={uploading}
                    style={{ marginTop: '12px' }}
                  >
                    <Upload size={20}/> {uploading ? 'Starting...' : 'Upload & Analyze'}
                  </button>
                )}
              </>
            )}
          </div>
        ) : <div className="drop-zone live-recording"><span className="recording-orb"><Radio size={36}/></span><strong>Listening for sounds ({liveCaptureSeconds}s)</strong><b>Live microphone capture continues across all dashboards</b><small><i className="live-dot"/> Recording · click &quot;Stop Live Audio&quot; to analyze</small></div>}
        {liveError && <div className="live-error" role="alert">{liveError}</div>}
        {currentError && (
          <div className="live-error" role="alert" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
            <span>{currentError}</span>
            {activeOrRecentJob && (
              <button className="listen-button" onClick={handleResumeAnalysis}>Retry / Resume</button>
            )}
          </div>
        )}
      </section>
      <section className="analysis-card" style={{ gridArea: 'mics', display: 'flex', flexDirection: 'column', minHeight: 0 }}>
        <div className="setup-section-heading">
          <h2><Mic size={16} style={{ marginRight: '6px', verticalAlign: 'middle' }} />Microphones</h2>
          <span className="event-count">
            {(mics || []).filter(m => m.connection_status === 'online').length} online / {mics?.length || 0} total
          </span>
        </div>
        <div style={{ flex: 1, minHeight: 0, overflowY: 'auto', display: 'grid', gap: '6px', alignContent: 'start', padding: '4px 2px' }}>
          {mics && mics.length > 0 ? (
            mics.map(m => {
              const isSelected = (selectedMicId || mics[0].id) === m.id;
              const isOnline = m.connection_status === 'online';
              return (
                <button
                  type="button"
                  key={m.id}
                  onClick={() => setSelectedMicId(m.id)}
                  style={{
                    width: '100%',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '10px',
                    padding: '8px 10px',
                    borderRadius: '8px',
                    border: `1px solid ${isSelected ? '#54e9df' : 'rgba(55,156,166,0.25)'}`,
                    background: isSelected ? 'rgba(84, 233, 223, 0.12)' : '#07121c',
                    color: '#edf4fa',
                    textAlign: 'left',
                    cursor: 'pointer',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', minWidth: 0 }}>
                    <span
                      style={{
                        width: '8px',
                        height: '8px',
                        borderRadius: '50%',
                        flexShrink: 0,
                        background: isOnline ? '#0de2a2' : '#7b95a6',
                        boxShadow: isOnline ? '0 0 6px #0de2a2' : 'none',
                      }}
                    />
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontSize: '12px', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {m.microphone_id} — {m.name}
                      </div>
                      <div style={{ fontSize: '10px', color: 'var(--muted)' }}>
                        {m.zone?.name || m.zone_id || 'Unassigned zone'} · {isOnline ? 'Online' : 'Offline'}
                      </div>
                    </div>
                  </div>
                  {isSelected && (
                    <span style={{ fontSize: '10px', color: '#54e9df', whiteSpace: 'nowrap', fontWeight: 600 }}>
                      Selected
                    </span>
                  )}
                </button>
              );
            })
          ) : (
            <div style={{ textAlign: 'center', color: 'var(--muted)', fontSize: '12px', padding: '20px 10px' }}>
              No microphones registered yet.
            </div>
          )}
        </div>
      </section>
      <section className="patterns-section">
        <div className="setup-section-heading patterns-heading">
          <h2><AudioLines/>Discovered Sound Patterns</h2>
          <span className="event-count">{patterns?.length || 0} patterns discovered</span>
        </div>
        <div className="pattern-grid" style={!patterns || patterns.length === 0 ? { overflow: 'hidden', paddingRight: 0 } : undefined}>
          {patterns && patterns.length > 0 ? (
            patterns.map((pat, i) => {
              const isPlaying = playingPatternId === pat.id;
              const hasAudio = !!pat.representative_segment_id;
              const isNeedsReview = pat.status === 'candidate_species' || pat.metadata?.match_status === 'needs_review';
              const isAutoMatched = pat.status === 'matched_to_species' || pat.metadata?.auto_matched;
              const suggestedName = pat.metadata?.suggested_species_name || pat.metadata?.matched_species_name;
              const displayName = pat.human_label || (suggestedName ? `Suggested: ${suggestedName}` : pat.name) || `Pattern #${pat.id}`;
              const matchPct = pat.metadata?.match_confidence ? ` (${Math.round(pat.metadata.match_confidence * 100)}%)` : '';
              return (
                <article className="pattern-card" key={pat.id || pat.pattern_id} style={{ cursor: 'pointer' }} onClick={() => { setInspectMode('inspect'); setInspectPatternId(pat.id); }}>
                  <div className="pattern-card-head">
                    <b title={displayName} style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                      <Folder size={13} color="#54e9df" style={{ flexShrink: 0 }} />
                      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{displayName}</span>
                    </b>
                    <span className={`pattern-count ${i % 3 === 0 ? 'green' : i % 3 === 1 ? 'blue' : 'amber'}`}>
                      {pat.avg_duration_seconds ? `${Math.round(pat.avg_duration_seconds * 10) / 10}s` : '—'}
                    </span>
                  </div>
                  <div className={`pattern-spectro spec-${i % 3}`}>
                    {pat.avg_spectral_centroid && (
                      <span style={{position: 'absolute', bottom: '2px', right: '4px', fontSize: '9px', color: 'rgba(255,255,255,0.7)'}}>
                        {Math.round(pat.avg_spectral_centroid)} Hz
                      </span>
                    )}
                  </div>
                  <div className="pattern-actions" onClick={e => e.stopPropagation()}>
                    <button 
                      className="listen-button" 
                      disabled={!hasAudio}
                      onClick={() => togglePlayPattern(pat)}
                      title={isPlaying ? "Pause sample" : "Play representative sample"}
                    >
                      {isPlaying ? <Pause size={12}/> : <Play size={12}/>}
                      {isPlaying ? 'Pause' : 'Sample'}
                    </button>
                    <Waveform/>
                    <button
                      className="listen-button"
                      style={{ borderColor: isNeedsReview ? '#ffa927' : '#13c6ef' }}
                      onClick={() => { setInspectMode('identify'); setInspectPatternId(pat.id); }}
                      title="Open folder to view all audio files, rename, and save to Species Library"
                    >
                      <FolderOpen size={12}/> Open
                    </button>
                  </div>
                  <div className="pattern-species">
                    <span><FileAudio size={11} style={{ verticalAlign: 'middle' }} /></span>
                    <span>
                      {pat.is_unique
                        ? '1 audio file (unique)'
                        : `${pat.occurrence_count || pat.metadata?.cluster_size || 1} audio files${pat.metadata?.avg_group_similarity ? ` · ${Math.round(pat.metadata.avg_group_similarity * 100)}% sim` : ''}`}
                    </span>
                  </div>
                </article>
              );
            })
          ) : (
            <div className="pattern-card" style={{gridColumn: '1/-1', textAlign: 'center', color: 'var(--muted)', padding: '16px'}}>
              No sound patterns recognized yet. Upload or record audio to discover acoustic patterns.
            </div>
          )}
        </div>
      </section>
      <PatternInspectorModal
        patternId={inspectPatternId}
        initialMode={inspectMode}
        onClose={() => setInspectPatternId(null)}
        onIdentified={() => {
          refetchPatterns();
          refreshSpecies();
        }}
      />
      <section className="library-section" id="species-library">
        <div className="setup-section-heading library-heading">
          <h2><PawPrint/>Species Library</h2>
          <div style={{display: 'flex', gap: '8px', alignItems: 'center'}}>
            <span className="event-count">{species.length} Species</span>
            <button className="toolbar-btn add-btn" style={{height: '24px', padding: '0 8px', fontSize: '10px'}} onClick={onOpenSpeciesModal}>
              <Edit size={11} /> Manage
            </button>
          </div>
        </div>
        <div className="species-strip">
          {visibleSpecies.length > 0 ? (
            visibleSpecies.map((s, i) => (
              <div className="species-item" key={`${s.id}-${i}`} onClick={onOpenSpeciesModal} style={{cursor: 'pointer'}} title={`Click to rename or delete ${s.common_name}`}>
                <div className={`species-thumb ${s.color || 'deer'}`}>{s.emoji || s.common_name[0] || '🐦'}</div>
                <b>{s.common_name}</b>
              </div>
            ))
          ) : (
            <div style={{display: 'flex', alignItems: 'center', justifyContent: 'center', width: '100%', color: 'var(--muted)', fontSize: '11px', gap: '6px', padding: '6px 0', textAlign: 'center'}}>
              <span>No species in library yet. Upload &amp; analyze audio, then identify a discovered sound pattern.</span>
            </div>
          )}
          {species.length > 6 && (
            <button className="species-next" aria-label="Open species manager" onClick={onOpenSpeciesModal} title="Manage all species">
              <ArrowRight/>
            </button>
          )}
        </div>
      </section>
    </div>
  </>;
}

function LiveAnalysisDashboard() {
  const { species, getSpeciesByName } = useSpecies();
  const [playing, setPlaying] = useState<string | null>(null);
  const [now, setNow] = useState(new Date());
  const [detectionQuery, setDetectionQuery] = useState('');
  const [selectedMicFilter, setSelectedMicFilter] = useState<string>('all');
  const [selectedZoneFilter, setSelectedZoneFilter] = useState<string>('all');
  const [activitySearch, setActivitySearch] = useState('');
  const [activityTypeFilter, setActivityTypeFilter] = useState<'all' | 'confirmed' | 'unknown'>('all');
  const [activityMicFilter, setActivityMicFilter] = useState<string>('all');
  const [specData, setSpecData] = useState<any>(null);
  const [waveData, setWaveData] = useState<any>(null);
  const [specLoading, setSpecLoading] = useState(false);
  const liveAudioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => { const id = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(id); }, []);
  useEffect(() => { return () => { if (liveAudioRef.current) liveAudioRef.current.pause(); }; }, []);

  const { data: mics } = useMicrophones({ enabled_only: true });
  const { data: recentDetections } = useRecentDetections(50, 24);
  const { data: unknownEvents } = useUnknownEvents({ status: 'new', page_size: 50 });
  const { data: pendingCount } = usePendingUnknownCount();
  const { data: detectionsList } = useDetections({ page_size: 100 });

  // WebSocket for live updates
  const { connected, subscribe, on } = useWebSocket('dashboard');

  useEffect(() => {
    subscribe(['detections', 'microphones', 'unknown_events', 'system']);
    on('detection', (msg) => {
      console.log('Live detection:', msg);
    });
    on('microphone_status', (msg) => {
      console.log('Mic status:', msg);
    });
  }, [subscribe, on]);

  // Fetch spectrogram for live view (from most recent real detection)
  const fetchLiveSpectrogram = useCallback(async () => {
    if (!recentDetections?.[0]?.audio_segment_id) {
      setSpecData(null);
      setWaveData(null);
      return;
    }
    setSpecLoading(true);
    try {
      const spec = await api.analysis.getSegmentSpectrogram(recentDetections[0].audio_segment_id);
      const wave = await api.analysis.getSegmentWaveform(recentDetections[0].audio_segment_id);
      setSpecData(spec);
      setWaveData(wave);
    } catch (e) {
      console.error('Failed to load live spectrogram:', e);
    } finally {
      setSpecLoading(false);
    }
  }, [recentDetections]);

  useEffect(() => {
    fetchLiveSpectrogram();
    const interval = setInterval(fetchLiveSpectrogram, 10000);
    return () => clearInterval(interval);
  }, [fetchLiveSpectrogram]);

  const togglePlaySegment = (key: string, segmentId?: number | null) => {
    if (!segmentId) return;
    if (playing === key) {
      liveAudioRef.current?.pause();
      setPlaying(null);
      return;
    }
    liveAudioRef.current?.pause();
    const audio = new Audio(`/api/v1/analysis/segments/${segmentId}/audio`);
    audio.onended = () => setPlaying(null);
    audio.onerror = () => setPlaying(null);
    audio.play().catch(() => setPlaying(null));
    liveAudioRef.current = audio;
    setPlaying(key);
  };

  const rawDetections = detectionsList?.detections || [];
  const onlineMicsCount = (mics || []).filter(m => m.connection_status === 'online').length;

  const filteredDetections = rawDetections.filter(d => {
    const rawSpecies = d.species_detections?.[0]?.species;
    const matched = rawSpecies?.common_name ? getSpeciesByName(rawSpecies.common_name) : null;
    const name = matched?.common_name || rawSpecies?.common_name || '';
    const nameMatch = !detectionQuery || name.toLowerCase().includes(detectionQuery.toLowerCase());
    const micMatch = selectedMicFilter === 'all' || d.microphone?.microphone_id === selectedMicFilter;
    const zoneMatch = selectedZoneFilter === 'all' || d.zone?.zone_id === selectedZoneFilter;
    return nameMatch && micMatch && zoneMatch;
  });

  const uniqueMics = [...new Set(rawDetections.map(d => d.microphone?.microphone_id).filter(Boolean))];
  const uniqueZones = [...new Set(rawDetections.map(d => d.zone?.zone_id).filter(Boolean))];

  // Recent Activity Log — built strictly from authentic backend detections & unknown events
  const confirmedActivity = rawDetections.map(d => {
    const rawSpecies = d.species_detections?.[0]?.species;
    const matched = rawSpecies?.common_name ? getSpeciesByName(rawSpecies.common_name) : null;
    const displayName = matched?.common_name || rawSpecies?.common_name || 'Unidentified Detection';
    const rawConf = d.species_detections?.[0]?.confidence;
    return {
      id: `det-${d.id}`,
      segmentId: d.audio_segment_id as number | null | undefined,
      type: 'confirmed' as const,
      timestamp: d.start_time || '',
      title: displayName,
      subtitle: matched?.scientific_name || (rawSpecies?.common_name ? 'Acoustic detection' : 'Awaiting species label'),
      emoji: matched?.emoji || '🔊',
      mic: d.microphone?.microphone_id || 'Unassigned',
      zone: d.zone?.zone_id || '',
      confidence: typeof rawConf === 'number' ? Math.round(rawConf * 100) : null,
      badge: 'Detection',
    };
  });

  const unknownActivity = (unknownEvents?.events || []).map(e => ({
    id: `unk-${e.id}`,
    segmentId: e.audio_segment_id as number | null | undefined,
    type: 'unknown' as const,
    timestamp: e.detected_at || '',
    title: 'Unidentified Acoustic Event',
    subtitle: 'Needs human review',
    emoji: '❓',
    mic: e.microphone?.microphone_id || 'Unassigned',
    zone: '',
    confidence: typeof e.confidence === 'number' ? Math.round(e.confidence * 100) : null,
    badge: 'Needs Review',
  }));

  const allActivityEvents = [...confirmedActivity, ...unknownActivity].sort((a, b) => {
    const ta = a.timestamp ? new Date(a.timestamp).getTime() : 0;
    const tb = b.timestamp ? new Date(b.timestamp).getTime() : 0;
    return tb - ta;
  });

  const activityUniqueMics = [...new Set(allActivityEvents.map(e => e.mic).filter(m => m && m !== 'Unassigned'))];

  const filteredActivity = allActivityEvents.filter(ev => {
    const matchType = activityTypeFilter === 'all' || ev.type === activityTypeFilter;
    const matchMic = activityMicFilter === 'all' || ev.mic === activityMicFilter;
    const q = activitySearch.trim().toLowerCase();
    const matchSearch = !q ||
      ev.title.toLowerCase().includes(q) ||
      ev.subtitle.toLowerCase().includes(q) ||
      ev.mic.toLowerCase().includes(q);
    return matchType && matchMic && matchSearch;
  });

  return <>
    <header className="topbar"><div className="heading"><div className="heading-icon"><AudioLines size={39}/></div><div><h1>Live Analysis</h1><p>Real-time monitoring of wildlife sounds in your environment</p></div></div>
      <div className="clock-pill">
        <span className="live-dot"/><b>Live</b><i/>
        {now.toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'})} · {now.toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit'})}
        <span style={{marginLeft: '12px', color: connected ? '#05dfa7' : '#ff646d'}}>
          {connected ? <Wifi size={14}/> : <WifiOff size={14}/>} WS
        </span>
      </div>
    </header>

    <section className="mic-grid" aria-label="Microphone status">
      {mics?.map(m => <article className={`mic-card${m.connection_status === 'online' ? '' : ' offline'}`} key={m.id}>
        <div className="mic-bubble"><Mic size={25}/></div><div className="mic-info"><h2>{m.microphone_id}</h2><p>{m.zone?.name || m.zone_id || 'Unassigned'}</p><span className={m.connection_status === 'online' ? 'status online' : 'status offline-status'}><i/>{m.connection_status === 'online' ? 'Online' : 'Offline'}</span></div><AudioLines className="mic-wave" size={42}/>
      </article>)}
      {!mics?.length && <div className="mic-grid" style={{ gridColumn: '1/-1', textAlign: 'center', color: 'var(--muted)', padding: '20px' }}>No microphones connected.</div>}
    </section>

    <section className="panel spectrum-panel"><div className="panel-title"><span><BarChart3 size={21}/><b>Live Spectrogram</b></span><small><i className="live-dot"/> {specLoading ? 'Loading...' : specData ? 'Live Data' : 'No Signal'}</small></div>
      <div className="spectrum"><div className="freq-labels"><span>8 kHz</span><span>6 kHz</span><span>4 kHz</span><span>2 kHz</span><span>0 kHz</span></div>
        <Spectrogram audioData={specData}/>
      </div>
    </section>

    <section className="panel detections-panel">
      <div className="panel-title detection-heading">
        <span><Target size={23}/><b>Current Detections</b></span>
        <div style={{display: 'flex', alignItems: 'center', gap: '10px'}}>
          <small><BarChart3 size={16}/> {filteredDetections.length} shown</small>
        </div>
      </div>
      <div style={{padding: '8px 12px', display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center', borderBottom: '1px solid rgba(55,156,166,.15)'}}>
        <input type="text" placeholder="Filter species..." value={detectionQuery} onChange={e => setDetectionQuery(e.target.value)} style={{padding: '6px 12px', borderRadius: '8px', background: '#0a1824', border: '1px solid #1a3a4a', color: 'inherit', width: '180px'}}/>
        <select value={selectedMicFilter} onChange={e => setSelectedMicFilter(e.target.value)} style={{padding: '6px 12px', borderRadius: '8px', background: '#0a1824', border: '1px solid #1a3a4a', color: 'inherit'}}>
          <option value="all">All Microphones</option>
          {uniqueMics.map(m => <option key={m} value={m}>{m}</option>)}
        </select>
        <select value={selectedZoneFilter} onChange={e => setSelectedZoneFilter(e.target.value)} style={{padding: '6px 12px', borderRadius: '8px', background: '#0a1824', border: '1px solid #1a3a4a', color: 'inherit'}}>
          <option value="all">All Zones</option>
          {uniqueZones.map(z => <option key={z} value={z}>{z}</option>)}
        </select>
      </div>
      <div className="detection-list" style={filteredDetections.length === 0 ? { overflow: 'hidden', paddingRight: 0 } : undefined}>
        {filteredDetections.length > 0 ? filteredDetections.map((d) => {
          const rawSpecies = d.species_detections?.[0]?.species;
          const matched = rawSpecies?.common_name ? getSpeciesByName(rawSpecies.common_name) : null;
          const displayName = matched?.common_name || rawSpecies?.common_name || 'Unknown';
          const displayEmoji = matched?.emoji || '🔊';
          const confidence = typeof d.species_detections?.[0]?.confidence === 'number'
            ? Math.round(d.species_detections[0].confidence * 100)
            : null;
          const playKey = `cur-${d.id}`;
          return <article className="detection-row" key={d.id}>
            <div className={`animal-photo ${displayName.toLowerCase().replace(/\s+/g, '-') || 'unknown'}`}>
              <span style={{ fontSize: '18px' }}>{displayEmoji}</span><i/>
            </div>
            <div>
              <h3 style={{ margin: 0 }}>{displayName}</h3>
              {matched?.scientific_name && <small style={{ color: 'var(--muted)', fontSize: '11px', fontStyle: 'italic' }}>{matched.scientific_name}</small>}
            </div>
            <div className="confidence"><strong>{confidence !== null ? `${confidence}%` : '—'}</strong><small>Confidence</small></div>
            <div className="row-source"><Mic/><span><b>{d.microphone?.microphone_id || 'Unassigned'}</b><small>Source</small></span></div>
            <div className="row-time"><Clock3/><span><b>{d.start_time ? new Date(d.start_time).toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit'}) : '—'}</b><small>Timestamp</small></span></div>
            <button
              className="play-button"
              disabled={!d.audio_segment_id}
              onClick={() => togglePlaySegment(playKey, d.audio_segment_id)}
              aria-label={`${playing === playKey ? 'Pause' : 'Play'} recording`}
            >
              {playing === playKey ? <Pause size={15}/> : <Play size={15}/>}
            </button>
            <Waveform muted={!rawSpecies} audioData={waveData}/>
          </article>;
        }) : (
          <div style={{
            width: '100%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '18px 16px',
            color: 'var(--muted)',
            fontSize: '13px',
            whiteSpace: 'nowrap',
            border: '1px solid rgba(79, 121, 142, 0.25)',
            borderRadius: '10px',
            background: 'linear-gradient(100deg, #08131f, #07121e)',
          }}>
            No detections yet. Waiting for real audio...
          </div>
        )}
      </div>
    </section>

    <section className="bottom-grid single-card">
      <article className="identify-card">
        <div style={{display: 'flex', alignItems: 'center', gap: '12px'}}>
          <div className="alert-icon"><AlertTriangle size={32} fill="currentColor"/></div>
          <div className="identify-copy">
            <h2>Unknown Sounds: {pendingCount?.pending_count || 0}</h2>
            <p>Unmatched acoustic events awaiting human review.</p>
          </div>
        </div>
      </article>
    </section>

    <section className="activity-panel" aria-label="Recent Activity Log">
      <div className="panel-title" style={{ marginBottom: '10px' }}>
        <span><List size={21}/><b>Recent Activity Log</b></span>
        <small>{allActivityEvents.length} events · {onlineMicsCount} mic{onlineMicsCount === 1 ? '' : 's'} online</small>
      </div>
      <div className="activity-stats-row" style={{ marginBottom: '12px' }}>
        <div className="activity-stat-card">
          <div className="activity-stat-icon green"><Activity size={20}/></div>
          <div className="activity-stat-info">
            <span className="activity-stat-val">{allActivityEvents.length}</span>
            <span className="activity-stat-lbl">Total Events</span>
          </div>
        </div>
        <div className="activity-stat-card">
          <div className="activity-stat-icon blue"><CheckCircle2 size={20}/></div>
          <div className="activity-stat-info">
            <span className="activity-stat-val">{confirmedActivity.length}</span>
            <span className="activity-stat-lbl">Detections</span>
          </div>
        </div>
        <div className="activity-stat-card">
          <div className="activity-stat-icon amber"><AlertTriangle size={20}/></div>
          <div className="activity-stat-info">
            <span className="activity-stat-val">{pendingCount?.pending_count ?? unknownActivity.length}</span>
            <span className="activity-stat-lbl">Unidentified</span>
          </div>
        </div>
        <div className="activity-stat-card">
          <div className="activity-stat-icon purple"><Radio size={20}/></div>
          <div className="activity-stat-info">
            <span className="activity-stat-val">{onlineMicsCount} Online</span>
            <span className="activity-stat-lbl">{mics?.length || 0} Registered</span>
          </div>
        </div>
      </div>

      <div className="activity-filter-bar">
        <div style={{position: 'relative', display: 'flex', alignItems: 'center'}}>
          <Search size={14} style={{position: 'absolute', left: '10px', color: '#7b95a6'}}/>
          <input
            type="text"
            placeholder="Search activity, species, mic..."
            value={activitySearch}
            onChange={e => setActivitySearch(e.target.value)}
            style={{padding: '6px 12px 6px 30px', borderRadius: '8px', background: '#0a1824', border: '1px solid #1a3a4a', color: 'inherit', width: '220px', fontSize: '12px'}}
          />
        </div>
        <select
          value={activityTypeFilter}
          onChange={e => setActivityTypeFilter(e.target.value as any)}
          style={{padding: '6px 12px', borderRadius: '8px', background: '#0a1824', border: '1px solid #1a3a4a', color: 'inherit', fontSize: '12px'}}
        >
          <option value="all">All Event Types</option>
          <option value="confirmed">Detections</option>
          <option value="unknown">Unknown Sounds</option>
        </select>
        <select
          value={activityMicFilter}
          onChange={e => setActivityMicFilter(e.target.value)}
          style={{padding: '6px 12px', borderRadius: '8px', background: '#0a1824', border: '1px solid #1a3a4a', color: 'inherit', fontSize: '12px'}}
        >
          <option value="all">All Microphones</option>
          {activityUniqueMics.map(m => <option key={m} value={m}>{m}</option>)}
        </select>
        <span style={{marginLeft: 'auto', fontSize: '11px', color: '#8fa3b0'}}>
          Showing <b>{filteredActivity.length}</b> events
        </span>
      </div>

      <div className="activity-stream" style={filteredActivity.length === 0 ? { overflow: 'hidden' } : undefined}>
        {filteredActivity.length > 0 ? filteredActivity.map((ev) => {
          const timeObj = ev.timestamp ? new Date(ev.timestamp) : null;
          const isPlaying = playing === ev.id;
          return (
            <div className={`activity-row-item ${ev.type}`} key={ev.id}>
              <div className="activity-time-col">
                <b>{timeObj ? timeObj.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '—'}</b>
                <small>{timeObj ? timeObj.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : ''}</small>
              </div>

              <div className="activity-avatar">{ev.emoji}</div>

              <div className="activity-entity">
                <h3>{ev.title}</h3>
                <small>{ev.subtitle}</small>
              </div>

              <div style={{display: 'flex', alignItems: 'center', gap: '6px'}}>
                <Mic size={14} color="#54e9df"/>
                <span style={{fontSize: '11px', color: '#edf4fa', whiteSpace: 'nowrap'}}>
                  <b>{ev.mic}</b>{ev.zone ? <span style={{color: '#7b95a6'}}> · {ev.zone}</span> : null}
                </span>
              </div>

              <div className="activity-conf-col">
                <div style={{display: 'flex', justifyContent: 'space-between', fontSize: '10px'}}>
                  <span style={{color: '#7b95a6'}}>Confidence</span>
                  <b>{ev.confidence !== null ? `${ev.confidence}%` : '—'}</b>
                </div>
                <div className="activity-conf-bar">
                  <div
                    className={`activity-conf-fill ${ev.type === 'unknown' ? 'amber' : ''}`}
                    style={{width: `${ev.confidence ?? 0}%`}}
                  />
                </div>
              </div>

              <div>
                <span className={`activity-badge ${ev.type === 'unknown' ? 'amber' : 'green'}`}>
                  <i className="live-dot" style={{width: 5, height: 5}}/>
                  {ev.badge}
                </span>
              </div>

              <button
                className="play-button"
                style={{width: 28, height: 28}}
                disabled={!ev.segmentId}
                onClick={() => togglePlaySegment(ev.id, ev.segmentId)}
                aria-label={isPlaying ? 'Pause' : 'Play'}
              >
                {isPlaying ? <Pause size={13}/> : <Play size={13}/>}
              </button>
            </div>
          );
        }) : (
          <div style={{textAlign: 'center', padding: '32px', color: 'var(--muted)', fontSize: '13px'}}>
            No recent activity recorded yet. Real detections and unknown events will appear here automatically.
          </div>
        )}
      </div>
    </section>
  </>;
}

function AppContent() {
  const [active, setActive] = useState('Live Analysis');
  const [playing, setPlaying] = useState<string | null>(null);
  const [isSpeciesModalOpen, setIsSpeciesModalOpen] = useState(false);

  return <div className="app-shell">
    <Sidebar active={active} setActive={setActive}/>
    <main className="main">
      {active === 'Setup' ? (
        <SetupDashboard playing={playing} setPlaying={setPlaying} onOpenSpeciesModal={() => setIsSpeciesModalOpen(true)}/>
      ) : (
        <LiveAnalysisDashboard/>
      )}
    </main>
    <SpeciesLibraryModal isOpen={isSpeciesModalOpen} onClose={() => setIsSpeciesModalOpen(false)}/>
  </div>;
}

function App() {
  return (
    <AuthProvider>
      <SpeciesProvider>
        <AnalysisJobsProvider>
          <AppContent />
        </AnalysisJobsProvider>
      </SpeciesProvider>
    </AuthProvider>
  );
}

export default App;