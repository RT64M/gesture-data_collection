from __future__ import annotations

from pathlib import Path
import base64
import mimetypes
import subprocess
import tempfile


GEMINI_VIDEO_SAMPLE_FPS = 1.0
VIDEO_FRAME_SAMPLE_FPS = 4.0
QWEN_VIDEO_SAMPLE_FPS = 2.0


def data_url(path: Path) -> str:
    mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def inline_data(path: Path) -> dict[str, str]:
    mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return {"mime_type": mime_type, "data": encoded}


def qwen_video_data_url(video_path: Path) -> str:
    if not video_path.is_file():
        raise FileNotFoundError(video_path)
    if _looks_like_mp4(video_path):
        return f"data:video/mp4;base64,{base64.b64encode(video_path.read_bytes()).decode('ascii')}"
    with tempfile.TemporaryDirectory(prefix="gesture-eval-qwen-video-") as tmp:
        output_path = Path(tmp) / "qwen_video.mp4"
        _transcode_video_to_h264_mp4(video_path, output_path)
        return f"data:video/mp4;base64,{base64.b64encode(output_path.read_bytes()).decode('ascii')}"


def video_frame_data_urls(video_path: Path, *, max_frames: int | None = 4, fps: float = VIDEO_FRAME_SAMPLE_FPS) -> list[str]:
    frames = _extract_video_frame_bytes(video_path, max_frames=max_frames, fps=fps)
    return [f"data:image/jpeg;base64,{base64.b64encode(frame).decode('ascii')}" for frame in frames]


def video_frame_inline_data(video_path: Path, *, max_frames: int | None = 4, fps: float = VIDEO_FRAME_SAMPLE_FPS) -> list[dict[str, str]]:
    frames = _extract_video_frame_bytes(video_path, max_frames=max_frames, fps=fps)
    return [{"mime_type": "image/jpeg", "data": base64.b64encode(frame).decode("ascii")} for frame in frames]


def _extract_video_frame_bytes(video_path: Path, *, max_frames: int | None, fps: float) -> list[bytes]:
    if max_frames is not None and max_frames < 1:
        raise ValueError("max_frames must be >= 1")
    if fps <= 0:
        raise ValueError("fps must be > 0")
    if not video_path.is_file():
        raise FileNotFoundError(video_path)
    with tempfile.TemporaryDirectory(prefix="gesture-eval-frames-") as tmp:
        output_pattern = Path(tmp) / "frame_%03d.jpg"
        command = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video_path),
            "-vf",
            f"fps={fps}",
            str(output_pattern),
        ]
        if max_frames is not None:
            command[-1:-1] = ["-frames:v", str(max_frames)]
        try:
            subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except FileNotFoundError as exc:
            raise RuntimeError("ffmpeg is required to convert video into image frames for this model") from exc
        except subprocess.CalledProcessError as exc:
            detail = exc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"failed to extract video frames with ffmpeg: {detail}") from exc
        frame_paths = sorted(Path(tmp).glob("frame_*.jpg"))
        if not frame_paths:
            raise RuntimeError("ffmpeg did not produce any video frames")
        return [path.read_bytes() for path in frame_paths]


def _looks_like_mp4(path: Path) -> bool:
    mime_type = mimetypes.guess_type(path.name)[0] or ""
    return mime_type == "video/mp4" or path.suffix.lower() in {".mp4", ".m4v"}


def _transcode_video_to_h264_mp4(input_path: Path, output_path: Path) -> None:
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(input_path),
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    try:
        subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError as exc:
        raise RuntimeError("ffmpeg is required to convert video into MP4 for Qwen") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"failed to convert video into MP4 for Qwen: {detail}") from exc
