#!/usr/bin/env python3
"""
Discord TTS Bot - Reads text channel messages in voice channels
"""

import os
from dotenv import load_dotenv

# Load .env file
load_dotenv()

import asyncio
import discord
from discord.ext import commands
import tempfile
import subprocess

# Load config
TOKEN = os.environ.get('DISCORD_BOT_TOKEN', '')
TARGET_CHANNEL_ID = int(os.environ.get('TARGET_CHANNEL_ID', '0'))
TTS_VOICE = os.environ.get('TTS_VOICE', 'zh-CN-XiaoyouNeural')

print(f'🎵 TTS Voice: {TTS_VOICE}')

# Discord intents
intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True

bot = commands.Bot(command_prefix=['/', '!'], intents=intents)

# Voice client
voice_client = None

@bot.event
async def on_ready():
    print(f'✅ Logged in as {bot.user}')
    print(f'🎵 Voice: {TTS_VOICE}')

@bot.command(name='join', help='Join the voice channel')
async def join_voice(ctx):
    global voice_client
    
    if not ctx.author.voice:
        await ctx.send('❌ You are not in a voice channel!')
        return
    
    channel = ctx.author.voice.channel
    
    if voice_client and voice_client.is_connected():
        await voice_client.disconnect()
    
    try:
        voice_client = await channel.connect(timeout=30.0)
        await ctx.send(f'✅ Joined: {channel.name}')
    except asyncio.TimeoutError:
        await ctx.send('❌ Connection timeout, please try again')
    except Exception as e:
        await ctx.send(f'❌ Error: {str(e)}')

@bot.command(name='leave', help='Leave the voice channel')
async def leave_voice(ctx):
    global voice_client
    if voice_client:
        await voice_client.disconnect()
        voice_client = None
        await ctx.send('✅ Left voice channel')

@bot.command(name='speak', help='Read message in voice')
async def speak(ctx, *, message: str):
    global voice_client
    
    if not voice_client or not voice_client.is_connected():
        await ctx.send('❌ Not in voice! Use /join first')
        return
    
    await play_tts(message, ctx)

async def play_tts(text, ctx=None):
    global voice_client
    
    if not voice_client or not voice_client.is_connected():
        return
    
    audio_file = f'/tmp/tts_{id(text)}.wav'
    
    try:
        # Use edge-tts
        try:
            import edge_tts
            communicate = edge_tts.Communicate(text, TTS_VOICE)
            await communicate.save(audio_file)
            print(f'✅ Edge TTS: {text}')
        except Exception as e:
            print(f'Edge TTS failed: {e}')
            # Fallback to espeak-ng
            if os.path.exists('/usr/bin/espeak-ng'):
                subprocess.run(['espeak-ng', '-vzh', '-s130', '-w', audio_file, text], capture_output=True)
                print(f'✅ espeak-ng: {text}')
            else:
                subprocess.run(['espeak', '-vzh', '-s130', '-w', audio_file, text], capture_output=True)
                print(f'✅ espeak: {text}')
        
        if not os.path.exists(audio_file):
            print('❌ Audio file not created')
            return
        
        # Play audio
        source = discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(audio_file), volume=0.5)
        voice_client.play(source)
        
        while voice_client.is_playing():
            await asyncio.sleep(0.1)
        
        try:
            os.remove(audio_file)
        except:
            pass
        
    except Exception as e:
        print(f'❌ TTS Error: {e}')

@bot.event
async def on_voice_state_update(member, before, after):
    global voice_client
    
    if not voice_client or not voice_client.is_connected():
        return
    
    if before.channel is None and after.channel is not None:
        if voice_client.channel and after.channel.id == voice_client.channel.id:
            name = member.global_name or member.display_name
            await play_tts(f'{name} 来了')

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    
    if message.channel.id == TARGET_CHANNEL_ID and TARGET_CHANNEL_ID > 0:
        if voice_client and voice_client.is_connected() and not message.content.startswith('/'):
            await play_tts(message.content)
    
    await bot.process_commands(message)

if __name__ == '__main__':
    if not TOKEN or TOKEN == 'YOUR_BOT_TOKEN_HERE':
        print('❌ Please set DISCORD_BOT_TOKEN in .env file!')
    else:
        bot.run(TOKEN)
