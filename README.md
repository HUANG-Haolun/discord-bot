# Discord TTS Bot

A Discord bot that can join voice channels and read text channel messages using Text-to-Speech.

## Features
- Join voice channels with `!join` command
- Leave voice channels with `!leave` command
- Read specific text messages with `!speak` command
- Auto-read messages from a target channel in voice

## Setup Instructions

### 1. Create Discord Bot

1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. Click "New Application" → Name it (e.g., "TTS Bot")
3. Go to "Bot" section → Click "Add Bot" → Confirm
4. **Copy the Bot Token** (you'll need it!)
5. Under "Privileged Gateway Intents", enable:
   - Message Content Intent
   - Server Members Intent (optional)
6. Save changes

### 2. Invite Bot to Server

1. In Developer Portal → OAuth2 → URL Generator
2. Select scopes: `bot`
3. Select permissions:
   - Connect (voice)
   - Speak (voice)
   - Send Messages
   - Read Message History
4. Copy the generated URL and invite the bot

### 3. Install Dependencies

```bash
cd /home/mihawk/discord-tts-bot
pip install -r requirements.txt

# Optional: Install espeak for Linux TTS
sudo apt-get install espeak
```

### 4. Configure Environment Variables

Create a `.env` file or set environment variables:

```bash
export DISCORD_BOT_TOKEN="your-bot-token-here"
export TARGET_CHANNEL_ID="123456789012345678"
```

### 5. Run the Bot

```bash
python bot.py
```

## Commands

| Command | Description |
|---------|-------------|
| `!join` | Join the voice channel you're in |
| `!leave` | Leave the current voice channel |
| `!speak <message>` | Read a specific message in voice |

## Using ElevenLabs TTS (Optional)

For better voice quality, use ElevenLabs:

1. Get API key from https://elevenlabs.io
2. Get your Voice ID from the Voice Library
3. Set environment variables:

```bash
export TTS_API="elevenlabs"
export ELEVENLABS_API_KEY="your-api-key"
export ELEVENLABS_VOICE_ID="your-voice-id"
```

## Customization

- Set which channel to auto-read: `TARGET_CHANNEL_ID`
- Adjust speech speed: modify `-s120` in the espeak command
- Change voice: modify `-ven+f3` for different voice
