"""
gui_main.py — Entry point for the Converter GUI.

Run with:
    python gui_main.py              # tries to load real services; falls back to demo
    python gui_main.py --demo       # forces demo mode (no ffmpeg required)

The GUI works in demo mode (simulated progress) when ffmpeg is not installed
or when --demo is passed. Real conversions are activated automatically when
the services initialise successfully.
"""

import sys
import argparse


def main():
    parser = argparse.ArgumentParser(description="Converter GUI")
    parser.add_argument(
        "--demo", action="store_true",
        help="Run in demo mode (no real ffmpeg calls)",
    )
    args = parser.parse_args()

    video_service = None
    image_service = None

    if not args.demo:
        try:
            from converter.services.video_service import VideoService
            from converter.services.image_service import ImageService
            video_service = VideoService()
            image_service = ImageService()
            print("[gui] Real services loaded — ffmpeg found.")
        except Exception as exc:
            print(f"[gui] Could not load services ({exc}). Running in demo mode.")

    from converter.gui.app import ConverterApp
    app = ConverterApp(video_service=video_service, image_service=image_service)
    app.run()


if __name__ == "__main__":
    main()
