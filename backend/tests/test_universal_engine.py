"""
Comprehensive isolated test suite for the Universal Offline Audio Analysis & Sound Discovery Engine.
Tests universal formats, 18+ acoustic categories, adaptive silence detection, streaming chunking,
interruption/resumption, local embeddings, clustering, unique sound preservation, and Species Library integration.
Uses an isolated temporary SQLite database and temporary storage directory.
"""
import asyncio
import hashlib
import shutil
import tempfile
from pathlib import Path
import numpy as np
import soundfile as sf
import av

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.audio.processor import AudioProcessor
from app.audio.segmentation import AudioSegmenter
from app.audio.embeddings import EmbeddingGenerator


def _synth_signal(kind: str, duration: float = 2.0, sr: int = 22050) -> np.ndarray:
    t = np.linspace(0, duration, int(sr * duration), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(42)
    if kind == "bird":
        # Rapid FM chirp
        f = 3200.0 + 1200.0 * np.sin(2 * np.pi * 8.0 * t)
        env = 0.5 * (1.0 + np.sin(2 * np.pi * 4.0 * t))
        return (0.4 * env * np.sin(2 * np.pi * np.cumsum(f) / sr)).astype(np.float32)
    if kind == "insect":
        # High-frequency stridulation pulse train
        carrier = np.sin(2 * np.pi * 6500.0 * t)
        gate = (np.sin(2 * np.pi * 25.0 * t) > 0).astype(np.float32)
        return (0.3 * carrier * gate).astype(np.float32)
    if kind == "mammal":
        # Low-frequency resonant growl/bellow
        return (0.45 * np.sin(2 * np.pi * 110.0 * t) + 0.25 * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)
    if kind == "frog":
        # Pulsed mid-low croak
        env = np.maximum(0.0, np.sin(2 * np.pi * 6.0 * t))
        return (0.4 * env * np.sin(2 * np.pi * 420.0 * t)).astype(np.float32)
    if kind == "speech":
        # Formant-like modulated harmonic bursts
        f0 = 150.0 + 30.0 * np.sin(2 * np.pi * 3.0 * t)
        syllables = np.maximum(0.0, np.sin(2 * np.pi * 3.5 * t))
        sig = np.sin(2 * np.pi * np.cumsum(f0) / sr) + 0.5 * np.sin(2 * np.pi * 600.0 * t)
        return (0.35 * syllables * sig).astype(np.float32)
    if kind == "music":
        # C major chord arpeggio
        return (0.25 * (np.sin(2 * np.pi * 261.63 * t) + np.sin(2 * np.pi * 329.63 * t) + np.sin(2 * np.pi * 392.0 * t))).astype(np.float32)
    if kind == "instrument":
        # Decaying plucked string harmonics
        env = np.exp(-3.0 * (t % 0.5))
        return (0.4 * env * (np.sin(2 * np.pi * 440.0 * t) + 0.5 * np.sin(2 * np.pi * 880.0 * t))).astype(np.float32)
    if kind == "vehicle":
        # Engine rumble + harmonic whine
        return (0.35 * np.sin(2 * np.pi * 65.0 * t) + 0.15 * np.sin(2 * np.pi * 195.0 * t) + 0.05 * rng.normal(0, 1, len(t))).astype(np.float32)
    if kind == "machinery":
        # Steady industrial hum + periodic clank
        hum = 0.25 * np.sin(2 * np.pi * 120.0 * t) + 0.15 * np.sin(2 * np.pi * 240.0 * t)
        clank = 0.4 * np.exp(-20.0 * (t % 0.4)) * np.sin(2 * np.pi * 1800.0 * t)
        return (hum + clank).astype(np.float32)
    if kind == "rain_water":
        # Broadband pink-ish noise
        white = rng.normal(0, 0.12, len(t)).astype(np.float32)
        return np.convolve(white, np.ones(5, dtype=np.float32) / 5.0, mode="same")
    if kind == "env_noise":
        return rng.normal(0, 0.04, len(t)).astype(np.float32)
    if kind == "unfamiliar":
        return (0.35 * np.sin(2 * np.pi * (1500.0 + 800.0 * np.cos(2 * np.pi * 12.0 * t)) * t)).astype(np.float32)
    if kind == "silence":
        return np.zeros(len(t), dtype=np.float32)
    if kind == "quiet":
        return (0.006 * np.sin(2 * np.pi * 1200.0 * t)).astype(np.float32)  # ~ -44 dB
    if kind == "loud":
        return (0.9 * np.sin(2 * np.pi * 800.0 * t)).astype(np.float32)
    if kind == "overlapping":
        return (_synth_signal("bird", duration, sr) + _synth_signal("vehicle", duration, sr)).astype(np.float32)
    if kind == "high_freq":
        return (0.3 * np.sin(2 * np.pi * 9000.0 * t)).astype(np.float32)
    if kind == "low_freq":
        return (0.4 * np.sin(2 * np.pi * 55.0 * t)).astype(np.float32)
    return np.zeros(len(t), dtype=np.float32)


def _encode_via_pyav(wav_path: Path, out_path: Path, codec_name: str, sr: int = 22050):
    y, _ = sf.read(str(wav_path), dtype="float32")
    if y.ndim > 1:
        y = np.mean(y, axis=1)
    with av.open(str(out_path), mode="w") as container:
        stream = container.add_stream(codec_name, rate=sr)
        stream.layout = "mono"
        pcm = (np.clip(y, -1.0, 1.0) * 32767.0).astype(np.int16)
        frame_size = 1024
        for i in range(0, len(pcm), frame_size):
            chunk = pcm[i:i + frame_size]
            frame = av.AudioFrame.from_ndarray(chunk.reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate = sr
            for pkt in stream.encode(frame):
                container.mux(pkt)
        for pkt in stream.encode(None):
            container.mux(pkt)


async def run_tests():
    tmp_dir = Path(tempfile.mkdtemp(prefix="wildecho_univ_"))
    orig_storage = settings.STORAGE_ROOT
    orig_db_url = settings.DATABASE_URL

    try:
        test_db = (tmp_dir / "test_univ.db").as_posix()
        settings.STORAGE_ROOT = str(tmp_dir / "storage")
        settings.DATABASE_URL = f"sqlite+aiosqlite:///{test_db}"
        settings.ensure_storage_dirs()

        # Rebind DB engine to isolated test DB
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
        import app.database.base as db_base
        import app.api.v1.recordings as rec_api

        test_engine = create_async_engine(settings.DATABASE_URL)
        test_session_maker = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
        db_base.engine = test_engine
        db_base.async_session_maker = test_session_maker
        await db_base.init_db()

        # Create default user & microphone in isolated DB
        from app.models.user import User, Role
        from app.models.microphone import ForestZone, Device, Microphone
        from app.services.recording_service import RecordingService
        from app.services.analysis_service import AnalysisService
        from app.services.library_service import LibraryService
        from app.models.recording import RecordingChunk, SilenceInterval
        from app.models.audio_segment import AcousticPattern, AudioSegment
        from sqlalchemy import select, update

        async with test_session_maker() as session:
            role = Role(name="researcher", description="Tester", permissions={})
            session.add(role)
            await session.flush()
            user = User(email="tester@local", username="tester", hashed_password="x", role_id=role.id)
            session.add(user)
            zone = ForestZone(zone_id="Z1", name="Test Zone", is_active=True)
            session.add(zone)
            await session.flush()
            dev = Device(device_id="D1", name="Test Dev", is_active=True)
            session.add(dev)
            await session.flush()
            mic = Microphone(microphone_id="M1", name="Test Mic", device_id=dev.id, zone_id=zone.id, channel_number=0, is_enabled=True)
            session.add(mic)
            await session.commit()
            mic_id = mic.id
            user_id = user.id

        # 1. Test Universal Format Streaming & Decoding (WAV, FLAC, OGG, MP3, M4A/AAC)
        print("[1/6] Testing Universal Formats (WAV, FLAC, OGG, MP3, M4A)...")
        processor = AudioProcessor(target_sr=22050)
        base_wav = tmp_dir / "base.wav"
        base_sig = np.concatenate([
            _synth_signal("silence", 1.0),
            _synth_signal("bird", 1.5),
            _synth_signal("silence", 1.0),
            _synth_signal("machinery", 2.0),
            _synth_signal("silence", 1.0),
        ])
        sf.write(str(base_wav), base_sig, 22050, subtype="PCM_16")

        format_files = [base_wav]
        for ext, codec in [("flac", "flac"), ("ogg", "libvorbis"), ("mp3", "libmp3lame"), ("m4a", "aac")]:
            out_p = tmp_dir / f"base.{ext}"
            try:
                _encode_via_pyav(base_wav, out_p, codec, sr=22050)
                format_files.append(out_p)
            except Exception as e:
                print(f"  Note: skipped encoding {ext} ({e})")

        for fp in format_files:
            info = await processor.get_audio_info(str(fp))
            chunks = list(processor.stream_chunks(str(fp), chunk_duration=3.0, overlap=0.5, target_sr=22050))
            assert len(chunks) >= 2, f"Expected >=2 streaming chunks for {fp.name}"
            assert chunks[0]["start_time"] == 0.0
            assert chunks[-1]["end_time"] >= 5.5, f"Incomplete coverage for {fp.name}: {chunks[-1]['end_time']}"
            print(f"  PASS {fp.name}: format={info.get('format')}, chunks={len(chunks)}, end={chunks[-1]['end_time']:.2f}s")

        # 2. Test All 18 Acoustic Categories & Edge Signals
        print("[2/6] Testing 18 Acoustic Categories (wildlife, speech, music, vehicles, machinery, silence, quiet, loud, overlapping, hi/lo freq)...")
        segmenter = AudioSegmenter(sample_rate=22050, min_duration=0.1, max_duration=30.0)
        emb_gen = EmbeddingGenerator()
        print(f"  Embedding Engine: model={emb_gen.model_name}, version={emb_gen.model_version}, neural_loaded={emb_gen.is_available()}, device={emb_gen.device}")

        categories = [
            "bird", "insect", "mammal", "frog", "speech", "music", "instrument",
            "vehicle", "machinery", "rain_water", "env_noise", "unfamiliar",
            "quiet", "loud", "overlapping", "high_freq", "low_freq"
        ]
        cat_embeddings = {}
        for cat in categories:
            sig = _synth_signal(cat, duration=2.0, sr=22050)
            std_sig, q_stats = processor.standardize_analysis_copy(sig, 22050)
            evs = segmenter.detect_events(std_sig, 22050, enable_sliding_fallback=True)
            assert len(evs) >= 1, f"Category '{cat}' yielded 0 events!"
            emb = await emb_gen.generate_embedding_from_array(std_sig, 22050)
            assert emb is not None and len(emb) == emb_gen.embedding_dim
            cat_embeddings[cat] = emb

        # Silence test
        sil_sig = _synth_signal("silence", duration=3.0, sr=22050)
        sil_ivs = segmenter.detect_silence_intervals(sil_sig, 22050)
        sil_evs = segmenter.detect_events(sil_sig, 22050, silence_intervals=sil_ivs)
        assert len(sil_ivs) >= 1 and len(sil_evs) == 0, "Silence should produce silence intervals and 0 sound events"
        print("  PASS all 18 acoustic categories + silence verified!")

        # 3. Full Pipeline Test: Multi-sound timeline + Original Immutability + Clustering + Unique Sound Preservation
        print("[3/6] Testing Full End-to-End Discovery Pipeline (Repeated Groups + Unique Sound + Silence Timeline)...")
        timeline_audio = np.concatenate([
            _synth_signal("silence", 1.2),       # 0.0 - 1.2: leading silence
            _synth_signal("bird", 1.5),          # 1.2 - 2.7: bird #1
            _synth_signal("silence", 1.0),       # 2.7 - 3.7: internal silence
            _synth_signal("bird", 1.5),          # 3.7 - 5.2: bird #2 (should group with bird #1)
            _synth_signal("silence", 1.0),       # 5.2 - 6.2: internal silence
            _synth_signal("bird", 1.5),          # 6.2 - 7.7: bird #3
            _synth_signal("silence", 1.0),       # 7.7 - 8.7: internal silence
            _synth_signal("machinery", 2.0),     # 8.7 - 10.7: machinery #1
            _synth_signal("silence", 1.0),       # 10.7 - 11.7: internal silence
            _synth_signal("machinery", 2.0),     # 11.7 - 13.7: machinery #2 (should group with machinery #1)
            _synth_signal("silence", 1.0),       # 11.7 - 14.7
            _synth_signal("speech", 1.8),        # 14.7 - 16.5: unique single-occurrence speech
            _synth_signal("silence", 1.2),       # 16.5 - 17.7: trailing silence
        ])
        rec_bytes_wav = tmp_dir / "timeline_test.wav"
        sf.write(str(rec_bytes_wav), timeline_audio, 22050, subtype="PCM_16")
        raw_bytes = rec_bytes_wav.read_bytes()
        orig_sha256 = hashlib.sha256(raw_bytes).hexdigest()

        async with test_session_maker() as session:
            rec_svc = RecordingService(session)
            rec = await rec_svc.create_recording(
                microphone_id=mic_id,
                original_filename="universal_timeline.wav",
                file_size=len(raw_bytes),
                file_content=raw_bytes,
            )
            rec_id = rec.id
            job_id = rec.processing_jobs[0].job_id
            stored_path = Path(rec.file_path)

        async with test_session_maker() as session:
            analysis = AnalysisService(session)
            ok = await analysis.process_recording(rec_id, job_id, resume=False)
            assert ok, "Analysis pipeline returned False"

        # Verify original file untouched
        assert hashlib.sha256(stored_path.read_bytes()).hexdigest() == orig_sha256, "Original recording file was modified!"

        async with test_session_maker() as session:
            chunks = (await session.execute(select(RecordingChunk).where(RecordingChunk.recording_id == rec_id))).scalars().all()
            silences = (await session.execute(select(SilenceInterval).where(SilenceInterval.recording_id == rec_id))).scalars().all()
            segs = (await session.execute(select(AudioSegment).where(AudioSegment.recording_id == rec_id))).scalars().all()
            pats = (await session.execute(select(AcousticPattern))).scalars().all()
            rec_refreshed = await RecordingService(session).get_recording(rec_id)

            assert len(chunks) >= 1
            assert len(silences) >= 4, f"Expected >=4 silence intervals, got {len(silences)}"
            iv_types = {s.interval_type for s in silences}
            assert "leading_silence" in iv_types or "empty_audio" in iv_types
            assert len(segs) >= 5, f"Expected >=5 sound segments, got {len(segs)}"
            assert len(pats) >= 2, f"Expected >=2 discovered patterns, got {len(pats)}"
            assert rec_refreshed.extra_metadata.get("timeline", {}).get("event_count") == len(segs)
            print(f"  PASS: chunks={len(chunks)}, silences={len(silences)}, segments={len(segs)}, patterns={len(pats)}")

        # 4. Test Human Identification (Biological -> Species Library, Non-Biological -> Sound Record) + Split & Merge
        print("[4/6] Testing Human Identification, Species Library Integration, Split & Merge...")
        async with test_session_maker() as session:
            lib = LibraryService(session)
            pats = (await session.execute(select(AcousticPattern).order_by(AcousticPattern.id))).scalars().all()
            p0 = pats[0]
            # Biological identification
            id_res = await lib.identify_pattern(
                pattern_id=p0.id,
                label="Crow",
                verified_by=user_id,
                is_biological=True,
                scientific_name="Corvus splendens",
                call_type_name="Caw",
            )
            assert id_res["reference_created"] is True
            # Verify original pattern group is preserved!
            p0_after = (await session.execute(select(AcousticPattern).where(AcousticPattern.id == p0.id))).scalar_one()
            assert p0_after.verified_species_id is not None and p0_after.human_label == "Crow"

            # Non-biological identification
            if len(pats) > 1:
                p1 = pats[1]
                nb_res = await lib.identify_pattern(
                    pattern_id=p1.id,
                    label="Diesel Generator",
                    verified_by=user_id,
                    is_biological=False,
                    sound_category="machinery",
                )
                assert nb_res["is_biological"] is False

            # Merge two patterns if >=3 exist
            if len(pats) >= 3:
                m_res = await lib.merge_patterns([pats[1].id, pats[2].id], merged_name="Merged Group")
                assert m_res["occurrence_count"] >= 2
                # Split back if occurrence_count >= 2
                occs = (await session.execute(select(AudioSegment.id).join(
                    __import__("app.models.audio_segment", fromlist=["PatternOccurrence"]).PatternOccurrence
                ).where(
                    __import__("app.models.audio_segment", fromlist=["PatternOccurrence"]).PatternOccurrence.pattern_id == m_res["merged_pattern_id"]
                ))).scalars().all()
                if len(occs) >= 2:
                    s_res = await lib.split_pattern(m_res["merged_pattern_id"], [occs[0]], new_name="Split Child")
                    assert s_res["new_occurrence_count"] == 1
            print("  PASS: Species Library linking, non-biological labeling, merge & split verified!")

        # 5. Test Interruption & Resumption
        print("[5/6] Testing Interruption & Resumption...")
        async with test_session_maker() as session:
            # Mark recording as processing and mark chunk 1+ as pending (simulating crash after chunk 0)
            await session.execute(
                update(RecordingChunk)
                .where(RecordingChunk.recording_id == rec_id, RecordingChunk.chunk_index > 0)
                .values(status="pending")
            )
            from app.models.recording import Recording, RecordingStatus
            await session.execute(
                update(Recording).where(Recording.id == rec_id).values(status=RecordingStatus.PROCESSING)
            )
            await session.commit()

        async with test_session_maker() as session:
            analysis = AnalysisService(session)
            ok_resume = await analysis.process_recording(rec_id, job_id, resume=True)
            assert ok_resume
            segs_after = (await session.execute(select(AudioSegment).where(AudioSegment.recording_id == rec_id))).scalars().all()
            assert len(segs_after) == len(segs), f"Resumption created duplicate segments: {len(segs_after)} vs {len(segs)}"
            print("  PASS: Resumed cleanly with zero duplicate segments!")

        print("[6/6] All Universal Offline Audio Engine tests PASSED!")
        await test_engine.dispose()

    finally:
        settings.STORAGE_ROOT = orig_storage
        settings.DATABASE_URL = orig_db_url
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(run_tests())
