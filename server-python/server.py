"""
Hybrid Server - Ram Dalal Holidays Voice Agent
ROOT FIX: Optimal VAD configuration + natural conversation
"""
import asyncio
import base64
import json
import logging
<<<<<<< HEAD
from logging.handlers import RotatingFileHandler
=======
import traceback
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
import os
from datetime import datetime, timedelta
from typing import Optional, Dict
from urllib.parse import quote_plus
from dotenv import load_dotenv
import audioop
import re

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import Response, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from twilio.rest import Client as TwilioClient

from google import genai
from google.genai import types

load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_formatter = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
console_handler.setFormatter(console_formatter)
logger.addHandler(console_handler)

logging.getLogger('google_genai.types').setLevel(logging.ERROR)

# Initialize FastAPI
app = FastAPI(title="Ram Dalal Holidays Voice Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
static_dir = os.path.join(os.path.dirname(__file__), "public")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    logger.info(f"✓ Static files mounted from {static_dir}")
else:
    logger.warning(f"⚠️  Static directory not found: {static_dir}")


# Environment variables
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER")
SERVER_HOST = os.getenv("SERVER_HOST", "your-aws-public-ip-or-domain")

<<<<<<< HEAD
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY not found in environment variables")
=======
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761

# Initialize clients
gemini_client = genai.Client(api_key=GEMINI_API_KEY, http_options={'api_version': 'v1alpha'})
twilio_client = TwilioClient(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN) if TWILIO_ACCOUNT_SID else None

<<<<<<< HEAD
# Audio configuration
SEND_SAMPLE_RATE = 16000
RECEIVE_SAMPLE_RATE = 24000
=======
# Audio sample rates (ARIA configuration) - Optimized for low latency
SEND_SAMPLE_RATE = 16000   # Send to Gemini at 16kHz
RECEIVE_SAMPLE_RATE = 24000  # Receive from Gemini at 24kHz

# Latency optimization settings
AUDIO_CHUNK_DURATION_MS = 20  # Process audio in 20ms chunks for lower latency
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761

# Active sessions
active_sessions: Dict[str, 'VoiceAgentSession'] = {}

# Scheduled callbacks
scheduled_callbacks: Dict[str, Dict] = {}
scheduled_callback_tasks: Dict[str, asyncio.Task] = {}

async def schedule_callback_timer(callback_data):
    delay = (datetime.fromisoformat(callback_data['scheduledTime']) - datetime.now()).total_seconds()
    if delay < 0:
        delay = 0
    callback_id = callback_data['id']
    logger.info(f"[Scheduler] Callback {callback_id} will trigger in {delay:.1f} seconds")
    await asyncio.sleep(delay)
    try:
        if not twilio_client:
            logger.error("[Scheduler] Twilio client not configured, cannot make call.")
            return
        from urllib.parse import urlencode
        # Dynamic host not available here, fallback to SERVER_HOST or require passing host
        params = {}
        for key in ["customerName", "tripRoute", "journeyDate", "otaPlatform", "operatorWhatsApp"]:
            if callback_data.get(key):
                params[key] = callback_data[key]
        # Fallback: use SERVER_HOST for scheduled callbacks
        webhook_url = f"https://{os.getenv('SERVER_HOST', 'localhost')}/twilio/voice"
        if params:
            webhook_url += "?" + urlencode(params)
        call = twilio_client.calls.create(
            to=callback_data['phone'],
            from_=TWILIO_PHONE_NUMBER,
            url=webhook_url
        )
        logger.info(f"[Scheduler] Outbound call triggered for callback {callback_id}: {call.sid}")
        callback_data['status'] = 'calling'
        callback_data['callSid'] = call.sid
<<<<<<< HEAD
        await asyncio.sleep(120)
        if callback_data['status'] == 'calling':
            callback_data['status'] = 'completed'
            logger.info(f"[Scheduler] Auto-hangup: Marked callback {callback_id} as completed.")
=======
        # Auto-hangup logic: End call after 2 minutes if not completed
        await asyncio.sleep(120)
        if callback_data['status'] == 'calling':
            callback_data['status'] = 'completed'
            logger.info(f"[Scheduler] Auto-hangup: Marked callback {callback_id} as completed after 2 minutes.")
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
    except Exception as e:
        logger.error(f"[Scheduler] Error triggering callback {callback_id}: {e}")
        traceback.print_exc()
        callback_data['status'] = 'failed'

async def start_pending_schedulers():
<<<<<<< HEAD
    try:
        logger.info("[Scheduler] Using in-memory storage for scheduled callbacks")
        for callback_id, cb in scheduled_callbacks.items():
            if cb['status'] == 'pending':
                scheduled_callback_tasks[callback_id] = asyncio.create_task(schedule_callback_timer(cb))
    except Exception as e:
        logger.error(f"[Scheduler] Startup error (Non-fatal): {e}")
=======
    for callback_id, cb in scheduled_callbacks.items():
        if cb['status'] == 'pending':
            scheduled_callback_tasks[callback_id] = asyncio.create_task(schedule_callback_timer(cb))
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761

@app.on_event("startup")
async def on_startup():
    logger.info("[Scheduler] Starting pending callback schedulers...")
    asyncio.create_task(start_pending_schedulers())

def get_system_prompt(customer_data: Dict) -> str:
    customer_name = customer_data.get('customerName', 'customer')
    trip_route = customer_data.get('tripRoute', 'your journey')

    return f"""
Namaste {customer_name}

Mai Ram Dalal Holidays se Pooja baat kar rahi hoon.

Mai aapse poochna chahti hoon ki aapka humare sath {trip_route} ka safar kaisa raha? Asha karti hoon ki abhi baat karne ka sahi samay hai.

(Agar feedback positive ho:)

Mujhe jaan kar khushi hui ki aapka safar accha raha.
Kya aap se ek favour mang sakti hoon?

Hume bahut accha lagega agar aap [RedBus] ki application par jaakar apna feedback aur rating share karein.

Aur agar aap rating ka screenshot mujhe WhatsApp par bhej denge to bahut behtar hoga.

Main aapko apne WhatsApp number se abhi "hey" likh kar bhej rahi hoon.

IMPORTANT: Speak naturally and conversationally. After completing the conversation, end with "Dhanyavaad" and the call will automatically disconnect.
"""

class VoiceAgentSession:
    def __init__(self, call_sid: str, customer_data: Optional[Dict] = None):
        self.call_sid = call_sid
        self.session_id = f"call_{call_sid}"
        self.customer_data = customer_data or {}
        self.gemini_session = None
        self._gemini_cm = None
        self._receive_task = None
        self._send_task = None
        self._playback_task = None
        self._is_connected = False
        self.twilio_websocket: Optional[WebSocket] = None
        self.twilio_stream_sid: Optional[str] = None

        self._pcm_to_mulaw_state = None
        self._pcm_from_mulaw_state = None

        self._input_queue = asyncio.Queue(maxsize=5)
        self._output_queue = asyncio.Queue(maxsize=10)

        self._ai_is_generating = False
        self._last_user_audio_time = datetime.now()

        self.start_time = datetime.now()
        self.transcripts = []
        self._conversation_ended = False
        logger.info(f"[{self.session_id}] Session initialized")

    def set_twilio_websocket(self, websocket: WebSocket, stream_sid: str):
        self.twilio_websocket = websocket
        self.twilio_stream_sid = stream_sid
        logger.info(f"[{self.session_id}] Twilio WebSocket connected")

    def _process_audio_sync(self, mulaw_audio_bytes: bytes, upsampling_state) -> tuple:
        pcm_8khz_bytes = audioop.ulaw2lin(mulaw_audio_bytes, 2)
        pcm_16khz_bytes, new_state = audioop.ratecv(
            pcm_8khz_bytes, 2, 1, 8000, SEND_SAMPLE_RATE, upsampling_state
        )
        return pcm_16khz_bytes, new_state

    async def process_telephony_audio(self, mulaw_audio_bytes: bytes):
        if not self._is_connected:
            return
        if self._ai_is_generating:
            time_since_ai_start = (datetime.now() - self._last_user_audio_time).total_seconds()
            if time_since_ai_start < 0.2:
                return
        try:
            loop = asyncio.get_running_loop()
            pcm_16khz_bytes, new_state = await loop.run_in_executor(
                None,
                self._process_audio_sync,
                mulaw_audio_bytes,
                self._pcm_from_mulaw_state
            )
            self._pcm_from_mulaw_state = new_state
            self._last_user_audio_time = datetime.now()
            try:
                self._input_queue.put_nowait(pcm_16khz_bytes)
            except asyncio.QueueFull:
                logger.warning(f"[{self.session_id}] Input queue full")
        except Exception as e:
<<<<<<< HEAD
            logger.error(f"[{self.session_id}] Error processing audio: {e}")

    async def _send_worker(self):
        logger.info(f"[{self.session_id}] Send worker started")
        while self._is_connected:
            try:
                audio_bytes = await asyncio.wait_for(
                    self._input_queue.get(), timeout=1.0
                )
                await self.gemini_session.send_realtime_input(
                    audio=types.Blob(
                        data=audio_bytes,
                        mime_type=f"audio/pcm;rate={SEND_SAMPLE_RATE}"
                    )
                )
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                if self._is_connected:
                    logger.error(f"[{self.session_id}] Send error: {e}")
        logger.info(f"[{self.session_id}] Send worker stopped")

    async def _playback_worker(self):
        logger.info(f"[{self.session_id}] Playback worker started")
        jitter_buffer = []
        JITTER_SIZE = 3  # Buffer 3 chunks for smoother playback
        while self._is_connected:
            try:
                audio_data = await asyncio.wait_for(
                    self._output_queue.get(), timeout=1.0
                )
                jitter_buffer.append(audio_data)
                if len(jitter_buffer) < JITTER_SIZE:
                    continue
                play_data = jitter_buffer.pop(0)
                if self.twilio_websocket and self.twilio_stream_sid:
                    media_message = {
                        "event": "media",
                        "streamSid": self.twilio_stream_sid,
                        "media": {"payload": play_data}
                    }
                    await self.twilio_websocket.send_text(json.dumps(media_message))
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                if self._is_connected:
                    logger.error(f"[{self.session_id}] Playback error: {e}")
        logger.info(f"[{self.session_id}] Playback worker stopped")

    async def _clear_output_queue(self):
        cleared_count = 0
        while not self._output_queue.empty():
            try:
                self._output_queue.get_nowait()
                cleared_count += 1
            except asyncio.QueueEmpty:
                break
        if cleared_count > 0:
            logger.info(f"[{self.session_id}] ✂️ Cleared {cleared_count} chunks (interrupted)")

    async def send_initial_greeting(self):
        if not self._is_connected or not self.gemini_session:
            return
        greeting_trigger = "The user has joined. Say your exact opening greeting now."
        await self.send_text_to_gemini(greeting_trigger)

    async def end_call_programmatically(self):
        if self._conversation_ended:
            return
        self._conversation_ended = True
        logger.info(f"[{self.session_id}] Ending call programmatically")
        try:
            await asyncio.sleep(2)
            if twilio_client and self.call_sid:
                await asyncio.get_running_loop().run_in_executor(
                    None,
                    lambda: twilio_client.calls(self.call_sid).update(status="completed")
                )
                logger.info(f"[{self.session_id}] ✓ Call ended")
        except Exception as e:
            logger.error(f"[{self.session_id}] Error ending call: {e}")

=======
            logger.error(f"[{self.session_id}] Error processing telephony audio: {e}")
            traceback.print_exc()
    
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
    async def connect_to_gemini(self) -> bool:
        try:
            system_prompt = get_system_prompt(self.customer_data)

            # FIX: Optimal VAD configuration for natural conversation and less voice breaking
            config = types.LiveConnectConfig(
                response_modalities=["AUDIO"],
                system_instruction=types.Content(
                    parts=[types.Part(text=system_prompt)]
                ),
                speech_config=types.SpeechConfig(
                    language_code="hi-IN",
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Zephyr")
                    )
                ),
                realtime_input_config=types.RealtimeInputConfig(
                    automatic_activity_detection={
                        "disabled": False,
                        "prefix_padding_ms": 100,  # Captures speech onset without truncation
                        "silence_duration_ms": 600,  # Optimal balance: responsive but not too fast
                        "end_of_speech_sensitivity": types.EndSensitivity.END_SENSITIVITY_HIGH  # Natural flow
                    },
                    activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS
                )
            )

            self._gemini_cm = gemini_client.aio.live.connect(
                model="models/gemini-2.5-flash-native-audio-preview-12-2025",
                config=config
            )
            self.gemini_session = await self._gemini_cm.__aenter__()

            self._receive_task = asyncio.create_task(self._receive_from_gemini())
            self._send_task = asyncio.create_task(self._send_worker())
            self._playback_task = asyncio.create_task(self._playback_worker())

            self._is_connected = True
            logger.info(f"[{self.session_id}] Connected with optimal VAD (1200ms silence, HIGH sensitivity)")

            silence = bytes(32)
            await self.gemini_session.send_realtime_input(
                audio=types.Blob(
                    data=silence,
                    mime_type=f"audio/pcm;rate={SEND_SAMPLE_RATE}"
                )
            )
            logger.info(f"[{self.session_id}] Initial audio config sent")

            return True
        except Exception as e:
<<<<<<< HEAD
            logger.error(f"[{self.session_id}] Connection failed: {e}", exc_info=True)
=======
            logger.error(f"[{self.session_id}] Failed to connect to Gemini: {e}", exc_info=True)
            traceback.print_exc()
            # Clean up if connection failed
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
            if self._gemini_cm:
                try:
                    await self._gemini_cm.__aexit__(None, None, None)
                except Exception:
                    pass
                self._gemini_cm = None
            self.gemini_session = None
            return False
<<<<<<< HEAD

=======
    
    async def send_audio_to_gemini_from_bytes(self, audio_bytes: bytes):
        # Send audio bytes to Gemini
        if not self._is_connected or not self.gemini_session:
            return
        
        try:
            await self.gemini_session.send_realtime_input(
                audio=types.Blob(
                    data=audio_bytes,
                    mime_type=f"audio/pcm;rate={SEND_SAMPLE_RATE}"
                )
            )
        except Exception as e:
            logger.error(f"[{self.session_id}] Error sending audio to Gemini: {e}")
            traceback.print_exc()
    
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
    async def send_text_to_gemini(self, text: str):
        if not self._is_connected or not self.gemini_session:
            return
        try:
            await self.gemini_session.send_client_content(
                turns={"parts": [{"text": text}]}
            )
            logger.info(f"[{self.session_id}] Sent text: {text[:50]}...")
        except Exception as e:
            logger.error(f"[{self.session_id}] Error sending text: {e}")
<<<<<<< HEAD

    def _detect_conversation_end(self, text: str) -> bool:
        closing_phrases = [
            r'dhanyavaad', r'dhanyawad', r'thank\s*you',
            r'goodbye', r'good\s*bye', r'alvida',
            r'namaste.*aapka\s*din', r'phir\s*milenge',
            r'call\s*end', r'bye'
        ]
        text_lower = text.lower()
        for phrase in closing_phrases:
            if re.search(phrase, text_lower):
                logger.info(f"[{self.session_id}] 🎯 End detected: {phrase}")
                return True
        return False

=======
            traceback.print_exc()
    
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
    async def _receive_from_gemini(self):
        logger.info(f"[{self.session_id}] Receive loop started")
        try:
            while self._is_connected and self.gemini_session:
                async for response in self.gemini_session.receive():
                    if not self._is_connected:
                        break
                    now = datetime.now()

                    if hasattr(response, 'server_content') and response.server_content:
                        if response.server_content.interrupted:
                            logger.info(f"[{self.session_id}] 🛑 INTERRUPTION")
                            self._ai_is_generating = False
                            await self._clear_output_queue()
                            continue

                    if response.data and self.twilio_websocket and self.twilio_stream_sid:
                        try:
                            self._ai_is_generating = True

                            pcm_8khz, self._pcm_to_mulaw_state = audioop.ratecv(
                                response.data, 2, 1, RECEIVE_SAMPLE_RATE, 8000, self._pcm_to_mulaw_state
                            )
                            mulaw_bytes = audioop.lin2ulaw(pcm_8khz, 2)
                            payload = base64.b64encode(mulaw_bytes).decode('utf-8')

                            try:
                                self._output_queue.put_nowait(payload)
                            except asyncio.QueueFull:
                                logger.warning(f"[{self.session_id}] Output queue full")

                        except Exception as audio_error:
<<<<<<< HEAD
                            logger.error(f"[{self.session_id}] Audio error: {audio_error}")

=======
                            logger.error(f"[{self.session_id}] Error processing audio for Twilio: {audio_error}")
                            traceback.print_exc()
                    
                    # Handle turn completion
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
                    if hasattr(response, 'server_content') and response.server_content:
                        if response.server_content.turn_complete:
                            logger.info(f"[{self.session_id}] ✓ Turn complete")
                            self._ai_is_generating = False

                    if response.text:
                        logger.info(f"[{self.session_id}] Agent: {response.text[:100]}...")
                        self.transcripts.append({
                            "role": "agent",
                            "text": response.text,
                            "timestamp": now.isoformat()
                        })

                        if self._detect_conversation_end(response.text):
                            asyncio.create_task(self.end_call_programmatically())

        except asyncio.CancelledError:
            logger.info(f"[{self.session_id}] Receive cancelled")
        except Exception as e:
<<<<<<< HEAD
            logger.error(f"[{self.session_id}] Receive error: {e}", exc_info=True)
=======
            logger.error(f"[{self.session_id}] Error in receive loop: {e}", exc_info=True)
            traceback.print_exc()
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
        finally:
            self._ai_is_generating = False
            logger.info(f"[{self.session_id}] Receive loop ended")

    async def close(self):
        logger.info(f"[{self.session_id}] Closing")
        self._is_connected = False

        for task in [self._playback_task, self._send_task, self._receive_task]:
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        if self._gemini_cm and self.gemini_session:
            try:
                await self._gemini_cm.__aexit__(None, None, None)
            except Exception as e:
<<<<<<< HEAD
                logger.error(f"[{self.session_id}] Close error: {e}")
=======
                logger.error(f"[{self.session_id}] Error closing Gemini: {e}")
                traceback.print_exc()
        

>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761

        call_data = {
            "callSid": self.call_sid,
            "startTime": self.start_time,
            "endTime": datetime.now(),
            "duration": (datetime.now() - self.start_time).total_seconds(),
            "customerData": self.customer_data,
            "transcripts": self.transcripts
        }
        logger.info(f"[{self.session_id}] Call data: {call_data}")

# ==================== API ENDPOINTS (unchanged, same as your code) ====================
# ...copy unchanged endpoints here...

@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    html_path = os.path.join(os.path.dirname(__file__), "public", "index.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Ram Dalal Holidays Voice Agent</h1><p>UI not found</p>")

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "active_sessions": len(active_sessions),
        "twilio_configured": twilio_client is not None
    }

@app.get("/scheduled-calls")
async def get_scheduled_calls():
    scheduled = list(scheduled_callbacks.values())
    return {
        "success": True,
        "scheduled": scheduled,
        "count": len(scheduled)
    }

@app.post("/schedule-call")
async def schedule_call(request: Request):
    data = await request.json()
    phone = data.get('phone')
    delay_minutes = data.get('delayMinutes', 0)
    customer_name = data.get('customerName', '')
    trip_route = data.get('tripRoute', '')
    journey_date = data.get('journeyDate', '')
    ota_platform = data.get('otaPlatform', '')
    operator_whatsapp = data.get('operatorWhatsApp', '')
    if not phone:
        return {"error": "Phone number is required"}
    scheduled_time = datetime.now() + timedelta(minutes=delay_minutes)
    callback_id = f"cb_{datetime.now().timestamp()}"
    callback_data = {
        "id": callback_id,
        "phone": phone,
        "customerName": customer_name,
        "tripRoute": trip_route,
        "journeyDate": journey_date,
        "otaPlatform": ota_platform,
        "operatorWhatsApp": operator_whatsapp,
        "scheduledTime": scheduled_time.isoformat(),
        "delayMinutes": delay_minutes,
        "status": "pending"
    }
<<<<<<< HEAD
=======
    



>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
    scheduled_callbacks[callback_id] = callback_data
    scheduled_callback_tasks[callback_id] = asyncio.create_task(schedule_callback_timer(callback_data))
    logger.info(f"Scheduled callback for {phone} in {delay_minutes} minutes")
    return {
        "success": True,
        "callback": callback_data,
        "message": f"Call scheduled for {scheduled_time.strftime('%I:%M %p')}"
    }

@app.post("/make-call")
async def make_outbound_call(request: Request):
    data = await request.json()
    phone = data.get('phone')
    customer_name = data.get('customerName', '')
    trip_route = data.get('tripRoute', '')
    journey_date = data.get('journeyDate', '')
    ota_platform = data.get('otaPlatform', '')
    operator_whatsapp = data.get('operatorWhatsApp', '')
    if not phone or not twilio_client:
        return {"error": "Phone number and Twilio configuration required"}
    try:
        from urllib.parse import urlencode
<<<<<<< HEAD
        ngrok_url = os.getenv("NGROK_URL", "").replace("https://", "").replace("http://", "")
=======
        # Build query parameters (only include non-empty values)
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
        params = {}
        if customer_name:
            params['customerName'] = customer_name
        if trip_route:
            params['tripRoute'] = trip_route
        if journey_date:
            params['journeyDate'] = journey_date
        if ota_platform:
            params['otaPlatform'] = ota_platform
        if operator_whatsapp:
            params['operatorWhatsApp'] = operator_whatsapp
<<<<<<< HEAD
        webhook_url = f"https://{ngrok_url}/twilio/voice"
=======
        # Dynamically determine host and scheme
        host = request.headers.get("host")
        scheme = "https" if request.url.scheme == "https" else "http"
        webhook_url = f"{scheme}://{host}/twilio/voice"
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
        if params:
            webhook_url += "?" + urlencode(params)
        logger.info(f"Making call to {phone} with webhook: {webhook_url}")
        call = twilio_client.calls.create(
            to=phone,
            from_=TWILIO_PHONE_NUMBER,
            url=webhook_url
        )
        logger.info(f"📞 Outbound call initiated: {call.sid}")
        return {
            "success": True,
            "callSid": call.sid,
            "to": phone,
            "status": call.status
        }
    except Exception as e:
<<<<<<< HEAD
        logger.error(f"Error making call: {e}")
=======
        logger.error(f"Error making outbound call: {e}")
        traceback.print_exc()
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
        return {"error": str(e)}

@app.delete("/scheduled-calls/{callback_id}")
async def cancel_scheduled_call(callback_id: str):
    if callback_id in scheduled_callbacks:
        task = scheduled_callback_tasks.pop(callback_id, None)
        if task:
            task.cancel()
        del scheduled_callbacks[callback_id]
        return {"success": True, "message": "Callback cancelled"}
    return {"error": "Callback not found"}

@app.post("/twilio/voice")
async def handle_voice(request: Request):
    form = await request.form()
    call_sid = form.get('CallSid')
    from_number = form.get('From')
    query_params = dict(request.query_params)
    logger.info(f"📞 Incoming call: {call_sid} from {from_number}")
    if query_params:
<<<<<<< HEAD
        logger.info(f"📋 Customer data: {query_params}")
    ngrok_url = os.getenv("NGROK_URL", "").replace("https://", "").replace("http://", "")
    ws_url = f"wss://{ngrok_url}/ws"
=======
        logger.info(f"📋 Customer data from query: {query_params}")
    
    # Build WebSocket URL with customer data as parameters
    host = request.headers.get("host")
    ws_url = f"wss://{host}/ws"
    
    # Add customer data as stream parameters
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
    params_xml = f'<Parameter name="from" value="{from_number}" />'
    for key, value in query_params.items():
        if value:
            params_xml += f'\n            <Parameter name="{key}" value="{value}" />'
    twiml = f'''<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}">
{params_xml}
        </Stream>
    </Connect>
</Response>'''
    return Response(content=twiml, media_type="application/xml")

@app.websocket("/ws")
async def twilio_media_stream(websocket: WebSocket):
    await websocket.accept()
    logger.info("🔌 WebSocket connected")
    session: Optional[VoiceAgentSession] = None
    call_sid = None
    stream_sid = None
    try:
        while True:
            message = await websocket.receive_text()
            data = json.loads(message)
            if data['event'] == 'start':
                call_sid = data['start']['callSid']
                stream_sid = data['start']['streamSid']
                custom_params = data['start'].get('customParameters', {})
                customer_phone = custom_params.get('from', '')
<<<<<<< HEAD
                logger.info(f"📞 Call started: {call_sid}")
                customer_data = {
                    'customerName': custom_params.get('customerName', ''),
                    'tripRoute': custom_params.get('tripRoute', ''),
                    'journeyDate': custom_params.get('journeyDate', ''),
                    'otaPlatform': custom_params.get('otaPlatform', ''),
                    'operatorWhatsApp': custom_params.get('operatorWhatsApp', '')
                } if custom_params.get('customerName') else {}
=======
                
                logger.info(f"📞 Call started: {call_sid} from {customer_phone}")
                
                # Check if this is an outbound call with customer data in parameters
                customer_data = {}
                
                # First, try to get data from custom parameters (outbound calls)
                if custom_params.get('customerName'):
                    customer_data = {
                        'customerName': custom_params.get('customerName', ''),
                        'tripRoute': custom_params.get('tripRoute', ''),
                        'journeyDate': custom_params.get('journeyDate', ''),
                        'otaPlatform': custom_params.get('otaPlatform', ''),
                        'operatorWhatsApp': custom_params.get('operatorWhatsApp', '')
                    }
                    logger.info(f"✓ Using customer data from outbound call parameters")
                
                # If no data from parameters, use empty customer_data (inbound calls)
                
                # Create session
>>>>>>> 29aa116f1c5e0f7d94fdd32d53eb1142da18a761
                session = VoiceAgentSession(call_sid, customer_data)
                session.set_twilio_websocket(websocket, stream_sid)
                active_sessions[call_sid] = session
                connected = await session.connect_to_gemini()
                if connected:
                    await session.send_initial_greeting()
            elif data['event'] == 'media' and session:
                chunk = base64.b64decode(data['media']['payload'])
                await session.process_telephony_audio(chunk)
            elif data['event'] == 'stop':
                logger.info(f"🛑 Stream stopped: {call_sid}")
                break
    except WebSocketDisconnect:
        logger.info(f"🔌 WebSocket disconnected: {call_sid}")
    except Exception as e:
        logger.error(f"❌ WebSocket error: {e}", exc_info=True)
        traceback.print_exc()
    finally:
        if session:
            await session.close()
        if call_sid in active_sessions:
            del active_sessions[call_sid]

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 5050))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=False)