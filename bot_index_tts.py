#!/usr/bin/env python3
"""
Discord TTS Bot - Pure Slash Commands Version
"""

import os
import asyncio
import subprocess
import threading
import time
import hashlib
import glob
import discord
from discord import app_commands
from discord.ext import commands

INDEX_TTS_PATH = os.environ.get('INDEX_TTS_PATH', '/home/mihawk/index-tts')
os.environ['PYTHONPATH'] = INDEX_TTS_PATH + ':' + os.environ.get('PYTHONPATH', '')

from dotenv import load_dotenv
load_dotenv()

TOKEN = os.environ.get('DISCORD_BOT_TOKEN', '')

print(f'🎵 Using IndexTTS from: {INDEX_TTS_PATH}')

# Load IndexTTS
try:
    import sys
    sys.path.append(INDEX_TTS_PATH)
    from indextts.infer_v2 import IndexTTS2
    
    tts_engine = IndexTTS2(
        cfg_path=f"{INDEX_TTS_PATH}/checkpoints/config.yaml",
        model_dir=f"{INDEX_TTS_PATH}/checkpoints"
    )
    print('✅ IndexTTS loaded!')
    INDEX_TTS_AVAILABLE = True
except Exception as e:
    print(f'❌ IndexTTS load failed: {e}')
    INDEX_TTS_AVAILABLE = False

intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
intents.guilds = True

# 故意設一個不可能觸發的 prefix，確保只用 slash
bot = commands.Bot(
    command_prefix='!',
    intents=intents,
    help_command=None
)

voice_client = None
voice_keepalive_task = None
voice_lock = asyncio.Lock()
voice_log = []

audio_queue = []
current_item = None  # {"type": "tts"/"bi", "label": "...", ...}
is_playing = False
play_queue_task = None
last_activity = None  # Track last activity time for auto-disconnect

IDLE_TIMEOUT = 600  # 10 minutes in seconds

def get_text_hash(text):
    return hashlib.md5(text.encode()).hexdigest()[:8]

def split_text(text):
    import re
    parts = re.split(r'([。！？；,.\n]+)', text)
    result = []
    i = 0
    while i < len(parts):
        chunk = parts[i].strip()
        if chunk:
            if i + 1 < len(parts) and parts[i + 1].strip():
                chunk += parts[i + 1]
                result.append(chunk)
                i += 2
            else:
                result.append(chunk)
                i += 1
        else:
            i += 1
    return result if result else [text]

def filter_banned_words(text):
    if any(c in text for c in '黄浩伦'):
        return "你是傻逼吧，别骂我爹"
    return text

def generate_audio(text, audio_file, timeout=60):
    user_voice = '/home/mihawk/boluo.wav'
    
    for attempt in range(2):
        try:
            tts_engine.infer(
                spk_audio_prompt=user_voice,
                text=text,
                output_path=audio_file,
                verbose=False
            )
            if os.path.exists(audio_file):
                print(f'✅ Generated (user voice): {text[:20]}...')
                return True
        except Exception as e:
            err = str(e)
            print(f'⚠️ Gen failed: {err[:50]}')
            if 'cuda' in err.lower() or 'device' in err.lower():
                import time
                time.sleep(3)
                continue
            else:
                break
    print(f'❌ Give up: {text[:20]}...')
    return False

def generate_audio_async(text, audio_file, callback=None):
    def run():
        success = generate_audio(text, audio_file)
        if callback:
            callback(success, audio_file)
    
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread

# ========== VOICE HELPERS ==========

def get_voice_client():
    global voice_client
    try:
        if voice_client and voice_client.is_connected():
            return voice_client
    except:
        pass
    voice_client = None
    return None

async def cleanup_voice():
    global voice_client
    try:
        if voice_client:
            if voice_client.is_connected():
                await voice_client.disconnect()
    except:
        pass
    voice_client = None

async def keep_voice_alive():
    global voice_client, last_activity
    while voice_client and voice_client.is_connected():
        try:
            # Check for idle timeout
            if last_activity and (time.time() - last_activity) > IDLE_TIMEOUT:
                print(f'🛑 Idle timeout ({IDLE_TIMEOUT}s), disconnecting...')
                await voice_client.disconnect()
                voice_client = None
                break
            
            if voice_client.ws and hasattr(voice_client.ws, 'heartbeat'):
                await voice_client.ws.heartbeat()
            await asyncio.sleep(15)
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f'⚠️ Keepalive error: {e}')
            await asyncio.sleep(5)

async def start_voice_keepalive():
    global voice_keepalive_task
    if voice_keepalive_task:
        voice_keepalive_task.cancel()
    voice_keepalive_task = asyncio.create_task(keep_voice_alive())

async def stop_voice_keepalive():
    global voice_keepalive_task
    if voice_keepalive_task:
        voice_keepalive_task.cancel()
        voice_keepalive_task = None

async def play_queue():
    global is_playing, voice_client, current_item, last_activity

    if not voice_client or not voice_client.is_connected():
        is_playing = False
        return

    is_playing = True

    while audio_queue and voice_client and voice_client.is_connected():
        item = audio_queue.pop(0)
        current_item = item

        if item["type"] == "tts":
            audio_file = item["file"]
            wait_count = 0
            while not os.path.exists(audio_file) and wait_count < 30:
                await asyncio.sleep(0.1)
                wait_count += 1

            if not os.path.exists(audio_file):
                continue

            try:
                source = discord.PCMVolumeTransformer(
                    discord.FFmpegPCMAudio(audio_file),
                    volume=0.5
                )
                voice_client.play(source)
                while voice_client.is_playing():
                    await asyncio.sleep(0.1)
            except Exception as e:
                print(f'❌ Play error: {e}')

        elif item["type"] == "bi":
            import subprocess
            import shlex
            try:
                cmd = f'yt-dlp -f bestaudio -o - {shlex.quote(item["url"])}'
                process = subprocess.Popen(
                    cmd, shell=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE
                )
                ffmpeg_options = {
                    'options': '-vn -f s16le -ar 48000 -ac 2 -bufsize 512k'
                }
                source = discord.PCMVolumeTransformer(
                    discord.FFmpegPCMAudio(process.stdout, pipe=True, **ffmpeg_options),
                    volume=0.5
                )
                voice_client.play(source)

                while voice_client.is_playing():
                    await asyncio.sleep(0.1)

                process.terminate()
                try:
                    process.wait(timeout=5)
                except Exception:
                    pass
            except Exception as e:
                print(f'❌ B站播放错误: {e}')

    current_item = None
    is_playing = False
    last_activity = time.time()

# ========== QUEUE UI ==========

def build_queue_text():
    global current_item
    msg = ""

    if current_item:
        t = current_item["type"]
        icon = "🎤" if t == "tts" else "📺" if t == "bi" else "🔴" if t == "live" else "▶️"
        msg += f"{icon} **正在播放:** {current_item['label']}\n"

    if len(audio_queue) == 0:
        msg += "\n📭 队列为空" if not current_item else "\n📭 队列为空"
    else:
        msg += f"\n📋 **队列 ({len(audio_queue)} 项):**\n"
        for i, item in enumerate(audio_queue[:10], 1):
            icon = "🎤" if item["type"] == "tts" else "📺"
            label = item["label"][:60]
            msg += f"{i}. {icon} {label}\n"
        if len(audio_queue) > 10:
            msg += f"... 还有 {len(audio_queue) - 10} 项"

    if not current_item and len(audio_queue) == 0:
        msg = "📭 队列为空"

    return msg


class QueueView(discord.ui.View):
    def __init__(self, author_id):
        super().__init__(timeout=600)
        self.author_id = author_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("只有调用 `/queue` 的人可以操作", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="⏭️ 跳过", style=discord.ButtonStyle.danger)
    async def skip_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        global current_item
        vc = get_voice_client()
        if vc and vc.is_playing():
            skipped = current_item["label"] if current_item else "未知"
            vc.stop()
            await interaction.response.edit_message(content=build_queue_text(), view=self)
            await interaction.followup.send(f"⏭️ 已跳过: {skipped}", ephemeral=True)
        else:
            await interaction.response.send_message("❌ 没有正在播放的内容", ephemeral=True)

    @discord.ui.button(label="🔄 刷新", style=discord.ButtonStyle.secondary)
    async def refresh_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=build_queue_text(), view=self)
        await interaction.response.defer()


async def fetch_stream_title(url):
    loop = asyncio.get_event_loop()

    def _fetch():
        try:
            result = subprocess.run(
                ["yt-dlp", "--print", "title", url],
                capture_output=True, text=True, timeout=15
            )
            title = result.stdout.strip()
            return title if title else None
        except Exception:
            return None

    return await loop.run_in_executor(None, _fetch)


# ========== SLASH COMMANDS ==========

@bot.tree.command(name="join", description="加入语音频道")
async def slash_join(interaction: discord.Interaction):
    global voice_client, last_activity
    
    if not interaction.user.voice:
        await interaction.response.send_message('❌ 你不在語音頻道裡！', ephemeral=True)
        return
    
    await interaction.response.defer()
    
    async with voice_lock:
        # Force cleanup before connecting to avoid "Already connected" error
        await cleanup_voice()
        
        if voice_client and voice_client.is_connected():
            if voice_client.channel.id == interaction.user.voice.channel.id:
                await interaction.followup.send('✅ 已經在這個頻道了！')
                return
            await cleanup_voice()
        
        try:
            voice_client = await interaction.user.voice.channel.connect(timeout=30.0)
            last_activity = time.time()
            await start_voice_keepalive()
        except asyncio.TimeoutError:
            await interaction.followup.send('❌ 連接超時，請稍後再試')
            return
        except Exception as e:
            await interaction.followup.send(f'❌ 連接失敗：{e}')
            return

    # Send followup first, then play greeting in background
    await interaction.followup.send(f'✅ 已加入：{interaction.user.voice.channel.name}')

    greet_text = '司馬的凱凱來了！'
    audio_file = f'/tmp/tts_{get_text_hash(greet_text)}_greet.wav'

    async def _play_greet():
        if not os.path.exists(audio_file):
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, generate_audio, greet_text, audio_file)
        if os.path.exists(audio_file) and voice_client and voice_client.is_connected():
            try:
                source = discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(audio_file), volume=0.5)
                voice_client.play(source)
            except Exception as e:
                print(f'⚠️ Greet playback error: {e}')

    asyncio.create_task(_play_greet())

@bot.tree.command(name="leave", description="离开语音频道")
async def slash_leave(interaction: discord.Interaction):
    global voice_client, audio_queue
    
    if not voice_client or not voice_client.is_connected():
        await interaction.response.send_message('❌ 機器人不在語音頻道裡！', ephemeral=True)
        return
    
    await interaction.response.defer()
    
    await stop_voice_keepalive()

    goodbye_text = f'司馬的{bot.user.name}走了'
    audio_file = f'/tmp/tts_{get_text_hash(goodbye_text)}.wav'
    if not os.path.exists(audio_file):
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, generate_audio, goodbye_text, audio_file)

    if os.path.exists(audio_file) and voice_client and voice_client.is_connected():
        source = discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(audio_file), volume=0.5)
        voice_client.play(source)
        while voice_client.is_playing():
            await asyncio.sleep(0.1)

    await voice_client.disconnect()
    voice_client = None
    audio_queue = []
    
    await interaction.followup.send('✅ 已離開語音頻道')

@bot.tree.command(name="speak", description="文字转语音播放")
@app_commands.describe(text="要說的話")
async def slash_speak(interaction: discord.Interaction, text: str):
    global voice_client, audio_queue, is_playing, play_queue_task, last_activity
    
    if not INDEX_TTS_AVAILABLE:
        await interaction.response.send_message('❌ TTS 引擎未載入！', ephemeral=True)
        return
    
    if not interaction.user.voice:
        await interaction.response.send_message('❌ 你不在語音頻道！', ephemeral=True)
        return
    
    await interaction.response.defer()
    
    # 確保在正確頻道
    async with voice_lock:
        if not voice_client or not voice_client.is_connected():
            try:
                voice_client = await interaction.user.voice.channel.connect(timeout=30.0)
                last_activity = time.time()
                await start_voice_keepalive()
            except asyncio.TimeoutError:
                await interaction.followup.send('❌ 連接超時，請稍後再試')
                return
            except Exception as e:
                await interaction.followup.send(f'❌ 連接失敗：{e}')
                return
        elif voice_client.channel != interaction.user.voice.channel:
            await cleanup_voice()
            try:
                voice_client = await interaction.user.voice.channel.connect(timeout=30.0)
                last_activity = time.time()
                await start_voice_keepalive()
            except asyncio.TimeoutError:
                await interaction.followup.send('❌ 連接超時，請稍後再試')
                return
            except Exception as e:
                await interaction.followup.send(f'❌ 連接失敗：{e}')
                return
    
    import random
    emotions = ['高興地', '生氣地', '難過地']
    emotion = random.choice(emotions)
    text = filter_banned_words(text)
    chunks = split_text(text)
    
    generated_count = 0
    voice_files = ['/home/mihawk/boluo.wav', '/home/mihawk/112233.wav']
    
    loop = asyncio.get_event_loop()

    async def _gen_one(chunk, audio_file, user_voice):
        def _run():
            try:
                tts_engine.infer(
                    spk_audio_prompt=user_voice,
                    text=chunk,
                    output_path=audio_file,
                    use_emo_text=True,
                    emo_alpha=0.3,
                    emo_text=emotion,
                    verbose=False
                )
                return True
            except Exception as e:
                print(f'生成失敗: {e}')
                return False
        return await loop.run_in_executor(None, _run)

    tasks = []
    for chunk in chunks:
        audio_file = f'/tmp/tts_{get_text_hash(chunk + emotion)}.wav'
        if not os.path.exists(audio_file):
            user_voice = random.choice(voice_files)
            tasks.append((chunk, audio_file, _gen_one(chunk, audio_file, user_voice)))
        else:
            audio_queue.append({"type": "tts", "file": audio_file, "label": chunk})
            generated_count += 1

    if tasks:
        results = await asyncio.gather(*[t[2] for t in tasks])
        for (chunk, audio_file, _), success in zip(tasks, results):
            if success and os.path.exists(audio_file):
                audio_queue.append({"type": "tts", "file": audio_file, "label": chunk})
                generated_count += 1

    if generated_count == 0:
        await interaction.followup.send('❌ 語音生成失敗！')
        return

    if not is_playing:
        play_queue_task = asyncio.create_task(play_queue())

    await interaction.followup.send(f'🔊 已加入隊列！生成 {generated_count} 段語音')

@bot.tree.command(name="stop", description="停止播放並清空隊列")
async def slash_stop(interaction: discord.Interaction):
    global audio_queue, is_playing, play_queue_task, current_item
    audio_queue = []
    current_item = None
    if play_queue_task:
        play_queue_task.cancel()
        play_queue_task = None
    if voice_client and voice_client.is_connected() and voice_client.is_playing():
        voice_client.stop()
    is_playing = False
    await interaction.response.send_message('⏹️ 已停止所有播放！', ephemeral=True)

@bot.tree.command(name="queue", description="查看播放队列（可交互）")
async def slash_queue(interaction: discord.Interaction):
    view = QueueView(interaction.user.id)
    await interaction.response.send_message(build_queue_text(), view=view, ephemeral=True)

@bot.tree.command(name="skip", description="跳过当前播放")
async def slash_skip(interaction: discord.Interaction):
    global current_item
    if voice_client and voice_client.is_connected() and voice_client.is_playing():
        skipped = current_item["label"] if current_item else "未知"
        voice_client.stop()
        await interaction.response.send_message(f'⏭️ 已跳过: {skipped}', ephemeral=True)
    else:
        await interaction.response.send_message('❌ 没有正在播放的内容', ephemeral=True)

@bot.tree.command(name="ba", description="用112233声音唱")
@app_commands.describe(text="要唱的内容")
async def slash_ba(interaction: discord.Interaction, text: str):
    """用112233声音唱歌"""
    if not interaction.user.voice:
        await interaction.response.send_message('❌ 你不在语音频道！', ephemeral=True)
        return
    
    global voice_client, last_activity
    async with voice_lock:
        if not voice_client or not voice_client.is_connected():
            try:
                voice_client = await interaction.user.voice.channel.connect(timeout=30.0)
                last_activity = time.time()
                await start_voice_keepalive()
            except asyncio.TimeoutError:
                await interaction.response.send_message('❌ 连接超时，请稍后再试', ephemeral=True)
                return
            except Exception as e:
                await interaction.response.send_message(f'❌ 连接失败: {e}', ephemeral=True)
                return

    await interaction.response.send_message('🎤 正在生成...', ephemeral=True)

    import random
    emotions = ['高兴地', '生气地', '难过地']
    emotion = random.choice(emotions)

    chunks = split_text(text)
    text = filter_banned_words(text)
    audio_file = f'/tmp/tts_{get_text_hash(text + emotion)}.wav'

    loop = asyncio.get_event_loop()
    success = await loop.run_in_executor(None, _gen_tts_sync, '/home/mihawk/112233.wav', text, audio_file, emotion)
    if not success:
        await interaction.followup.send('❌ 生成失败', ephemeral=True)
        return

    if os.path.exists(audio_file):
        await _enqueue({"type": "tts", "file": audio_file, "label": f"🎤 {text[:30]}"})
        await interaction.followup.send('✅ 已加入队列！', ephemeral=True)

@bot.tree.command(name="bi", description="播放B站音频")
@app_commands.describe(url="B站链接")
async def slash_bi(interaction: discord.Interaction, url: str):
    """播放B站视频音频（加入队列播放）"""
    if not interaction.user.voice:
        await interaction.response.send_message('❌ 你不在语音频道！', ephemeral=True)
        return

    global voice_client, last_activity
    async with voice_lock:
        if not voice_client or not voice_client.is_connected():
            try:
                voice_client = await interaction.user.voice.channel.connect(timeout=30.0)
                last_activity = time.time()
                await start_voice_keepalive()
            except asyncio.TimeoutError:
                await interaction.response.send_message('❌ 连接超时，请稍后再试', ephemeral=True)
                return
            except Exception as e:
                await interaction.response.send_message(f'❌ 连接失败: {e}', ephemeral=True)
                return

    short_url = url.split("?")[0].split("/")[-1] if "/" in url else url[-20:]

    # 先占位防止 interaction 超时
    await interaction.response.defer()

    title = await fetch_stream_title(url)
    label = f"B站: {title[:50]}" if title else f"B站: {short_url}"

    await _enqueue({"type": "bi", "url": url, "label": label})

    position = len(audio_queue)
    status = "▶️ 即将播放" if position == 0 and not is_playing else f"📋 队列位置 #{position + (1 if is_playing else 0)}"
    await interaction.followup.send(f'🎵 {status}: {label}', ephemeral=True)

@bot.tree.command(name="live", description="播放直播音频（立即播放）")
@app_commands.describe(url="直播链接")
async def slash_live(interaction: discord.Interaction, url: str):
    """播放直播音频，立即打断当前播放，支持B站/YouTube/Twitch等"""
    import shlex

    if not interaction.user.voice:
        await interaction.response.send_message('❌ 你不在语音频道！', ephemeral=True)
        return

    global voice_client, last_activity, current_item, is_playing, play_queue_task
    async with voice_lock:
        if not voice_client or not voice_client.is_connected():
            try:
                voice_client = await interaction.user.voice.channel.connect(timeout=30.0)
                last_activity = time.time()
                await start_voice_keepalive()
            except asyncio.TimeoutError:
                await interaction.response.send_message('❌ 连接超时，请稍后再试', ephemeral=True)
                return
            except Exception as e:
                await interaction.response.send_message(f'❌ 连接失败: {e}', ephemeral=True)
                return

    await interaction.response.defer()

    title = await fetch_stream_title(url)
    short_url = url.split("?")[0].split("/")[-1] if "/" in url else url[-20:]
    label = f"🔴 直播: {title[:40]}" if title else f"🔴 直播: {short_url}"

    # 打断当前播放
    if voice_client and voice_client.is_connected() and voice_client.is_playing():
        voice_client.stop()
    current_item = None

    current_item = {"type": "live", "url": url, "label": label}
    last_activity = time.time()
    await interaction.followup.send(f'{label}', ephemeral=True)

    try:
        cmd = f'yt-dlp -f bestaudio -o - {shlex.quote(url)}'
        process = subprocess.Popen(
            cmd, shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        ffmpeg_options = {
            'options': '-vn -f s16le -ar 48000 -ac 2 -bufsize 512k'
        }
        source = discord.PCMVolumeTransformer(
            discord.FFmpegPCMAudio(process.stdout, pipe=True, **ffmpeg_options),
            volume=0.5
        )

        await asyncio.sleep(0.2)

        if voice_client and voice_client.is_connected():
            voice_client.play(source)
            while voice_client.is_playing():
                await asyncio.sleep(0.5)

        process.terminate()
        try:
            process.wait(timeout=5)
        except Exception:
            pass

    except Exception as e:
        print(f'❌ 直播播放错误: {e}')

    current_item = None

    # 恢复队列播放
    if audio_queue and voice_client and voice_client.is_connected():
        is_playing = False
        play_queue_task = asyncio.create_task(play_queue())


@bot.tree.command(name="log", description="查看进出记录")
async def slash_log(interaction: discord.Interaction):
    """查看成员进出记录"""
    if len(voice_log) == 0:
        await interaction.response.send_message('📭 暂无记录', ephemeral=True)
        return
    
    recent = voice_log[-10:]
    msg = '📋 **最近进出记录:**\n'
    for entry in recent:
        emoji = '✅' if entry['action'] == '加入' else '❌'
        msg += f'{emoji} {entry["time"]} - {entry["member"]} {entry["action"]}了 {entry["channel"]}\n'
    await interaction.response.send_message(msg, ephemeral=True)

@bot.tree.command(name="clear", description="清空队列")
async def slash_clear(interaction: discord.Interaction):
    """清空播放队列"""
    global audio_queue, current_item
    audio_queue = []
    current_item = None
    if voice_client and voice_client.is_connected() and voice_client.is_playing():
        voice_client.stop()
    for f in glob.glob('/tmp/tts_*.wav'):
        try:
            os.remove(f)
        except:
            pass
    await interaction.response.send_message('🗑️ 已清空！', ephemeral=True)

@bot.tree.command(name="list", description="查看缓存文件")
async def slash_list(interaction: discord.Interaction):
    """查看缓存的音频文件"""
    files = glob.glob('/tmp/tts_*.wav')
    if len(files) == 0:
        await interaction.response.send_message('📭 无缓存文件', ephemeral=True)
    else:
        await interaction.response.send_message(f'💾 {len(files)} 个缓存文件', ephemeral=True)

@bot.event
async def on_ready():
    print(f'✅ 已登入為 {bot.user}')
    
    # === 開發階段建議：只同步到你的測試伺服器（超快） ===
    TEST_GUILD_ID = 1091771723340316815   # 改成你的伺服器 ID，例如 123456789012345678
    guild = discord.Object(id=TEST_GUILD_ID)
    bot.tree.copy_global_to(guild=guild)
    synced = await bot.tree.sync(guild=guild)
    print(f"已在測試伺服器同步 {len(synced)} 個指令")
    
    # 上線穩定後可改用全域同步（取消註解）
    await bot.tree.sync()
    print("全域指令已同步")

def _gen_tts_sync(spk_audio_prompt, text, output_path, emo_text):
    """Run TTS generation in a thread to avoid blocking the event loop."""
    try:
        tts_engine.infer(
            spk_audio_prompt=spk_audio_prompt,
            text=text,
            output_path=output_path,
            use_emo_text=True,
            emo_alpha=0.3,
            emo_text=emo_text,
            verbose=False
        )
        return True
    except Exception as e:
        print(f'⚠️ TTS gen failed: {e}')
        return False

async def _enqueue(item):
    global audio_queue, is_playing, play_queue_task
    audio_queue.append(item)
    if not is_playing:
        play_queue_task = asyncio.create_task(play_queue())

@bot.event
async def on_voice_state_update(member, before, after):
    global voice_client, audio_queue, last_activity

    if not INDEX_TTS_AVAILABLE or member.bot:
        return

    import random
    voice_files = ['/home/mihawk/boluo.wav', '/home/mihawk/112233.wav', '/home/mihawk/112233.wav', '/home/mihawk/112233.wav']
    emotions = ['高兴地', '生气地', '难过地']
    prefixes = ['司马的', '活马的']
    name = member.global_name or member.display_name

    # 有人加入语音频道 → 自动加入
    if before.channel is None and after.channel is not None:
        target_channel = after.channel

        async with voice_lock:
            # 如果没连或者在不同频道，先切换过去
            if not voice_client or not voice_client.is_connected():
                try:
                    voice_client = await target_channel.connect(timeout=30.0)
                    last_activity = time.time()
                    await start_voice_keepalive()
                except Exception as e:
                    print(f'⚠️ Auto-join failed: {e}')
                    return
            elif voice_client.channel and voice_client.channel.id != target_channel.id:
                try:
                    await voice_client.disconnect()
                    voice_client = await target_channel.connect(timeout=30.0)
                    last_activity = time.time()
                except Exception as e:
                    print(f'⚠️ Channel switch failed: {e}')
                    return

        text = f'{random.choice(prefixes)}{name}来了'
        emotion = random.choice(emotions)
        user_voice = random.choice(voice_files)
        audio_file = f'/tmp/tts_join_{get_text_hash(text)}.wav'

        loop = asyncio.get_event_loop()
        success = await loop.run_in_executor(None, _gen_tts_sync, user_voice, text, audio_file, emotion)
        if success:
            await _enqueue({"type": "tts", "file": audio_file, "label": text})

    # 有人离开
    if (voice_client and voice_client.is_connected()
            and before.channel == voice_client.channel and after.channel is None):
        text = f'{random.choice(prefixes)}{name}走了'
        emotion = random.choice(emotions)
        user_voice = random.choice(voice_files)
        audio_file = f'/tmp/tts_leave_{get_text_hash(text)}.wav'

        loop = asyncio.get_event_loop()
        success = await loop.run_in_executor(None, _gen_tts_sync, user_voice, text, audio_file, emotion)
        if success:
            await _enqueue({"type": "tts", "file": audio_file, "label": text})

if __name__ == '__main__':
    if not TOKEN:
        print('❌ 請在 .env 設定 DISCORD_BOT_TOKEN')
    else:
        bot.run(TOKEN)