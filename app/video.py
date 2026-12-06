"""Silent video decoding with OpenCV. No Tk code; frames come back as plain bytes."""

from __future__ import annotations

import os

VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".webm", ".m4v", ".mpg", ".mpeg", ".flv", ".3gp"}


class VideoError(Exception):
    """The video could not be opened or decoded; the message is safe to show the user."""


def format_duration(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fit_size(width: int, height: int, box_w: int, box_h: int, allow_upscale: bool = True) -> tuple[int, int]:
    scale = min(box_w / max(width, 1), box_h / max(height, 1))
    if not allow_upscale:
        scale = min(scale, 1.0)
    scale = max(scale, 0.01)
    return max(1, int(width * scale)), max(1, int(height * scale))


def frame_to_ppm(frame, box_w: int, box_h: int) -> bytes:
    """Resize a BGR frame to fit the box and return it as binary PPM (fast for Tk to load)."""
    import cv2

    h, w = frame.shape[:2]
    nw, nh = fit_size(w, h, box_w, box_h)
    if (nw, nh) != (w, h):
        frame = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA if nw < w else cv2.INTER_LINEAR)
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    return b"P6 %d %d 255\n" % (nw, nh) + rgb.tobytes()


def frame_to_png(frame, box_w: int, box_h: int) -> bytes:
    import cv2

    h, w = frame.shape[:2]
    nw, nh = fit_size(w, h, box_w, box_h, allow_upscale=False)
    if (nw, nh) != (w, h):
        frame = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".png", frame)
    if not ok:
        raise VideoError("Could not encode the video frame.")
    return buf.tobytes()


class VideoClip:
    """A video opened for scrubbing and sequential playback."""

    def __init__(self, path: str) -> None:
        import cv2

        self._cv2 = cv2
        if not os.path.isfile(path):
            raise VideoError("The video file was not found.")
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            self.cap.release()
            raise VideoError("This video could not be opened. It may use a format SimpleFile cannot decode.")
        frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = float(self.cap.get(cv2.CAP_PROP_FPS) or 0)
        self.fps = fps if 1 <= fps <= 240 else 25.0
        self.frames = frames if frames > 0 else 0
        self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        self.duration = self.frames / self.fps if self.frames else 0.0
        self.pos = 0  # index of the next frame that read_frame() will return

    def describe(self) -> str:
        parts = [f"{self.width} x {self.height}", f"{self.fps:.0f} fps"]
        if self.duration:
            parts.insert(0, format_duration(self.duration))
        return "Video, " + ", ".join(parts)

    def read_frame(self):
        ok, frame = self.cap.read()
        if not ok or frame is None:
            return None
        self.pos += 1
        return frame

    def skip_frame(self) -> bool:
        ok = self.cap.grab()
        if ok:
            self.pos += 1
        return bool(ok)

    def seek(self, index: int) -> None:
        index = max(0, min(int(index), max(self.frames - 1, 0)))
        self.cap.set(self._cv2.CAP_PROP_POS_FRAMES, index)
        self.pos = index

    def seek_fraction(self, fraction: float) -> None:
        self.seek(int(max(0.0, min(1.0, fraction)) * max(self.frames - 1, 0)))

    @property
    def position_seconds(self) -> float:
        return self.pos / self.fps

    def poster(self):
        """Return a representative frame (about 10 percent in), falling back to the first frame."""
        if self.frames > 10:
            self.seek(int(self.frames * 0.1))
            frame = self.read_frame()
            if frame is not None:
                return frame
        self.seek(0)
        return self.read_frame()

    def close(self) -> None:
        try:
            self.cap.release()
        except Exception:
            pass
