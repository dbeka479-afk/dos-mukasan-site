import os

from .lyrics_align import combine_words, keep_sung, match_lines, to_entries

SAMPLE_RATE = 16000
FRAME = 0.05


class ToolsMissing(RuntimeError):
    pass


def _cuda_libraries():
    try:
        import nvidia
    except ImportError:
        return
    for name in ('cublas', 'cudnn', 'cuda_nvrtc'):
        for root in getattr(nvidia, '__path__', []):
            folder = os.path.join(root, name, 'bin')
            if os.path.isdir(folder):
                if hasattr(os, 'add_dll_directory'):
                    os.add_dll_directory(folder)
                os.environ['PATH'] = folder + os.pathsep + os.environ.get('PATH', '')


def load_tools():
    try:
        _cuda_libraries()
        import av
        import numpy
        import torch
        from demucs.pretrained import get_model
        from faster_whisper import WhisperModel
    except ImportError as error:
        raise ToolsMissing(
            f'Не хватает инструмента ({error.name}). Установите их один раз:\n'
            '    pip install -r requirements-lyrics.txt'
        ) from error


def read_audio(path, rate, channels=1):
    import av
    import numpy as np
    layout = 'mono' if channels == 1 else 'stereo'
    chunks = []
    with av.open(path) as container:
        resampler = av.AudioResampler(format='fltp', layout=layout, rate=rate)
        for frame in container.decode(audio=0):
            chunks += [f.to_ndarray() for f in resampler.resample(frame)]
        chunks += [f.to_ndarray() for f in resampler.resample(None)]
    return np.concatenate(chunks, axis=1).astype(np.float32)


def separate_voice(path):
    import julius
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    model = get_model('htdemucs')
    model.eval()
    wav = torch.from_numpy(read_audio(path, model.samplerate, channels=2))
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.no_grad():
        out = apply_model(model, ((wav - mean) / std)[None], shifts=1, split=True, overlap=0.25, progress=False)[0]
    voice = (out[model.sources.index('vocals')] * std + mean).mean(0)
    return julius.resample_frac(voice, model.samplerate, SAMPLE_RATE).numpy()


def singing(voice):
    import numpy as np
    hop = int(SAMPLE_RATE * FRAME)
    rms = np.sqrt(np.convolve(voice ** 2, np.ones(hop) / hop, mode='same')[::hop])
    loud = 20 * np.log10(rms + 1e-9)
    on = loud > np.percentile(loud, 95) - 22
    stretches, onsets, start, quiet = [], [], None, 0
    for i, sung in enumerate(on):
        t = i * FRAME
        if sung and quiet >= 5:
            onsets.append(round(t, 2))
        quiet = 0 if sung else quiet + 1
        if sung and start is None:
            start = t
        if not sung and start is not None:
            stretches.append([start, t])
            start = None
    if start is not None:
        stretches.append([start, len(on) * FRAME])
    merged = []
    for a, b in stretches:
        if merged and a - merged[-1][1] < 0.6:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged if b - a > 0.4], onsets


class Recogniser:
    def __init__(self, model='large-v3', device=None, model_dir=None):
        import ctranslate2
        from faster_whisper import WhisperModel
        if device is None:
            device = 'cuda' if ctranslate2.get_cuda_device_count() else 'cpu'
        compute = 'int8_float16' if device == 'cuda' else 'int8'
        self.model = WhisperModel(model, device=device, compute_type=compute, download_root=model_dir)
        self.device = device

    def words(self, audio, prompt=None, offset=0.0):
        segments, _info = self.model.transcribe(
            audio, language='kk', word_timestamps=True, vad_filter=False, beam_size=5,
            condition_on_previous_text=False, no_speech_threshold=1.0, hallucination_silence_threshold=2.0,
            initial_prompt=prompt)
        return [(round(w.start + offset, 2), round(w.end + offset, 2), w.word.strip())
                for seg in segments for w in (seg.words or []) if w.word.strip()]


def time_lyrics(audio_path, lines, recogniser, log=print):
    import numpy as np
    log('  отделяю голос от музыки…')
    voice = separate_voice(audio_path)
    stretches, onsets = singing(voice)
    whole = read_audio(audio_path, SAMPLE_RATE)[0]
    prompt = ' '.join(lines[:2])
    log('  слушаю голос и запись целиком…')
    passes = [recogniser.words(voice.astype(np.float32), prompt), recogniser.words(whole, prompt)]
    matches = keep_sung(match_lines(combine_words(*passes), lines), stretches)

    missed = _uncovered(stretches, matches)
    if missed:
        log(f'  переслушиваю {len(missed)} мест без строки…')
        extra = []
        for a, b in missed:
            a0, b0 = max(0.0, a - 1.0), min(len(voice) / SAMPLE_RATE, b + 1.0)
            piece = voice[int(a0 * SAMPLE_RATE):int(b0 * SAMPLE_RATE)].astype(np.float32)
            extra += recogniser.words(piece, None, offset=a0)
        matches = keep_sung(match_lines(combine_words(*passes, extra), lines), stretches)
    return to_entries(matches, onsets), _uncovered(stretches, matches)


def _uncovered(stretches, matches, at_least=1.0):
    out = []
    for a, b in stretches:
        pieces = [(a, b)]
        for s, e, *_ in matches:
            pieces = [p for x, y in pieces for p in ((x, min(y, s)), (max(x, e), y)) if p[1] - p[0] > 0.05]
        out += [p for p in pieces if p[1] - p[0] >= at_least]
    return out
