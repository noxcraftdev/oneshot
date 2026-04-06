"""
oneshot.assembly -- final-pass helpers: audio loading, crossfade concat, music, write.
"""
import math
import os
from moviepy import (
    AudioFileClip, VideoClip, CompositeVideoClip, CompositeAudioClip,
    concatenate_videoclips, concatenate_audioclips,
)
from moviepy.video.fx import CrossFadeIn

# ---------------------------------------------------------------------------
# Audio loading
# ---------------------------------------------------------------------------

def load_audio(audio_dir: str, slug: str, name: str):
    """Load a WAV file and return (AudioFileClip, duration_seconds).

    File is expected at <audio_dir>/<slug>_<name>.wav.
    """
    import soundfile as sf
    path = f"{audio_dir}/{slug}_{name}.wav"
    info = sf.info(path)
    return AudioFileClip(path), info.frames / info.samplerate


# ---------------------------------------------------------------------------
# Crossfade concat
# ---------------------------------------------------------------------------

def crossfade_concat(segs, fade: float = 0.3) -> CompositeVideoClip:
    """Concatenate clips with overlapping CrossFadeIn transitions.

    When fade is 0 or there is only one segment, falls back to a plain concat.
    """
    if not segs:
        raise ValueError("crossfade_concat requires at least one segment")
    if fade == 0 or len(segs) <= 1:
        return concatenate_videoclips(segs, method="compose")

    size = segs[0].size
    clips, start = [], 0.0
    for i, seg in enumerate(segs):
        c = seg.with_effects([CrossFadeIn(fade)]) if i > 0 else seg
        clips.append(c.with_start(start))
        start += seg.duration - (fade if i < len(segs) - 1 else 0)
    return CompositeVideoClip(clips, size=size).with_duration(start)


# ---------------------------------------------------------------------------
# Background music
# ---------------------------------------------------------------------------

def add_background_music(final, music_path=None, volume: float = 0.1):
    """Mix quiet background music under the final clip.

    If music_path is None, looks for a bundled default next to this file.
    If neither exists, returns the clip unchanged (skips gracefully).
    """
    if music_path is None:
        bundled = os.path.join(os.path.dirname(__file__), "audio", "musicgen_lofi_test.wav")
        if os.path.exists(bundled):
            music_path = bundled
        else:
            return final

    total_dur = final.duration
    music_src = AudioFileClip(music_path)
    if music_src.duration < total_dur:
        loops = math.ceil(total_dur / music_src.duration)
        music = (
            concatenate_audioclips([music_src] * loops)
            .subclipped(0, total_dur)
            .with_volume_scaled(volume)
        )
    else:
        music = music_src.subclipped(0, total_dur).with_volume_scaled(volume)

    existing = final.audio
    if existing is None:
        return final.with_audio(music)
    return final.with_audio(CompositeAudioClip([existing, music]))


# ---------------------------------------------------------------------------
# Final write
# ---------------------------------------------------------------------------

def write_final(final, out_path: str) -> None:
    """Write the final composite to an MP4 file and print size/duration."""
    print(f"\nWriting {out_path}...")
    final.write_videofile(
        out_path, fps=30, codec="libx264", audio_codec="aac",
        preset="medium", logger=None,
    )
    size = os.path.getsize(out_path) / 1_000_000
    print(f"\nDone: {out_path} ({size:.1f} MB, {final.duration:.1f}s)")
