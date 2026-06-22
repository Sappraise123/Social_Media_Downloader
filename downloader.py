import yt_dlp
import os
import sys

DOWNLOAD_DIR = os.path.join(os.path.expanduser("~"), "Downloads")


def banner():
    print("=" * 35)
    print("   SOCIAL MEDIA VIDEO DOWNLOADER")
    print("=" * 35)
    print("Supported platforms:")
    print("YouTube | Instagram | TikTok | Facebook | Twitter/X | Reddit\n")


def detect_platform(url: str) -> str:
    if "youtu" in url:
        return "YouTube"
    if "instagram.com" in url:
        return "Instagram"
    if "tiktok.com" in url:
        return "TikTok"
    if "facebook.com" in url or "fb.watch" in url:
        return "Facebook"
    if "twitter.com" in url or "x.com" in url:
        return "Twitter/X"
    if "reddit.com" in url:
        return "Reddit"
    return "Unknown"


def quality_to_format(choice: str) -> str:
    return {
        "1": "bv*[ext=mp4]/bv*+ba/b",
        "2": "bv*[height<=1080][ext=mp4]/bv*+ba/b",
        "3": "bv*[height<=720][ext=mp4]/bv*+ba/b",
        "4": "bv*[height<=480][ext=mp4]/bv*+ba/b",
        "5": "ba/best"
    }.get(choice, "bv*+ba/b")


def download(url: str, is_playlist: bool, quality_choice: str):
    ydl_opts = {
        "format": quality_to_format(quality_choice),
        "outtmpl": os.path.join(DOWNLOAD_DIR, "%(title)s.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": not is_playlist,

        "retries": 10,
        "fragment_retries": 10,
        "sleep_interval": 3,
        "concurrent_fragment_downloads": 1,

        # ✅ CORRECT js_runtimes FORMAT
        "js_runtimes": {
            "node": {}
        },

        # ✅ YouTube stability fixes
        "extractor_args": {
            "youtube": {
                "player_client": ["android"],
                "skip": ["dash", "hls"]
            }
        },

        "quiet": False,
        "no_warnings": False,
    }

    # Audio-only option
    if quality_choice == "5":
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192"
        }]

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        print("\n✅ Download completed successfully!\n")

    except KeyboardInterrupt:
        print("\n⏹ Download cancelled by user.")
        sys.exit(0)

    except Exception as e:
        print(f"\n❌ Download failed: {e}\n")


def main():
    banner()

    print("1. Single video")
    print("2. Playlist / Multiple videos\n")

    option = input("Choose option (1 or 2): ").strip()
    is_playlist = option == "2"

    url = input("Enter video URL: ").strip()
    platform = detect_platform(url)

    print(f"\n📡 Detected platform: {platform}\n")

    print("Choose download quality:")
    print("1. Best available")
    print("2. 1080p")
    print("3. 720p")
    print("4. 480p")
    print("5. Audio only (MP3)")

    quality_choice = input("Enter choice (1-5): ").strip()

    download(url, is_playlist, quality_choice)


if __name__ == "__main__":
    main()
