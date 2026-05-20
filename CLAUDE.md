# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

A Discord bot that joins voice channels and speaks text using TTS. There are two bot entry points:

- **`bot.py`** — Simple bot using edge-tts (or espeak fallback) with prefix commands (`!join`, `!leave`, `!speak`). Reads messages from a configurable text channel in voice.
- **`bot_index_tts.py`** — Main/advanced bot using IndexTTS (voice cloning engine at `/home/mihawk/index-tts/`) with Discord slash commands. Supports audio queue, B站 audio streaming via yt-dlp, auto-greet on join/leave events, and idle timeout disconnect (10 min).

## Running the bot

```bash
python bot_index_tts.py    # Main bot (IndexTTS + slash commands)
python bot.py              # Simple bot (edge-tts + prefix commands)
```

## Dependencies

- `discord.py==2.3.2` — Discord API wrapper
- `requests==2.31.0` — HTTP client
- `python-dotenv==1.0.0` — `.env` loading
- `edge-tts` (not in requirements.txt) — used by `bot.py`
- `IndexTTS` — custom TTS engine at `/home/mihawk/index-tts/` used by `bot_index_tts.py`
- `espeak`/`espeak-ng` — fallback TTS for `bot.py`
- `ffmpeg` — audio playback (required at runtime)
- `yt-dlp` — B站 audio streaming for `/bi` command

## Configuration

Copy `.env.example` to `.env` and set:

- `DISCORD_BOT_TOKEN` — required
- `TARGET_CHANNEL_ID` — (bot.py only) channel to auto-read messages from; `0` disables
- `TTS_VOICE` — (bot.py only) edge-tts voice, e.g. `zh-CN-XiaoyouNeural`
- `TTS_API` — (bot.py only) `openai` or `elevenlabs`
- `ELEVENLABS_API_KEY` / `ELEVENLABS_VOICE_ID` — if using ElevenLabs
- `INDEX_TTS_PATH` — path to IndexTTS install, defaults to `/home/mihawk/index-tts`

## Architecture (bot_index_tts.py)

- **Voice lifecycle**: `voice_client` global + `voice_lock` asyncio lock. `keep_voice_alive()` sends WebSocket heartbeats every 15s. `IDLE_TIMEOUT = 600` seconds triggers auto-disconnect.
- **Audio queue**: `audio_queue` list + `is_playing` flag. `play_queue()` drains the queue sequentially, playing each WAV via `FFmpegPCMAudio`. New TTS requests are enqueued and generation happens in background threads via `loop.run_in_executor(None, ...)` to avoid blocking the event loop.
- **TTS generation**: `_gen_tts_sync()` calls `tts_engine.infer()` with a voice reference WAV (`spk_audio_prompt`), emotion text, and output path. Audio is cached at `/tmp/tts_<hash>.wav`. Banned-word filtering via `filter_banned_words()`.
- **Voice cloning**: Reference voices at WAV files on disk — `/home/mihawk/boluo.wav`, `/home/mihawk/112233.wav`.
- **Slash commands**: `/join`, `/leave`, `/speak <text>`, `/stop`, `/queue`, `/clear`, `/list`, `/log`, `/ba <text>` (sings with 112233 voice), `/bi <url>` (streams B站 audio).
- **Commands sync**: Currently syncs to a specific test guild (ID `1091771723340316815`) for fast iteration, then syncs globally.
- **Join/leave announcements**: `on_voice_state_update` generates and queues TTS for members joining/leaving the bot's voice channel.
