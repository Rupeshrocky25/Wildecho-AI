import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity, AlertTriangle, ArrowRight, AudioLines, BarChart3, BookOpen, BrainCircuit, Bird,
  Check, CheckCircle2, ChevronRight, CircleHelp, CircleDot, Clock3, CloudUpload,
  Headphones, Leaf, List, Mic, Pause, PawPrint, Play, Radio, Settings2, Target, Volume2, X,
} from 'lucide-react';
import './styles.css';

const detections = [
  { name: 'Indian Peafowl', confidence: 83, mic: 'MIC-01', time: '03:40:12', emoji: '🦚', image: 'peafowl', frequency: 0.7 },
  { name: 'Asian Koel', confidence: 87, mic: 'MIC-01', time: '03:40:18', emoji: '🐦‍⬛', image: 'koel', frequency: 0.5 },
  { name: 'Spotted Deer', confidence: 80, mic: 'MIC-02', time: '03:40:24', emoji: '🦌', image: 'deer', frequency: 0.6 },
  { name: 'Unknown Species', confidence: 22, mic: 'MIC-03', time: '03:40:30', emoji: '🦌', image: 'unknown', frequency: 0.95, unknown: true },
];
const mics = [
  { id: 'MIC-01', zone: 'Forest Zone A', on: true },
  { id: 'MIC-02', zone: 'Forest Zone B', on: true },
  { id: 'MIC-03', zone: 'Forest Zone C', on: true },
  { id: 'MIC-04', zone: 'Forest Zone D', on: false },
];

function Spectrogram() {
  const canvas = useRef(null);
  useEffect(() => {
    const el = canvas.current; const ctx = el.getContext('2d'); let raf; let tick = 0;
    const paint = () => {
      const w = el.width = el.clientWidth * devicePixelRatio;
      const h = el.height = el.clientHeight * devicePixelRatio;
      ctx.scale(devicePixelRatio, devicePixelRatio);
      const cw = el.clientWidth, ch = el.clientHeight;
      ctx.fillStyle = '#07142a'; ctx.fillRect(0, 0, cw, ch);
      const rows = 62, cols = 220;
      for (let x = 0; x < cols; x++) {
        const xx = x * cw / cols; const broad = Math.sin(x * .15 + tick * .008) * .16;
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
      ctx.setTransform(1, 0, 0, 1, 0, 0); tick++; raf = requestAnimationFrame(paint);
    };
    paint(); return () => cancelAnimationFrame(raf);
  }, []);
  return <canvas ref={canvas} className="spectrogram-canvas" aria-label="Live audio spectrogram" />;
}

function Waveform({ muted = false }) {
  return <div className={`waveform${muted ? ' muted' : ''}`} aria-label="Audio waveform">
    {Array.from({ length: 34 }, (_, i) => <i key={i} style={{ '--i': i, '--h': `${18 + (Math.sin(i * 2.18) * .5 + .5) * (i > 25 ? 15 : 39)}px` }} />)}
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

function Sidebar({ active, setActive }) {
  return <aside className="sidebar">
    <div className="brand"><div className="brand-mark"><Leaf size={45} strokeWidth={1.7}/><span className="mark-dot"/></div>
      <strong>WildEcho AI</strong><span>Wildlife Acoustic<br/>Intelligence</span></div>
    <nav className="side-nav" aria-label="Main navigation">
      <button className={active === 'Setup' ? 'nav-item selected' : 'nav-item'} onClick={() => setActive('Setup')}><Settings2/><span><b>Setup</b><small>Analyse &amp; Learn</small></span></button>
      <button className={active === 'Live Analysis' ? 'nav-item selected' : 'nav-item'} onClick={() => setActive('Live Analysis')}><AudioLines/><span><b>Live Analysis</b><small>Monitor Wildlife</small></span></button>
    </nav>
    <div className="side-forest"><ForestArt/><div className="forest-shade"/></div>
    <div className="side-foot"><span className="live-dot"/> Ecosystem monitoring <span>●</span></div>
  </aside>;
}

const patterns = [
  { name: 'Pattern Group A', count: 145, species: 'Indian Peafowl', emoji: '🦚', tone: 'green' },
  { name: 'Pattern Group B', count: 62, species: 'Asian Koel', emoji: '🐦‍⬛', tone: 'blue' },
  { name: 'Pattern Group C', count: 46, species: 'Unknown Pattern', emoji: '?', tone: 'amber' },
];
const species = [
  { name: 'Tiger', emoji: '🐅', color: 'tiger' }, { name: 'Elephant', emoji: '🐘', color: 'elephant' },
  { name: 'Peafowl', emoji: '🦚', color: 'peafowl' }, { name: 'Hornbill', emoji: '🦜', color: 'hornbill' },
  { name: 'Deer', emoji: '🦌', color: 'deer' }, { name: 'Leopard', emoji: '🐆', color: 'leopard' },
];

function SetupDashboard({ setPlaying, playing }) {
  const [mode, setMode] = useState('upload');
  const [file, setFile] = useState(null);
  const [progress, setProgress] = useState(78);
  const [speciesOffset, setSpeciesOffset] = useState(0);
  const [liveError, setLiveError] = useState('');
  const inputRef = useRef(null);
  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const tickRef = useRef(null);
  useEffect(() => () => {
    clearInterval(tickRef.current);
    const stream = streamRef.current;
    streamRef.current = null;
    recorderRef.current?.stop();
    stream?.getTracks().forEach(track => track.stop());
  }, []);
  useEffect(() => {
    if (!file) return undefined;
    setProgress(8);
    let value = 8;
    tickRef.current = setInterval(() => {
      value = Math.min(100, value + 7 + Math.random() * 12);
      setProgress(Math.round(value));
      if (value >= 100) clearInterval(tickRef.current);
    }, 480);
    return () => clearInterval(tickRef.current);
  }, [file]);
  const handleFile = fileList => {
    const next = fileList?.[0];
    if (next) { setFile(next); setMode('upload'); }
  };
  const handleLiveAudio = async () => {
    if (mode === 'live') {
      recorderRef.current?.stop();
      streamRef.current?.getTracks().forEach(track => track.stop());
      streamRef.current = null;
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
  const visibleSpecies = Array.from({ length: 6 }, (_, i) => species[(i + speciesOffset) % species.length]);
  const completed = file && progress >= 100;
  return <>
    <header className="setup-header"><div className="setup-heading"><div className="setup-heading-icon"><AudioLines size={39}/></div><div><h1>Setup &amp; Training</h1><p>Upload recordings, discover species and build the sound library</p></div></div><AudioLines className="setup-header-wave" size={45}/><div className="header-swoosh"/></header>
    <div className="setup-content">
      <section className="setup-workspace">
        <div className="mode-switch" role="tablist" aria-label="Audio input mode">
          <button className={mode === 'upload' ? 'mode-button selected' : 'mode-button'} onClick={() => { setMode('upload'); }}><CloudUpload size={24}/>{file ? 'Upload Another' : 'Upload Audio'}</button>
          <button className={mode === 'live' ? 'mode-button selected' : 'mode-button'} onClick={handleLiveAudio}><Mic size={24}/>{mode === 'live' ? 'Stop Live Audio' : 'Live Audio'}</button>
        </div>
        {mode === 'upload' ? <div className={`drop-zone${file ? ' has-file' : ''}`} role="button" tabIndex={0} onClick={() => inputRef.current?.click()} onKeyDown={e => e.key === 'Enter' && inputRef.current?.click()} onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); handleFile(e.dataTransfer.files); }}>
          <input ref={inputRef} type="file" accept="audio/wav,audio/flac,audio/mpeg,.wav,.flac,.mp3,.ogg,.m4a" onChange={e => handleFile(e.target.files)} hidden/>
          <CloudUpload className="drop-icon" size={60}/><strong>{file ? file.name : 'Drag & drop your audio file here'}</strong><b>{file ? `${(file.size / (1024 * 1024)).toFixed(1)} MB · ${completed ? 'Analysis complete' : 'Click to choose another file'}` : 'or click to browse'}</b><small>Supported formats: WAV, FLAC, MP3 <i>•</i> Max size: 2GB</small>
        </div> : <div className="drop-zone live-recording"><span className="recording-orb"><Radio size={36}/></span><strong>Listening for wildlife sounds</strong><b>Live microphone capture is active</b><small><i className="live-dot"/> Recording · click “Stop Live Audio” to finish</small></div>}
        {liveError && <div className="live-error" role="alert">{liveError}</div>}
      </section>
      <section className="analysis-card"><div className="setup-section-heading"><h2>Analysis in Progress...</h2><span className="connection-mark"><Activity size={17}/></span></div><div className="analysis-body"><div className="progress-ring" style={{ '--progress': `${progress}%` }}><span>{progress}%</span></div><div className="analysis-steps">
        {['Processing audio', 'Detecting sound patterns', 'Classifying species', 'Building library...'].map((step, i) => {
          const done = completed || progress >= [20, 45, 70, 100][i];
          const current = !completed && !done && progress >= [0, 20, 45, 70][i];
          return <div className={`analysis-step${done ? ' done' : ''}${current ? ' current' : ''}`} key={step}>{done ? <CheckCircle2/> : current ? <CircleDot/> : <span className="step-empty"/>}<b>{done ? step.replace('...', '') : step}</b></div>;
        })}
      </div></div><div className="analysis-caption">{file ? (completed ? 'Your recording has been added to the sound library.' : `Analyzing ${file.name}`) : 'Ready for an audio recording'}</div></section>
      <section className="patterns-section">
        <div className="setup-section-heading patterns-heading"><h2><AudioLines/>Discovered Sound Patterns</h2><span className="event-count">{file && completed ? '244' : '243'} events → 6 groups</span></div>
        <div className="pattern-grid">{patterns.map((p, i) => <article className="pattern-card" key={p.name}><div className="pattern-card-head"><b>{p.name}</b><span className={`pattern-count ${p.tone}`}>{file && completed && i === 0 ? '146' : p.count}x</span></div><div className={`pattern-spectro spec-${i}`}/><div className="pattern-actions"><button className="pattern-play" onClick={() => setPlaying(playing === p.name ? null : p.name)} aria-label={`${playing === p.name ? 'Pause' : 'Play'} ${p.name}`}>{playing === p.name ? <Pause size={16}/> : <Play size={16}/>}</button><Waveform muted={i === 2}/><button className="listen-button" onClick={() => setPlaying(playing === p.name ? null : p.name)}>{playing === p.name ? 'Playing' : 'Listen'}</button></div><div className="pattern-species"><span>{i === 2 ? '?' : p.emoji}</span><span>Likely: {p.species}</span></div></article>)}</div>
      </section>
      <section className="library-section" id="species-library"><div className="setup-section-heading library-heading"><h2><PawPrint/>Species Library</h2><span className="event-count">128 Species</span></div><div className="species-strip">{visibleSpecies.map((s, i) => <div className="species-item" key={`${s.name}-${i}`}><div className={`species-thumb ${s.color}`}>{s.emoji}</div><b>{s.name}</b></div>)}<button className="species-next" aria-label="Show more species" onClick={() => setSpeciesOffset((speciesOffset + 1) % species.length)}><ArrowRight/></button></div></section>
      <aside className="model-card"><div className="setup-section-heading"><h2><BrainCircuit/>Model Status</h2></div><div className="model-status"><div><span className="model-ok"><Check size={20}/></span><b>Up to Date</b></div><p>v2.1.0 · 98.7% Accuracy</p><BrainCircuit className="model-brain" size={89}/></div><button className="view-library" onClick={() => document.querySelector('#species-library')?.scrollIntoView({ behavior: 'smooth', block: 'center' })}><BookOpen size={19}/><b>View Library</b><ArrowRight size={18}/></button></aside>
      <aside className="tip-card"><span>💡</span><p><b>Tip: Upload high-quality recordings</b><br/>for better species recognition accuracy.</p></aside>
    </div>
  </>;
}

function App() {
  const [active, setActive] = useState('Live Analysis');
  const [playing, setPlaying] = useState(null);
  const [modal, setModal] = useState(false);
  const [query, setQuery] = useState('');
  const [now, setNow] = useState(new Date());
  useEffect(() => { const id = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(id); }, []);
  const shown = detections.filter(d => d.name.toLowerCase().includes(query.toLowerCase()));
  return <div className="app-shell"><Sidebar active={active} setActive={setActive}/>
    <main className="main">
      {active === 'Setup' ? <SetupDashboard playing={playing} setPlaying={setPlaying}/> : <>
      <header className="topbar"><div className="heading"><div className="heading-icon"><AudioLines size={39}/></div><div><h1>{active}</h1><p>Real-time monitoring of wildlife sounds in your environment</p></div></div>
        <div className="clock-pill"><span className="live-dot"/><b>Live</b><i/>{now.toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'})} · {now.toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit'})}</div>
      </header>

      <section className="mic-grid" aria-label="Microphone status">{mics.map(m => <article className={`mic-card${m.on ? '' : ' offline'}`} key={m.id}>
        <div className="mic-bubble"><Mic size={25}/></div><div className="mic-info"><h2>{m.id}</h2><p>{m.zone}</p><span className={m.on ? 'status online' : 'status offline-status'}><i/>{m.on ? 'Online' : 'Offline'}</span></div><AudioLines className="mic-wave" size={42}/>
      </article>)}</section>

      <section className="panel spectrum-panel"><div className="panel-title"><span><BarChart3 size={21}/><b>Live Spectrogram</b></span><small><i className="live-dot"/> Live Stream</small></div>
        <div className="spectrum"><div className="freq-labels"><span>8 kHz</span><span>6 kHz</span><span>4 kHz</span><span>2 kHz</span><span>0 kHz</span></div><Spectrogram/></div>
      </section>

      <section className="panel detections-panel"><div className="panel-title detection-heading"><span><Target size={23}/><b>Current Detections</b></span><small><BarChart3 size={16}/> Real-time Results</small></div>
        <div className="detection-list">{shown.map((d, i) => <article className={`detection-row${d.unknown ? ' uncertain' : ''}`} key={d.name}>
          <div className={`animal-photo ${d.image}`}><span>{d.emoji}</span><i/></div><h3>{d.name}</h3>
          <div className="confidence"><strong>{d.confidence}%</strong><small>Confidence</small></div>
          <div className="row-source"><Mic/><span><b>{d.mic}</b><small>Source</small></span></div>
          <div className="row-time"><Clock3/><span><b>{d.time} PM</b><small>Timestamp</small></span></div>
          <button className="play-button" onClick={() => setPlaying(playing === d.name ? null : d.name)} aria-label={`${playing === d.name ? 'Pause' : 'Play'} ${d.name} recording`}>{playing === d.name ? <Pause size={15}/> : <Play size={15}/>}</button><Waveform muted={d.unknown}/>
        </article>)}</div>
      </section>

      <section className="bottom-grid"><article className="identify-card"><div className="alert-icon"><AlertTriangle size={32} fill="currentColor"/></div><div className="identify-copy"><h2>Unknown Sound Identified?</h2><p>Listen to the audio and help us identify this sound.</p></div><button className="identify-button" onClick={() => setModal(true)}><Headphones size={20}/> Listen &amp; Identify <ChevronRight size={18}/></button></article>
        <article className="panel activity-card"><div className="panel-title"><span><List size={19}/><b>Recent Activity</b></span><button onClick={() => setQuery(query ? '' : 'deer')}>{query ? 'Show all' : 'View All'} <ArrowRight size={16}/></button></div>
          <div className="activity-item"><i className="live-dot"/><time>03:40:30 PM</time><span>Unknown Species detected (22%) – MIC-03</span></div><div className="activity-item"><i className="live-dot"/><time>03:40:24 PM</time><span>Spotted Deer detected (80%) – MIC-02</span></div></article>
      </section>
      </>}
    </main>
    {modal && <div className="modal-backdrop" onClick={() => setModal(false)}><section className="identify-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title" onClick={e => e.stopPropagation()}><button className="modal-close" onClick={() => setModal(false)} aria-label="Close"><X/></button><div className="modal-icon"><CircleHelp size={28}/></div><span className="eyebrow">COMMUNITY IDENTIFICATION</span><h2 id="modal-title">What made this sound?</h2><p>Listen to the recording from MIC-03, then share your best guess with the field team.</p><div className="recording"><button className="record-play" onClick={() => setPlaying(playing === 'unknown' ? null : 'unknown')}>{playing === 'unknown' ? <Pause size={19}/> : <Play size={19}/>}</button><div><b>Unknown field recording</b><small>03:40:30 PM · Forest Zone C</small></div><Waveform muted/></div><label htmlFor="species-answer">Your identification</label><input id="species-answer" placeholder="e.g. Indian fox, nightjar..."/><button className="submit-id" onClick={() => setModal(false)}><Check size={17}/> Submit identification</button><small className="modal-note">Your suggestion helps train wildlife sound recognition.</small></section></div>}
  </div>;
}

createRoot(document.getElementById('root')).render(<React.StrictMode><App/></React.StrictMode>);
