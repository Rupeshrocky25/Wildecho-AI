import pytest
import numpy as np
import tempfile
import os

from app.audio.processor import AudioProcessor
from app.audio.features import FeatureExtractor
from app.audio.segmentation import AudioSegmenter
from app.audio.spectrogram import SpectrogramGenerator


class TestAudioProcessor:
    @pytest.fixture
    def processor(self):
        return AudioProcessor()

    @pytest.fixture
    def sample_wav(self):
        """Create a temporary WAV file for testing."""
        import soundfile as sf
        sr = 22050
        duration = 2.0
        t = np.linspace(0, duration, int(sr * duration), False)
        audio = 0.5 * np.sin(2 * np.pi * 440 * t)
        
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f:
            sf.write(f.name, audio.astype(np.float32), sr)
            yield f.name
        os.unlink(f.name)

    @pytest.mark.asyncio
    async def test_get_audio_info(self, processor, sample_wav):
        info = await processor.get_audio_info(sample_wav)
        assert info['sample_rate'] == 22050
        assert info['channels'] == 1
        assert info['duration_seconds'] == pytest.approx(2.0, abs=0.1)

    @pytest.mark.asyncio
    async def test_decode_audio(self, processor, sample_wav):
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f:
            output_path = f.name
        
        try:
            result = await processor.decode_audio(sample_wav, output_path, target_sr=16000)
            assert result['success'] is True
            assert result['sample_rate'] == 16000
            assert os.path.exists(output_path)
        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    @pytest.mark.asyncio
    async def test_load_audio(self, processor, sample_wav):
        y, sr = await processor.load_audio(sample_wav)
        assert sr == 22050
        assert len(y) > 0
        assert y.dtype == np.float32

    @pytest.mark.asyncio
    async def test_normalize_audio(self, processor):
        # Create quiet audio
        quiet = np.full(22050, 0.001, dtype=np.float32)
        normalized = await processor.normalize_audio(quiet, target_db=-20.0)
        assert np.max(np.abs(normalized)) > 0.001
        assert np.max(np.abs(normalized)) <= 1.0

    @pytest.mark.asyncio
    async def test_highpass_filter(self, processor):
        # Mix low and high frequency
        sr = 22050
        t = np.linspace(0, 1, sr, False)
        low_freq = 0.5 * np.sin(2 * np.pi * 50 * t)  # 50 Hz
        high_freq = 0.1 * np.sin(2 * np.pi * 1000 * t)  # 1 kHz
        mixed = low_freq + high_freq
        
        filtered = await processor.apply_highpass_filter(mixed, sr, cutoff=80.0)
        # Low frequency should be attenuated
        assert np.std(filtered) < np.std(mixed)

    @pytest.mark.asyncio
    async def test_get_rms_level(self, processor):
        audio = np.full(22050, 0.1, dtype=np.float32)
        rms_db = await processor.get_rms_level(audio)
        expected = 20 * np.log10(0.1)
        assert rms_db == pytest.approx(expected, abs=0.1)

    @pytest.mark.asyncio
    async def test_get_peak_level(self, processor):
        audio = np.array([0.0, 0.5, -0.3, 0.8, -0.2], dtype=np.float32)
        peak_db = await processor.get_peak_level(audio)
        expected = 20 * np.log10(0.8)
        assert peak_db == pytest.approx(expected, abs=0.1)


class TestFeatureExtractor:
    @pytest.fixture
    def extractor(self):
        return FeatureExtractor(sample_rate=22050)

    @pytest.fixture
    def sample_audio(self):
        sr = 22050
        duration = 1.0
        t = np.linspace(0, duration, int(sr * duration), False)
        # Mix of frequencies
        audio = 0.3 * np.sin(2 * np.pi * 440 * t)
        audio += 0.2 * np.sin(2 * np.pi * 880 * t)
        audio += 0.1 * np.sin(2 * np.pi * 2000 * t)
        return audio.astype(np.float32), sr

    def test_extract_all_features(self, extractor, sample_audio):
        audio, sr = sample_audio
        features = extractor.extract_all_features(audio)
        
        # Check spectral features
        assert 'spectral_centroid_mean' in features
        assert 'spectral_bandwidth_mean' in features
        assert 'spectral_rolloff_mean' in features
        assert 'spectral_flatness_mean' in features
        
        # Check MFCC
        assert 'mfcc' in features
        assert len(features['mfcc']) == 20  # 20 coefficients
        assert len(features['mfcc'][0]) == 2  # mean and std
        
        # Check mel spectrogram
        assert 'mel_spectrogram' in features
        assert len(features['mel_spectrogram']) == 128  # n_mels
        
        # Check temporal
        assert 'zero_crossing_rate_mean' in features
        assert 'rms_mean' in features
        assert 'tempo' in features

    def test_compute_similarity(self, extractor, sample_audio):
        audio, sr = sample_audio
        features1 = extractor.extract_all_features(audio)
        features2 = extractor.extract_all_features(audio * 0.9)  # Slightly different
        
        similarity = extractor.compute_similarity(features1, features2)
        assert 0.0 <= similarity <= 1.0
        assert similarity > 0.8  # Should be very similar


class TestAudioSegmenter:
    @pytest.fixture
    def segmenter(self):
        return AudioSegmenter(
            sample_rate=22050,
            min_duration=0.1,
            max_duration=10.0,
            silence_threshold_db=-40.0,
        )

    @pytest.fixture
    def audio_with_events(self):
        """Create audio with clear events separated by silence."""
        sr = 22050
        # Event 1: 0.5-1.0s
        # Silence: 1.0-1.5s
        # Event 2: 1.5-2.0s
        duration = 3.0
        t = np.linspace(0, duration, int(sr * duration), False)
        audio = np.zeros_like(t)
        
        # Event 1: 1 kHz tone
        mask1 = (t >= 0.5) & (t < 1.0)
        audio[mask1] = 0.5 * np.sin(2 * np.pi * 1000 * t[mask1])
        
        # Event 2: 2 kHz tone
        mask2 = (t >= 1.5) & (t < 2.0)
        audio[mask2] = 0.5 * np.sin(2 * np.pi * 2000 * t[mask2])
        
        return audio.astype(np.float32), sr

    def test_detect_events(self, segmenter, audio_with_events):
        audio, sr = audio_with_events
        events = segmenter.detect_events(audio, sr)
        
        assert len(events) >= 2
        # Check first event around 0.5-1.0s
        event1 = events[0]
        assert event1['start_time'] == pytest.approx(0.5, abs=0.1)
        assert event1['end_time'] == pytest.approx(1.0, abs=0.1)
        
        # Check second event around 1.5-2.0s
        event2 = events[1]
        assert event2['start_time'] == pytest.approx(1.5, abs=0.1)
        assert event2['end_time'] == pytest.approx(2.0, abs=0.1)

    def test_create_overlapping_chunks(self, segmenter):
        sr = 22050
        audio = np.random.randn(sr * 10).astype(np.float32)  # 10 seconds
        chunks = segmenter.create_overlapping_chunks(audio, sr)
        
        assert len(chunks) > 1
        for chunk in chunks:
            assert 'audio' in chunk
            assert 'start_time' in chunk
            assert 'end_time' in chunk
            assert chunk['end_time'] - chunk['start_time'] == pytest.approx(5.0, abs=0.1)

    def test_segment_by_silence(self, segmenter, audio_with_events):
        audio, sr = audio_with_events
        segments = segmenter.segment_by_silence(
            audio, sr, 
            min_silence_duration=0.3,
            silence_threshold_db=-40.0
        )
        
        assert len(segments) >= 2
        for seg in segments:
            assert seg['duration'] >= 0.1


class TestSpectrogramGenerator:
    @pytest.fixture
    def generator(self):
        return SpectrogramGenerator(sample_rate=22050)

    @pytest.fixture
    def sample_audio(self):
        sr = 22050
        duration = 1.0
        t = np.linspace(0, duration, int(sr * duration), False)
        audio = 0.5 * np.sin(2 * np.pi * 440 * t)
        return audio.astype(np.float32), sr

    def test_generate_mel_spectrogram(self, generator, sample_audio):
        audio, sr = sample_audio
        mel_db = generator.generate_mel_spectrogram(audio, sr)
        
        assert mel_db.shape[0] == 128  # n_mels
        assert mel_db.shape[1] > 0  # time frames
        assert np.all(np.isfinite(mel_db))

    def test_generate_linear_spectrogram(self, generator, sample_audio):
        audio, sr = sample_audio
        stft_db = generator.generate_linear_spectrogram(audio, sr)
        
        assert stft_db.shape[0] == 1025  # n_fft/2 + 1
        assert stft_db.shape[1] > 0
        assert np.all(np.isfinite(stft_db))

    def test_generate_spectrogram_data(self, generator, sample_audio):
        audio, sr = sample_audio
        data = generator.generate_spectrogram_data(audio, sr)
        
        assert 'data' in data
        assert 'frequencies' in data
        assert 'times' in data
        assert data['sample_rate'] == sr
        assert len(data['frequencies']) == len(data['data'])
        assert len(data['times']) == len(data['data'][0])

    def test_generate_waveform_data(self, generator, sample_audio):
        audio, sr = sample_audio
        data = generator.generate_waveform_data(audio, sr)
        
        assert 'amplitude' in data
        assert 'times' in data
        assert data['sample_rate'] == sr
        assert len(data['amplitude']) == len(data['times'])
        assert data['duration'] == pytest.approx(1.0, abs=0.01)