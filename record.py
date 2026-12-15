
import os
import re
import subprocess
import sys

def main():
    url = os.getenv("STREAM_URL", "")
    title = os.getenv("RECORD_TITLE", "recording")
    duration = int(os.getenv("DURATION", "30"))

    if not url.startswith("https://"):
        raise ValueError("HTTPS stream URL required")

    if not 1 <= duration <= 360:
        raise ValueError("Duration must be 1-360 minutes")

    # Safe output filename
    title = re.sub(r"[^a-zA-Z0-9_-]", "_", title)[:60]
    output = f"{title}.mp4"

    command = [
        "ffmpeg",
        "-hide_banner",
        "-y",
        "-i", url,
        "-t", str(duration * 60),
        "-c", "copy",
        "-movflags", "+faststart",
        output
    ]

    try:
        subprocess.run(command, check=True)
        print(f"Recording saved: {output}")
    except subprocess.CalledProcessError:
        print("Recording failed.")
        sys.exit(1)

if __name__ == "__main__":
    main()
