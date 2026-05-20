# KAIKAI TTS Bot

A Discord bot powered by IndexTTS voice cloning. Joins voice channels, speaks text, streams Bilibili audio, and auto-greets members on join/leave.

## Features

### Slash Commands

| Command | Description |
|---------|-------------|
| `/join` | Join your voice channel |
| `/leave` | Leave the current voice channel |
| `/speak <text>` | Text-to-speech with auto-splitting, random emotion and voice |
| `/ba <text>` | Sing with the 112233 voice |
| `/bi <url>` | Stream audio from a Bilibili video (via yt-dlp) |
| `/stop` | Stop playback and clear the queue |
| `/queue` | Show queue status |
| `/clear` | Clear queue and delete all cached audio files |
| `/list` | Show number of cached WAV files in `/tmp` |
| `/log` | Show last 10 member join/leave records |

### Auto Behaviors

- A member joins any voice channel → bot auto-joins and speaks a random greeting
- A member leaves → bot speaks a random goodbye
- Idle timeout after 10 min of no activity → auto-disconnect
- WebSocket heartbeat keepalive to prevent Discord timeouts

### Voice Cloning

Uses IndexTTS with two reference voices:
- `boluo.wav`
- `112233.wav`

Each generation randomly picks an emotion: happy / angry / sad.

## Requirements

- Python 3.10+
- CUDA GPU (required by IndexTTS)
- ffmpeg
- yt-dlp (for `/bi`)
- [IndexTTS](https://github.com/IndexTeam/IndexTTS) (default path: `/home/mihawk/index-tts`)

## Setup

```bash
cd /home/mihawk/discord-tts-bot
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in:

```env
DISCORD_BOT_TOKEN=your-bot-token-here
INDEX_TTS_PATH=/home/mihawk/index-tts
```

## Run

```bash
python bot_index_tts.py
```

On startup, slash commands are synced to the test guild (configurable in `on_ready`) and globally.

## Files

| File | Purpose |
|------|---------|
| `bot_index_tts.py` | Main bot — IndexTTS + slash commands |
| `bot.py` | Simple fallback — edge-tts + prefix commands |
| `requirements.txt` | Python dependencies |
| `.env.example` | Environment variable template |
