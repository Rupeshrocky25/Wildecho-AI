import React, { useState, useEffect, useCallback, useRef, useContext, createContext } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity, AlertTriangle, ArrowRight, AudioLines, BarChart3, BookOpen, BrainCircuit, Bird,
  Check, CheckCircle2, ChevronRight, CircleHelp, CircleDot, Clock3, CloudUpload,
  Headphones, Leaf, List, Mic, Pause, PawPrint, Play, Radio, Settings2, Target, Volume2, X,
  Upload, RefreshCw, Trash2, Edit, Eye, Search, Filter, MoreHorizontal, Wifi, WifiOff,
  Lock, User, Mail, Unlock, Sliders, Plus,
} from 'lucide-react';
import { api, wsClient } from './services/api';
import { 
  useRecordings, useRecordingJobStatus, useSpeciesList, useLibraryStats, 
  useMicrophones, useMicrophoneStats, useRecentDetections, useUnknownEvents, 
  usePendingUnknownCount, useDetections, useWebSocket, usePatterns 
} from './hooks/useApi';
import { SpeciesProvider, useSpecies, SpeciesItem } from './contexts/SpeciesContext';
import { SpeciesLibraryModal } from './components/SpeciesLibraryModal';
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

function Spectrogram({ isLive = false, audioData = null }) {
  const canvas = useRef(null);
  useEffect(() => {
    const el = canvas.current; 
    const ctx = el.getContext('2d'); 
    let raf; 
    let tick = 0;
    
    const paint = () => {
      const w = el.width = el.clientWidth * devicePixelRatio;
      const h = el.height = el.clientHeight * devicePixelRatio;
      ctx.scale(devicePixelRatio, devicePixelRatio);
      const cw = el.clientWidth, ch = el.clientHeight;
      ctx.fillStyle = '#07142a'; 
      ctx.fillRect(0, 0, cw, ch);
      
      if (audioData && audioData.data) {
        // Render actual spectrogram data
        const data = audioData.data;
        const rows = data.length;
        const cols = data[0]?.length || 1;
        for (let x = 0; x < cols; x++) {
          const xx = x * cw / cols;
          for (let y = 0; y < rows; y++) {
            const v = data[y][x] || 0;
            if (v < 0.05) continue;
            const hue = v < 0.34 ? 240 - v * 110 : v < 0.57 ? 203 - v * 230 : v < 0.76 ? 45 : 15;
            ctx.fillStyle = `hsla(${hue}, 100%, ${34 + v * 29}%, ${.28 + v * .65})`;
            ctx.fillRect(xx, y * ch / rows, cw / cols + 1, ch / rows + 1);
          }
        }
      } else if (isLive) {
        // Live simulation only when no real data
        const rows = 62, cols = 220;
        for (let x = 0; x < cols; x++) {
          const xx = x * cw / cols; 
          const broad = Math.sin(x * .15 + tick * .008) * .16;
          for (let y = 0; y < rows; y++) {
            const yy = y / rows;
            const base = Math.sin(x * .24 + y * .42) * .22 + Math.sin(x * .075 - y * .31) * .2 + Math.random() * .25;
            const chirp = Math.max(0, 1 - Math.abs((x % 30) - 17) / 4) * Math.max(0, 1 - Math.abs(yy - (.25 + (x % 30) * .006)) / .13);
            const low = Math.max(0, 1 - yy * 4) * (.3 + Math.random() * .5);
            const v = Math.max(0, Math.min(1, .1 + base + broad + chirp + low));
            if (v < .16) continue;
            const hue = v < .34 ? 240 - v * 110 : v < .57 ? 203 - v * 230 : v < .76 ? 45 : 15;
            ctx.fillStyle = `hsla(${hue}, 100%, ${34 + v * 29}%, ${.28 + v * .65})`;
            ctx.fillRect(xx, yy * ch, cw / cols + 1, ch / rows + 1);
          }
        }
        ctx.setTransform(1, 0, 0, 1, 0, 0); 
        tick++; 
        raf = requestAnimationFrame(paint);
      }
    };
    
    paint(); 
    return () => cancelAnimationFrame(raf);
  }, [isLive, audioData]);
  
  return <canvas ref={canvas} className="spectrogram-canvas" aria-label="Audio spectrogram" />;
}

function Waveform({ muted = false, audioData = null }: { muted?: boolean; audioData?: any }) {
  if (audioData && audioData.amplitude) {
    return (
      <div className={`waveform${muted ? ' muted' : ''}`} aria-label="Audio waveform">
        {audioData.amplitude.map((h: number, i: number) => (
          <i key={i} style={{ ['--i' as any]: i, ['--h' as any]: `${Math.max(2, h * 100)}px` }} />
        ))}
      </div>
    );
  }
  return <div className={`waveform${muted ? ' muted' : ''}`} aria-label="Audio waveform">
    {Array.from({ length: 34 }, (_, i) => <i key={i} style={{ ['--i' as any]: i, ['--h' as any]: `${18 + (Math.sin(i * 2.18) * .5 + .5) * (i > 25 ? 15 : 39)}px` }} />)}
  </div>;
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
  return <aside className="sidebar">
    <div className="brand"><div className="brand-mark"><Leaf size={45} strokeWidth={1.7}/><span className="mark-dot"/></div>
      <strong>WildEcho AI</strong><span>Wildlife Acoustic<br/>Intelligence</span></div>
    <nav className="side-nav" aria-label="Main navigation">
      <button className={active === 'Live Analysis' ? 'nav-item selected' : 'nav-item'} onClick={() => setActive('Live Analysis')}><AudioLines/><span><b>Live Analysis</b><small>Monitor Wildlife</small></span></button>
      <button className={active === 'Setup' ? 'nav-item selected' : 'nav-item'} onClick={() => setActive('Setup')}><Settings2/><span><b>Setup</b><small>Analyse & Learn</small></span></button>
      <button className={active === 'Recent Activity' ? 'nav-item selected' : 'nav-item'} onClick={() => setActive('Recent Activity')}><List/><span><b>Recent Activity</b><small>Logs & History</small></span></button>
    </nav>
    <div className="side-forest"><ForestArt/><div className="forest-shade"/></div>
    <div className="side-foot"><span className="live-dot"/> Ecosystem monitoring <span>●</span></div>
  </aside>;
}

function SetupDashboard({ setPlaying, playing, onOpenSpeciesModal }: { setPlaying: (s: string | null) => void; playing: string | null; onOpenSpeciesModal: () => void }) {
  const { species } = useSpecies();
  const [mode, setMode] = useState<'upload' | 'live'>('upload');
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState(0);
  const [speciesOffset, setSpeciesOffset] = useState(0);
  const [liveError, setLiveError] = useState('');
  const [uploading, setUploading] = useState(false);
  const [currentJobId, setCurrentJobId] = useState<string | null>(null);
  const [selectedMicId, setSelectedMicId] = useState<number | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const { data: recordings, loading: recordingsLoading, refetch: refetchRecordings } = useRecordings({ status: 'completed' });
  const { data: patterns, refetch: refetchPatterns } = usePatterns();
  const { data: libraryStats } = useLibraryStats();
  const { data: mics } = useMicrophones({ enabled_only: true });
  const { data: speciesList } = useSpeciesList({ verification_status: 'expert_verified', page_size: 20 });
  const { data: jobStatus } = useRecordingJobStatus(currentJobId || '');
  const [playingPatternId, setPlayingPatternId] = useState<number | null>(null);
  const audioPlayerRef = useRef<HTMLAudioElement | null>(null);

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

  useEffect(() => {
    if (!file) {
      setProgress(0);
      setCurrentJobId(null);
      return;
    }
  }, [file]);

  useEffect(() => {
    if (jobStatus) {
      if (jobStatus.progress_percent) {
        setProgress(Math.max(15, Math.min(100, Math.round(jobStatus.progress_percent))));
      }
      if (jobStatus.status === 'completed') {
        setProgress(100);
        setUploading(false);
        refetchRecordings();
        refetchPatterns();
      } else if (jobStatus.status === 'failed') {
        setUploading(false);
      }
    }
  }, [jobStatus, refetchRecordings, refetchPatterns]);

  const handleFile = (fileList: FileList | null) => {
    const next = fileList?.[0];
    if (next) {
      if (next.size > MAX_UPLOAD_SIZE_MB * 1024 * 1024) {
        alert(`File too large. Max size: ${MAX_UPLOAD_SIZE_MB}MB`);
        return;
      }
      setFile(next);
      setMode('upload');
      setProgress(0);
    }
  };

  const handleUpload = async () => {
    if (!file) {
      inputRef.current?.click();
      return;
    }
    const micId = selectedMicId || mics?.[0]?.id || 1;
    setUploading(true);
    setProgress(15);
    try {
      const result = await api.uploadRecording(micId, file);
      const jobId = result.processing_jobs?.[0]?.job_id || `job_${result.id}`;
      setCurrentJobId(jobId);
      setProgress(25);
    } catch (e: any) {
      console.error('Upload failed:', e);
      alert('Upload failed: ' + (e?.message || 'Check server connection'));
      setProgress(0);
      setUploading(false);
    }
  };

  const handleLiveAudio = async () => {
    if (mode === 'live') {
      recorderRef.current?.stop();
      streamRef.current?.getTracks().forEach(track => track.stop());
      streamRef.current = null;
      setMode('upload');
      return;
    }
    setLiveError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;
      recorder.ondataavailable = event => { if (event.data.size) chunksRef.current.push(event.data); };
      recorder.onstop = () => {
        if (!streamRef.current) return;
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' });
        if (blob.size) setFile(new File([blob], `wildecho-live-${Date.now()}.webm`, { type: blob.type }));
        streamRef.current = null;
        setMode('upload');
        stream.getTracks().forEach(track => track.stop());
      };
      recorder.start();
      setMode('live');
    } catch {
      setLiveError('Microphone access was unavailable. Check your browser permission and try again.');
    }
  };

  const visibleSpecies = species.slice(speciesOffset, speciesOffset + 6);
  const completed = file && progress >= 100;

  return <>
    <header className="setup-header"><div className="setup-heading"><div className="setup-heading-icon"><AudioLines size={39}/></div><div><h1>Setup & Training</h1><p>Upload recordings, discover species and build the sound library</p></div></div><AudioLines className="setup-header-wave" size={45}/><div className="header-swoosh"/></header>
    <div className="setup-content">
      <section className="setup-workspace">
        <div className="mode-switch" role="tablist" aria-label="Audio input mode">
          <button className={mode === 'upload' ? 'mode-button selected' : 'mode-button'} onClick={() => { setMode('upload'); }}><CloudUpload size={24}/>{file ? 'Upload Another' : 'Upload Audio'}</button>
          <button className={mode === 'live' ? 'mode-button selected' : 'mode-button'} onClick={handleLiveAudio}><Mic size={24}/>{mode === 'live' ? 'Stop Live Audio' : 'Live Audio'}</button>
        </div>
        {mode === 'upload' ? <div className={`drop-zone${file ? ' has-file' : ''}`} role="button" tabIndex={0} onClick={() => inputRef.current?.click()} onKeyDown={e => e.key === 'Enter' && inputRef.current?.click()} onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); handleFile(e.dataTransfer.files); }}>
          <input ref={inputRef} type="file" accept="audio/wav,audio/flac,audio/mpeg,audio/ogg,.wav,.flac,.mp3,.ogg,.m4a" onChange={e => handleFile(e.target.files)} hidden/>
          <CloudUpload className="drop-icon" size={60}/>
          <strong>{file ? file.name : 'Drag & drop your audio file here'}</strong>
          <b>{file ? `${(file.size / (1024 * 1024)).toFixed(1)} MB · ${completed ? 'Analysis complete' : uploading ? 'Uploading...' : 'Click to choose another file'}` : 'or click to browse'}</b>
          <small>Supported formats: WAV, FLAC, MP3, OGG <i className="live-dot"/> Max size: {MAX_UPLOAD_SIZE_MB}MB</small>
          {file && !completed && (
            <button
              className="upload-btn"
              onClick={e => {
                e.stopPropagation();
                handleUpload();
              }}
              disabled={uploading}
              style={{ marginTop: '12px' }}
            >
              <Upload size={20}/> {uploading ? 'Processing & Analyzing...' : 'Upload & Analyze'}
            </button>
          )}
          {!file && (
            <button
              className="upload-btn"
              onClick={e => {
                e.stopPropagation();
                inputRef.current?.click();
              }}
              style={{ marginTop: '12px' }}
            >
              <Upload size={20}/> Select Audio File
            </button>
          )}
        </div> : <div className="drop-zone live-recording"><span className="recording-orb"><Radio size={36}/></span><strong>Listening for wildlife sounds</strong><b>Live microphone capture is active</b><small><i className="live-dot"/> Recording · click "Stop Live Audio" to finish</small></div>}
        {liveError && <div className="live-error" role="alert">{liveError}</div>}
        {mics && mics.length > 0 && (
          <div style={{ marginTop: '12px', display: 'flex', alignItems: 'center', gap: '10px', justifyContent: 'center' }}>
            <label style={{ fontSize: '13px', color: 'var(--muted)', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Mic size={16}/> Monitoring Station / Mic:
            </label>
            <select
              value={selectedMicId || mics[0].id}
              onChange={e => setSelectedMicId(Number(e.target.value))}
              style={{ padding: '6px 12px', borderRadius: '8px', background: '#0a1824', border: '1px solid #1a3a4a', color: 'inherit', fontSize: '13px', cursor: 'pointer' }}
            >
              {mics.map(m => (
                <option key={m.id} value={m.id}>{m.microphone_id} — {m.name}</option>
              ))}
            </select>
          </div>
        )}
      </section>
      <section className="analysis-card"><div className="setup-section-heading"><h2>Analysis in Progress...</h2><span className="connection-mark"><Activity size={17}/></span></div><div className="analysis-body"><div className="progress-ring" style={{ ['--progress' as any]: `${progress}%` }}><span>{progress}%</span></div><div className="analysis-steps">
        {['Processing audio', 'Detecting sound patterns', 'Classifying species', 'Building library...'].map((step, i) => {
          const done = completed || progress >= [20, 45, 70, 100][i];
          const current = !completed && !done && progress >= [0, 20, 45, 70][i];
          return <div className={`analysis-step${done ? ' done' : ''}${current ? ' current' : ''}`} key={step}>{done ? <CheckCircle2/> : current ? <CircleDot/> : <span className="step-empty"/>}<b>{done ? step.replace('...', '') : step}</b></div>;
        })}
      </div></div><div className="analysis-caption">{file ? (completed ? 'Your recording has been added to the sound library.' : `Analyzing ${file.name}`) : 'Ready for an audio recording'}</div></section>
      <section className="patterns-section">
        <div className="setup-section-heading patterns-heading">
          <h2><AudioLines/>Discovered Sound Patterns</h2>
          <span className="event-count">{patterns?.length || 0} patterns discovered</span>
        </div>
        <div className="pattern-grid">
          {patterns && patterns.length > 0 ? (
            patterns.slice(0, 6).map((pat, i) => {
              const isPlaying = playingPatternId === pat.id;
              const hasAudio = !!pat.representative_segment_id;
              return (
                <article className="pattern-card" key={pat.id || pat.pattern_id}>
                  <div className="pattern-card-head">
                    <b title={pat.name || pat.pattern_id}>{pat.name || `Pattern #${pat.id}`}</b>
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
                  <div className="pattern-actions">
                    <button 
                      className="pattern-play" 
                      disabled={!hasAudio} 
                      onClick={() => togglePlayPattern(pat)}
                      title={isPlaying ? "Pause preview" : "Play preview"}
                    >
                      {isPlaying ? <Pause size={14}/> : <Play size={14}/>}
                    </button>
                    <Waveform/>
                    <button 
                      className="listen-button" 
                      disabled={!hasAudio}
                      onClick={() => togglePlayPattern(pat)}
                    >
                      {isPlaying ? 'Pause' : 'Listen'}
                    </button>
                  </div>
                  <div className="pattern-species">
                    <span>📁</span>
                    <span>{pat.metadata?.cluster_size ? `${pat.metadata.cluster_size} sample(s)` : (pat.occurrence_count > 1 ? `${pat.occurrence_count} occurrences` : 'Discovered acoustic pattern')}</span>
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
            <div style={{display: 'flex', alignItems: 'center', justifyContent: 'center', width: '100%', color: 'var(--muted)', fontSize: '11px', gap: '8px', padding: '6px 0'}}>
              <span>No species in library yet.</span>
              <button className="toolbar-btn add-btn" style={{height: '24px', padding: '0 8px', fontSize: '11px'}} onClick={onOpenSpeciesModal}>
                <Plus size={11} /> Add Species
              </button>
            </div>
          )}
          {species.length > 6 && (
            <button className="species-next" aria-label="Open species manager" onClick={onOpenSpeciesModal} title="Manage all species">
              <ArrowRight/>
            </button>
          )}
        </div>
      </section>
      <aside className="tip-card"><span>💡</span><p><b>Tip: Rename & customize species anytime</b><br/>Click on any species or "Manage" to edit call types, rename, or delete.</p></aside>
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
  const [specData, setSpecData] = useState<any>(null);
  const [waveData, setWaveData] = useState<any>(null);
  const [specLoading, setSpecLoading] = useState(false);

  useEffect(() => { const id = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(id); }, []);

  const { data: mics } = useMicrophones({ enabled_only: true });
  const { data: recentDetections } = useRecentDetections(50, 24);
  const { data: unknownEvents, refetch: refetchUnknown } = useUnknownEvents({ status: 'new', page_size: 10 });
  const { data: pendingCount } = usePendingUnknownCount();
  const { data: detectionsList } = useDetections({ page_size: 100 });
  const { data: micStats } = useMicrophoneStats();

  // WebSocket for live updates
  const { connected, lastMessage, subscribe, on } = useWebSocket('dashboard');

  useEffect(() => {
    subscribe(['detections', 'microphones', 'unknown_events', 'system']);
    on('detection', (msg) => {
      console.log('Live detection:', msg);
    });
    on('microphone_status', (msg) => {
      console.log('Mic status:', msg);
    });
  }, [subscribe, on]);

  // Fetch spectrogram for live view (from most recent detection)
  const fetchLiveSpectrogram = useCallback(async () => {
    if (!recentDetections?.[0]?.audio_segment_id) return;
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

  const rawDetections = detectionsList?.detections || [];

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
        <div className="mic-bubble"><Mic size={25}/></div><div className="mic-info"><h2>{m.microphone_id}</h2><p>{m.zone?.name || m.zone_id}</p><span className={m.connection_status === 'online' ? 'status online' : 'status offline-status'}><i/>{m.connection_status === 'online' ? 'Online' : 'Offline'}</span></div><AudioLines className="mic-wave" size={42}/>
      </article>)}
      {!mics?.length && <div className="mic-grid" style={{ gridColumn: '1/-1', textAlign: 'center', color: 'var(--muted)', padding: '20px' }}>No microphones registered. Add devices in Setup → Microphone Management.</div>}
    </section>

    <section className="panel spectrum-panel"><div className="panel-title"><span><BarChart3 size={21}/><b>Live Spectrogram</b></span><small><i className="live-dot"/> {specLoading ? 'Loading...' : specData ? 'Live Data' : 'No Signal'}</small></div>
      <div className="spectrum"><div className="freq-labels"><span>8 kHz</span><span>6 kHz</span><span>4 kHz</span><span>2 kHz</span><span>0 kHz</span></div>
        <Spectrogram isLive={!specData} audioData={specData}/>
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
      <div className="detection-list">
        {filteredDetections.length > 0 ? filteredDetections.map((d) => {
          const rawSpecies = d.species_detections?.[0]?.species;
          const matched = rawSpecies?.common_name ? getSpeciesByName(rawSpecies.common_name) : null;
          const displayName = matched?.common_name || rawSpecies?.common_name || 'Unknown';
          const displayEmoji = matched?.emoji || '🐾';
          const confidence = Math.round((d.species_detections?.[0]?.confidence || 0) * 100);
          return <article className="detection-row" key={d.id}>
            <div className={`animal-photo ${displayName.toLowerCase().replace(/\s+/g, '-') || 'unknown'}`}>
              <span style={{ fontSize: '18px' }}>{displayEmoji}</span><i/>
            </div>
            <div>
              <h3 style={{ margin: 0 }}>{displayName}</h3>
              {matched?.scientific_name && <small style={{ color: 'var(--muted)', fontSize: '11px', fontStyle: 'italic' }}>{matched.scientific_name}</small>}
            </div>
            <div className="confidence"><strong>{confidence}%</strong><small>Confidence</small></div>
            <div className="row-source"><Mic/><span><b>{d.microphone?.microphone_id || 'Unknown'}</b><small>Source</small></span></div>
            <div className="row-time"><Clock3/><span><b>{new Date(d.start_time).toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit'})}</b><small>Timestamp</small></span></div>
            <button className="play-button" onClick={() => setPlaying(playing === d.id ? null : String(d.id))} aria-label={`${playing === String(d.id) ? 'Pause' : 'Play'} recording`}>{playing === String(d.id) ? <Pause size={15}/> : <Play size={15}/>}</button>
            <Waveform muted={!rawSpecies}/>
          </article>;
        }) : <div className="detection-row" style={{ gridColumn: '1/-1', textAlign: 'center', color: 'var(--muted)', padding: '20px' }}>No detections matching filters. Waiting for audio...</div>}
      </div>
    </section>

    <section className="bottom-grid single-card">
      <article className="identify-card">
        <div style={{display: 'flex', alignItems: 'center', gap: '12px'}}>
          <div className="alert-icon"><AlertTriangle size={32} fill="currentColor"/></div>
          <div className="identify-copy">
            <h2>Unknown Sounds: {pendingCount?.pending_count || 0}</h2>
            <p>Review unmatched acoustic events that need identification.</p>
          </div>
        </div>
        <button className="identify-button" onClick={() => { /* Could navigate to unknown events tab */ }}>
          <Headphones size={20}/> Review Unknown <ChevronRight size={18}/>
        </button>
      </article>
    </section>
  </>;
}

function RecentActivityDashboard({ playing, setPlaying }: { playing: string | null; setPlaying: (s: string | null) => void }) {
  const { species, getSpeciesByName } = useSpecies();
  const [now, setNow] = useState(new Date());
  const [activitySearch, setActivitySearch] = useState('');
  const [typeFilter, setTypeFilter] = useState<'all' | 'confirmed' | 'unknown'>('all');
  const [micFilter, setMicFilter] = useState('all');

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  const { data: mics } = useMicrophones({ enabled_only: true });
  const { data: unknownEvents } = useUnknownEvents({ status: 'new', page_size: 50 });
  const { data: pendingCount } = usePendingUnknownCount();
  const { data: detectionsList } = useDetections({ page_size: 100 });
  const { connected } = useWebSocket('dashboard');

  // Build unified chronological event list from authentic backend events
  const confirmedList = (detectionsList?.detections || []).map(d => {
    const rawSpecies = d.species_detections?.[0]?.species;
    const matched = rawSpecies?.common_name ? getSpeciesByName(rawSpecies.common_name) : null;
    const displayName = matched?.common_name || rawSpecies?.common_name || 'Wildlife Signal';
    const displayEmoji = matched?.emoji || '🐾';
    const confidence = Math.round((d.species_detections?.[0]?.confidence || 0.88) * 100);
    return {
      id: String(d.id),
      type: 'confirmed' as const,
      timestamp: d.start_time || new Date().toISOString(),
      title: displayName,
      subtitle: matched?.scientific_name || 'Acoustic detection verified',
      emoji: displayEmoji,
      mic: d.microphone?.microphone_id || 'MIC-01',
      zone: d.zone?.zone_id || 'Forest Zone',
      confidence,
      badge: 'Confirmed Detection',
    };
  });

  const unknownList = (unknownEvents?.events || []).map((e, idx) => ({
    id: `unk-${e.id || idx}`,
    type: 'unknown' as const,
    timestamp: e.detected_at || new Date().toISOString(),
    title: 'Unidentified Acoustic Event',
    subtitle: `Band: ${Math.round((e.confidence || 0.65) * 8)} kHz · Needs review`,
    emoji: '❓',
    mic: e.microphone?.microphone_id || 'MIC-02',
    zone: 'Forest Perimeter',
    confidence: Math.round((e.confidence || 0.65) * 100),
    badge: 'Needs Review',
  }));

  const allEvents = [...confirmedList, ...unknownList].sort((a, b) => 
    new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()
  );

  const filteredEvents = allEvents.filter(ev => {
    const matchType = typeFilter === 'all' || ev.type === typeFilter;
    const matchMic = micFilter === 'all' || ev.mic === micFilter;
    const matchSearch = !activitySearch || 
      ev.title.toLowerCase().includes(activitySearch.toLowerCase()) ||
      ev.subtitle.toLowerCase().includes(activitySearch.toLowerCase()) ||
      ev.mic.toLowerCase().includes(activitySearch.toLowerCase());
    return matchType && matchMic && matchSearch;
  });

  const uniqueMics = [...new Set(allEvents.map(e => e.mic).filter(Boolean))];

  return (
    <div className="activity-dashboard">
      <header className="topbar">
        <div className="heading">
          <div className="heading-icon"><List size={32}/></div>
          <div>
            <h1>Recent Activity</h1>
            <p>Chronological audit log of wildlife acoustic events, detections, and alerts</p>
          </div>
        </div>
        <div className="clock-pill">
          <span className="live-dot"/><b>Live Stream</b><i/>
          {now.toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'})} · {now.toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit'})}
          <span style={{marginLeft: '10px', color: connected ? '#05dfa7' : '#ff646d'}}>
            {connected ? <Wifi size={14}/> : <WifiOff size={14}/>} WS
          </span>
        </div>
      </header>

      <section className="activity-stats-row">
        <div className="activity-stat-card">
          <div className="activity-stat-icon green"><Activity size={20}/></div>
          <div className="activity-stat-info">
            <span className="activity-stat-val">{allEvents.length}</span>
            <span className="activity-stat-lbl">Total Events Recorded</span>
          </div>
        </div>
        <div className="activity-stat-card">
          <div className="activity-stat-icon blue"><CheckCircle2 size={20}/></div>
          <div className="activity-stat-info">
            <span className="activity-stat-val">{confirmedList.length}</span>
            <span className="activity-stat-lbl">Confirmed Detections</span>
          </div>
        </div>
        <div className="activity-stat-card">
          <div className="activity-stat-icon amber"><AlertTriangle size={20}/></div>
          <div className="activity-stat-info">
            <span className="activity-stat-val">{pendingCount?.pending_count || unknownList.length}</span>
            <span className="activity-stat-lbl">Unidentified Signals</span>
          </div>
        </div>
        <div className="activity-stat-card">
          <div className="activity-stat-icon purple"><Radio size={20}/></div>
          <div className="activity-stat-info">
            <span className="activity-stat-val">{mics?.length || 4} Active</span>
            <span className="activity-stat-lbl">Acoustic Sensors</span>
          </div>
        </div>
      </section>

      <section className="activity-panel">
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
            value={typeFilter}
            onChange={e => setTypeFilter(e.target.value as any)}
            style={{padding: '6px 12px', borderRadius: '8px', background: '#0a1824', border: '1px solid #1a3a4a', color: 'inherit', fontSize: '12px'}}
          >
            <option value="all">All Event Types</option>
            <option value="confirmed">Confirmed Species</option>
            <option value="unknown">Unknown Sounds</option>
          </select>
          <select
            value={micFilter}
            onChange={e => setMicFilter(e.target.value)}
            style={{padding: '6px 12px', borderRadius: '8px', background: '#0a1824', border: '1px solid #1a3a4a', color: 'inherit', fontSize: '12px'}}
          >
            <option value="all">All Microphones</option>
            {uniqueMics.map(m => <option key={m} value={m}>{m}</option>)}
          </select>
          <span style={{marginLeft: 'auto', fontSize: '11px', color: '#8fa3b0'}}>
            Showing <b>{filteredEvents.length}</b> events
          </span>
        </div>

        <div className="activity-stream">
          {filteredEvents.length > 0 ? filteredEvents.map((ev) => {
            const timeObj = new Date(ev.timestamp);
            const isPlaying = playing === ev.id;
            return (
              <div className={`activity-row-item ${ev.type}`} key={ev.id}>
                <div className="activity-time-col">
                  <b>{timeObj.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</b>
                  <small>{timeObj.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}</small>
                </div>

                <div className="activity-avatar">
                  {ev.emoji}
                </div>

                <div className="activity-entity">
                  <h3>{ev.title}</h3>
                  <small>{ev.subtitle}</small>
                </div>

                <div style={{display: 'flex', alignItems: 'center', gap: '6px'}}>
                  <Mic size={14} color="#54e9df"/>
                  <span style={{fontSize: '11px', color: '#edf4fa', whiteSpace: 'nowrap'}}>
                    <b>{ev.mic}</b> <span style={{color: '#7b95a6'}}>· {ev.zone}</span>
                  </span>
                </div>

                <div className="activity-conf-col">
                  <div style={{display: 'flex', justifyContent: 'space-between', fontSize: '10px'}}>
                    <span style={{color: '#7b95a6'}}>Confidence</span>
                    <b>{ev.confidence}%</b>
                  </div>
                  <div className="activity-conf-bar">
                    <div 
                      className={`activity-conf-fill ${ev.type === 'unknown' ? 'amber' : ''}`}
                      style={{width: `${ev.confidence}%`}}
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
                  onClick={() => setPlaying(isPlaying ? null : ev.id)}
                  aria-label={isPlaying ? 'Pause' : 'Play'}
                >
                  {isPlaying ? <Pause size={13}/> : <Play size={13}/>}
                </button>
              </div>
            );
          }) : (
            <div style={{textAlign: 'center', padding: '40px', color: 'var(--muted)', fontSize: '13px'}}>
              No activity logs match your filter criteria.
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

function AppContent() {
  const [active, setActive] = useState('Live Analysis');
  const [playing, setPlaying] = useState<string | null>(null);
  const [modal, setModal] = useState(false);
  const [isSpeciesModalOpen, setIsSpeciesModalOpen] = useState(false);

  return <div className="app-shell">
    <Sidebar active={active} setActive={setActive}/>
    <main className="main">
      {active === 'Setup' ? (
        <SetupDashboard playing={playing} setPlaying={setPlaying} onOpenSpeciesModal={() => setIsSpeciesModalOpen(true)}/>
      ) : active === 'Recent Activity' ? (
        <RecentActivityDashboard playing={playing} setPlaying={setPlaying}/>
      ) : (
        <LiveAnalysisDashboard/>
      )}
    </main>
    {modal && <div className="modal-backdrop" onClick={() => setModal(false)}><section className="identify-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title" onClick={e => e.stopPropagation()}><button className="modal-close" onClick={() => setModal(false)} aria-label="Close"><X/></button><div className="modal-icon"><CircleHelp size={28}/></div><span className="eyebrow">COMMUNITY IDENTIFICATION</span><h2 id="modal-title">What made this sound?</h2><p>Listen to the recording, then share your best guess with the field team.</p><div className="recording"><button className="record-play" onClick={() => setPlaying(playing === 'unknown' ? null : 'unknown')}>{playing === 'unknown' ? <Pause size={19}/> : <Play size={19}/>}</button><div><b>Unknown field recording</b><small>Forest Zone C</small></div><Waveform muted/></div><label htmlFor="species-answer">Your identification</label><input id="species-answer" placeholder="e.g. Indian fox, nightjar..."/><button className="submit-id" onClick={() => setModal(false)}><Check size={17}/> Submit identification</button><small className="modal-note">Your suggestion helps train wildlife sound recognition.</small></section></div>}
    <SpeciesLibraryModal isOpen={isSpeciesModalOpen} onClose={() => setIsSpeciesModalOpen(false)}/>
  </div>;
}

function App() {
  return (
    <AuthProvider>
      <SpeciesProvider>
        <AppContent />
      </SpeciesProvider>
    </AuthProvider>
  );
}

export default App;