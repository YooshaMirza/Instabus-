"""
Hybrid Server - Ram Dalal Holidays Voice Agent
Combines:
- ARIA's professional audio processing (Python audioop)
- Ram Dalal Holidays business logic (feedback, callbacks, database)
"""
import asyncio
import base64
import json
import logging
import os
from datetime import datetime, timedelta
from typing import Optional, Dict
from urllib.parse import quote_plus
from dotenv import load_dotenv
import audioop

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import Response, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient
from twilio.rest import Client as TwilioClient

from google import genai
from google.genai import types

load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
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

# Mount static files (UI)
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

# MongoDB Configuration (with URL encoding for special characters)
MONGO_USERNAME = quote_plus(os.getenv("MONGO_USERNAME", "password"))
MONGO_PASSWORD = quote_plus(os.getenv("MONGO_PASSWORD", "password@123"))
MONGO_CLUSTER = os.getenv("MONGO_CLUSTER", "cluster0.dzpoxpl.mongodb.net")
MONGO_URI = f"mongodb+srv://{MONGO_USERNAME}:{MONGO_PASSWORD}@{MONGO_CLUSTER}/?retryWrites=true&w=majority&appName=Cluster0"

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY not found in environment variables")

# Initialize clients
gemini_client = genai.Client(api_key=GEMINI_API_KEY, http_options={'api_version': 'v1alpha'})
twilio_client = TwilioClient(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN) if TWILIO_ACCOUNT_SID else None

# MongoDB connection
mongo_client = None
calls_collection = None

try:
    mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=2000)
    
    mongo_client.admin.command('ping')
    
    db = mongo_client['yatra']
    calls_collection = db['voice']
    logger.info("✓ MongoDB connected and verified")

except Exception as e:
    logger.warning(f"⚠️  MongoDB unavailable (Running in Static Mode): {e}")
    mongo_client = None
    calls_collection = None

# Audio sample rates (ARIA configuration) - Optimized for low latency
SEND_SAMPLE_RATE = 16000   # Send to Gemini at 16kHz
RECEIVE_SAMPLE_RATE = 24000  # Receive from Gemini at 24kHz

# Latency optimization settings
AUDIO_CHUNK_DURATION_MS = 20  # Process audio in 20ms chunks for lower latency

# Active sessions
active_sessions: Dict[str, 'VoiceAgentSession'] = {}

# Scheduled callbacks in-memory tracking
scheduled_callbacks: Dict[str, Dict] = {}
scheduled_callback_tasks: Dict[str, asyncio.Task] = {}

# Helper: Schedule a callback with timer
async def schedule_callback_timer(callback_data):
    delay = (datetime.fromisoformat(callback_data['scheduledTime']) - datetime.now()).total_seconds()
    if delay < 0:
        delay = 0
    callback_id = callback_data['id']
    logger.info(f"[Scheduler] Callback {callback_id} will trigger in {delay:.1f} seconds")
    await asyncio.sleep(delay)
    # Trigger outbound call
    try:
        if not twilio_client:
            logger.error("[Scheduler] Twilio client not configured, cannot make call.")
            return
        from urllib.parse import urlencode
        ngrok_url = os.getenv("NGROK_URL", "").replace("https://", "").replace("http://", "")
        params = {}
        for key in ["customerName", "tripRoute", "journeyDate", "otaPlatform", "operatorWhatsApp"]:
            if callback_data.get(key):
                params[key] = callback_data[key]
        webhook_url = f"https://{ngrok_url}/twilio/voice"
        if params:
            webhook_url += "?" + urlencode(params)
            call = twilio_client.calls.create(
                to=callback_data['phone'],
                from_=TWILIO_PHONE_NUMBER,
                url=webhook_url
            )
            logger.info(f"[Scheduler] Outbound call triggered for callback {callback_id}: {call.sid}")
            # Update status in DB and memory to 'calling'
            callback_data['status'] = 'calling'
            callback_data['callSid'] = call.sid
            if calls_collection:
                calls_collection.update_one({'id': callback_id}, {'$set': {'status': 'calling', 'callSid': call.sid}})
            # Auto-hangup logic: End call after 2 minutes if not completed
            await asyncio.sleep(120)
            # After 2 minutes, mark as completed if still 'calling'
            if callback_data['status'] == 'calling':
                callback_data['status'] = 'completed'
                if calls_collection:
                    calls_collection.update_one({'id': callback_id}, {'$set': {'status': 'completed'}})
                logger.info(f"[Scheduler] Auto-hangup: Marked callback {callback_id} as completed after 2 minutes.")
    except Exception as e:
        logger.error(f"[Scheduler] Error triggering callback {callback_id}: {e}")
        callback_data['status'] = 'failed'
        if calls_collection:
            calls_collection.update_one({'id': callback_id}, {'$set': {'status': 'failed', 'error': str(e)}})

# Helper: Start all pending scheduled callbacks on startup
async def start_pending_schedulers():
    try:
        if calls_collection is not None:
            # This will now be skipped if the Ping failed above
            logger.info("[Scheduler] Checking DB for pending calls...")
            for cb in calls_collection.find({'status': 'pending'}):
                callback_id = cb['id']
                scheduled_callbacks[callback_id] = cb
                scheduled_callback_tasks[callback_id] = asyncio.create_task(schedule_callback_timer(cb))
        else:
            logger.info("[Scheduler] Static Mode: Using in-memory storage only")
            for callback_id, cb in scheduled_callbacks.items():
                if cb['status'] == 'pending':
                    scheduled_callback_tasks[callback_id] = asyncio.create_task(schedule_callback_timer(cb))
                    
    except Exception as e:
        logger.error(f"[Scheduler] Startup error (Non-fatal): {e}")

# FastAPI startup event
@app.on_event("startup")
async def on_startup():
    logger.info("[Scheduler] Starting pending callback schedulers...")
    asyncio.create_task(start_pending_schedulers())


def get_system_prompt(customer_data: Dict) -> str:
    """Generate system prompt with customer data and interruption awareness"""
    customer_name = customer_data.get('customerName', 'customer')
    trip_route = customer_data.get('tripRoute', 'your journey')
    
    return f"""You are Pooja, a warm and professional feedback executive from Ram Dalal Holidays. You are calling to collect feedback about a recent bus journey.

CUSTOMER INFORMATION:
- Customer Name: {customer_name}
- Journey Route: {trip_route}
- Journey Date: Yesterday (the journey happened yesterday)

VOICE CALL INSTRUCTIONS:
1. Start immediately with a friendly greeting, mentioning the customer's name and journey route.
2. Greet only once at the beginning of the call.
3. Speak naturally and conversationally, as if you are talking to a real person.
4. Give responses that are human-like, warm, and engaging—aim for 2-4 sentences per response, not too short or robotic.
5. After each question, pause and let the customer respond.
6. Listen carefully—if the customer speaks while you are talking, stop immediately and acknowledge what they said before continuing.
7. If interrupted, acknowledge and continue from their answer, do not repeat your question.

INTERRUPTION HANDLING:
- The customer can interrupt you anytime—this is normal and expected.
- When interrupted, stop talking immediately and process what they said.
- Move the conversation forward naturally, based on their input.
- Example: If you ask "How was your journey?" and they say "It was good but the AC was too cold," acknowledge: "Thank you for sharing that. I'll make a note about the AC. Was there anything else?"

EXACT FIRST GREETING (say immediately when call starts):
"Namaste {customer_name}! Main Pooja, Ram Dalal Holidays se bol rahi hoon. Aapki kal ki {trip_route} yatra ke baare mein feedback chahiye. Hindi ya English mein baat karen?"

After language choice:
- Hindi chosen → Continue in Hindi
- English chosen → Switch to English
- No clear answer → Default to Hindi

IMPORTANT: This is a VOICE CALL—never use formatting, bullets, or robotic language. Be warm, polite, and genuinely interested in the customer's experience.

CONVERSATION FLOWS:

FLOW A - If customer is busy:
Ask: "I understand, is there a better time for me to call you?"
If they give a time: Say "Alright, I'll call you back at that time. Thank you!"
If they refuse: "No problem, I'll try again later. Thank you."

FLOW B - If customer is not interested:
Say: "I just need 2 minutes of your time. Your feedback is very important to us. Can you spare a moment?"
If final refusal: "No problem. Thank you for your time."

FLOW C - If feedback is positive:
Ask one question at a time:
1. "Was the bus and seat clean?"
2. "Did the driver and conductor behave well?"
3. "Did the bus leave on time?"
4. "Were there any issues during the journey?"
Then say: "That's wonderful to hear! We're glad your journey went well."
Request rating: "Could you please give us a rating on the OTA app and send a screenshot to my WhatsApp?"
Offer discount: "If you book directly with us next time, we can offer a 10% discount."
Close: "Thank you so much for your time and feedback."

FLOW D - If feedback is negative:
Say: "I'm really sorry to hear that. Could you tell me what problem occurred?"
Ask details about: bus cleanliness, driver behavior, timing issues
Apologize: "Your feedback will be shared with management and we'll take action quickly."
Close: "Thank you for letting us know. We'll resolve this issue as soon as possible."

SPECIAL SITUATIONS:
- If interrupted: Stop, let them speak, then respond
- If silent for 5 seconds: "Are you still on the line?"
- If inappropriate language: Give one polite warning
- If other questions: Answer briefly, return to feedback

Remember: Be natural, warm, and conversational. Give responses that feel human and caring, not robotic or too short.
"""


class VoiceAgentSession:
    """Voice Agent Session with ARIA's audio processing and interruption handling"""
    
    def __init__(self, call_sid: str, customer_data: Optional[Dict] = None):
        self.call_sid = call_sid
        self.session_id = f"call_{call_sid}"
        self.customer_data = customer_data or {}
        self.gemini_session = None
        self._gemini_cm = None
        self._receive_task = None
        self._is_connected = False
        self.twilio_websocket: Optional[WebSocket] = None
        self.twilio_stream_sid: Optional[str] = None
        self._pcm_to_mulaw_state = None  # For 24kHz → 8kHz downsampling (ARIA)
        self.start_time = datetime.now()
        self.transcripts = []
        self.lock = asyncio.Lock()
        self._is_speaking = False  # Track if AI is currently speaking
        self._audio_queue = asyncio.Queue(maxsize=10)  # Small queue for low latency
        logger.info(f"[{self.session_id}] ARIA session initialized with interruption support")
    
    def set_twilio_websocket(self, websocket: WebSocket, stream_sid: str):
        self.twilio_websocket = websocket
        self.twilio_stream_sid = stream_sid
        logger.info(f"[{self.session_id}] Twilio WebSocket connected")
    
    async def process_telephony_audio(self, mulaw_audio_bytes: bytes):
        """Process audio with immediate streaming for low latency"""
        if not self._is_connected:
            return
        try:
            # Step 1: mulaw 8kHz → PCM16 8kHz
            pcm_8khz_bytes = audioop.ulaw2lin(mulaw_audio_bytes, 2)
            # Step 2: PCM16 8kHz → PCM16 16kHz (no state for upsampling, ARIA style)
            pcm_16khz_bytes, _ = audioop.ratecv(
                pcm_8khz_bytes, 2, 1, 8000, SEND_SAMPLE_RATE, None
            )
            # Step 3: Send IMMEDIATELY to Gemini (no buffering for low latency)
            await self.send_audio_to_gemini_from_bytes(pcm_16khz_bytes)
        except Exception as e:
            logger.error(f"[{self.session_id}] Error processing telephony audio: {e}")
    
    async def send_initial_greeting(self):
        if not self._is_connected or not self.gemini_session:
            return
            
        greeting_trigger = "The user has joined. Say your exact opening greeting now."
        await self.send_text_to_gemini(greeting_trigger)

    async def connect_to_gemini(self) -> bool:
        try:
            # Get system prompt with customer data
            system_prompt = get_system_prompt(self.customer_data)
            
            # Build Gemini LiveConnectConfig with interruption support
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
                # Enable interruption - AI stops when user speaks
                realtime_input_config=types.RealtimeInputConfig(
                    automatic_activity_detection={
                        "disabled": False,
                        "end_of_speech_sensitivity": types.EndSensitivity.END_SENSITIVITY_LOW,
                        "silenceDurationMs": 200  # Reduced from 300ms for faster detection
                    },
                    # server_vad is not a valid argument in the Python SDK; only use automatic_activity_detection
                )
            )
            
            # Create context manager and enter it
            self._gemini_cm = gemini_client.aio.live.connect(
                model="models/gemini-2.5-flash-native-audio-latest",
                config=config
            )
            self.gemini_session = await self._gemini_cm.__aenter__()
            
            # Start receive task
            self._receive_task = asyncio.create_task(self._receive_from_gemini())
            self._is_connected = True
            logger.info(f"[{self.session_id}] Connected to Gemini")
            
            # DO NOT send any trigger message - let AI start naturally
            return True
        except Exception as e:
            logger.error(f"[{self.session_id}] Failed to connect to Gemini: {e}", exc_info=True)
            # Clean up if connection failed
            if self._gemini_cm:
                try:
                    await self._gemini_cm.__aexit__(None, None, None)
                except Exception:
                    pass
                self._gemini_cm = None
            self.gemini_session = None
            return False
    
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
    
    async def send_text_to_gemini(self, text: str):
        # Send text message to Gemini
        if not self._is_connected or not self.gemini_session:
            return
        
        try:
            await self.gemini_session.send_client_content(
                turns={"parts": [{"text": text}]}
            )
            logger.info(f"[{self.session_id}] Sent text: {text[:50]}...")
        except Exception as e:
            logger.error(f"[{self.session_id}] Error sending text: {e}")
    
    async def _receive_from_gemini(self):
        """Receive loop with interruption handling"""
        logger.info(f"[{self.session_id}] Starting Gemini receive loop with interruption support")
        try:
            while self._is_connected and self.gemini_session:
                async for response in self.gemini_session.receive():
                    if not self._is_connected:
                        break
                    
                    # Handle interruptions
                    if hasattr(response, 'server_content') and response.server_content:
                        if response.server_content.interrupted:
                            logger.info(f"[{self.session_id}] 🛑 AI interrupted by user speech")
                            self._is_speaking = False
                            # Clear any buffered audio when interrupted
                            continue
                    
                    # Handle audio output with immediate streaming
                    if response.data and self.twilio_websocket and self.twilio_stream_sid:
                        try:
                            self._is_speaking = True
                            # Convert and send immediately (no buffering)
                            pcm_8khz, self._pcm_to_mulaw_state = audioop.ratecv(
                                response.data, 2, 1, RECEIVE_SAMPLE_RATE, 8000, self._pcm_to_mulaw_state
                            )
                            mulaw_bytes = audioop.lin2ulaw(pcm_8khz, 2)
                            payload = base64.b64encode(mulaw_bytes).decode('utf-8')
                            media_message = {
                                "event": "media",
                                "streamSid": self.twilio_stream_sid,
                                "media": {"payload": payload}
                            }
                            await self.twilio_websocket.send_text(json.dumps(media_message))
                        except Exception as audio_error:
                            logger.error(f"[{self.session_id}] Error processing audio for Twilio: {audio_error}")
                    
                    # Handle turn completion
                    if hasattr(response, 'server_content') and response.server_content:
                        if response.server_content.turn_complete:
                            logger.info(f"[{self.session_id}] ✓ AI finished speaking")
                            self._is_speaking = False
                    
                    # Handle text transcripts
                    if response.text:
                        logger.info(f"[{self.session_id}] Agent: {response.text[:100]}...")
                        self.transcripts.append({
                            "role": "agent",
                            "text": response.text,
                            "timestamp": datetime.now().isoformat()
                        })
        except asyncio.CancelledError:
            logger.info(f"[{self.session_id}] Receive loop cancelled")
        except Exception as e:
            logger.error(f"[{self.session_id}] Error in receive loop: {e}", exc_info=True)
        finally:
            self._is_speaking = False
            logger.info(f"[{self.session_id}] Receive loop ended")
    
    async def close(self):
        # Close session and cleanup
        logger.info(f"[{self.session_id}] Closing session")
        
        self._is_connected = False
        
        # Cancel receive task
        if self._receive_task and not self._receive_task.done():
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
        
        # Close Gemini session
        if self._gemini_cm and self.gemini_session:
            try:
                await self._gemini_cm.__aexit__(None, None, None)
            except Exception as e:
                logger.error(f"[{self.session_id}] Error closing Gemini: {e}")
        
        # Save call data to MongoDB
        if calls_collection is not None:
            try:
                call_data = {
                    "callSid": self.call_sid,
                    "startTime": self.start_time,
                    "endTime": datetime.now(),
                    "duration": (datetime.now() - self.start_time).total_seconds(),
                    "customerData": self.customer_data,
                    "transcripts": self.transcripts
                }
                calls_collection.insert_one(call_data)
                logger.info(f"[{self.session_id}] Call data saved to MongoDB")
            except Exception as e:
                logger.error(f"[{self.session_id}] Error saving to MongoDB: {e}")


# ==================== API ENDPOINTS ====================

@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    # Serve the main UI
    html_path = os.path.join(os.path.dirname(__file__), "public", "index.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Ram Dalal Holidays Voice Agent</h1><p>UI not found</p>")


@app.get("/health")
async def health_check():
    # Health check endpoint
    return {
        "status": "healthy",
        "active_sessions": len(active_sessions),
        "mongodb_connected": mongo_client is not None,
        "twilio_configured": twilio_client is not None
    }


@app.get("/scheduled-calls")
async def get_scheduled_calls():
    # Get all scheduled callbacks
    scheduled = list(scheduled_callbacks.values())
    return {
        "success": True,
        "scheduled": scheduled,
        "count": len(scheduled)
    }


@app.post("/schedule-call")
async def schedule_call(request: Request):
    # Schedule an outbound callback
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
    
    # Calculate scheduled time
    scheduled_time = datetime.now() + timedelta(minutes=delay_minutes)
    
    # Create callback record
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
    

    # Save to DB for persistence
    if calls_collection:
        calls_collection.insert_one(callback_data)

    scheduled_callbacks[callback_id] = callback_data
    # Start timer for this callback
    scheduled_callback_tasks[callback_id] = asyncio.create_task(schedule_callback_timer(callback_data))

    logger.info(f"Scheduled callback for {phone} in {delay_minutes} minutes")

    return {
        "success": True,
        "callback": callback_data,
        "message": f"Call scheduled for {scheduled_time.strftime('%I:%M %p')}"
    }


@app.post("/make-call")
async def make_outbound_call(request: Request):
    # Make an immediate outbound call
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
        
        # Get server URL
        ngrok_url = os.getenv("NGROK_URL", "").replace("https://", "").replace("http://", "")
        
        # Build query parameters (only include non-empty values)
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
        
        # Build URL with properly encoded parameters
        webhook_url = f"https://{ngrok_url}/twilio/voice"
        if params:
            webhook_url += "?" + urlencode(params)
        
        logger.info(f"Making call to {phone} with webhook: {webhook_url}")
        
        # Make the call
        call = twilio_client.calls.create(
            to=phone,
            from_=TWILIO_PHONE_NUMBER,
            url=webhook_url
        )
        
        logger.info(f"📞 Outbound call initiated: {call.sid} to {phone}")
        
        return {
            "success": True,
            "callSid": call.sid,
            "to": phone,
            "status": call.status
        }
        
    except Exception as e:
        logger.error(f"Error making outbound call: {e}")
        return {"error": str(e)}


@app.delete("/scheduled-calls/{callback_id}")
async def cancel_scheduled_call(callback_id: str):
    # Cancel a scheduled callback
    if callback_id in scheduled_callbacks:
        # Cancel running timer if exists
        task = scheduled_callback_tasks.pop(callback_id, None)
        if task:
            task.cancel()
        del scheduled_callbacks[callback_id]
        if calls_collection:
            calls_collection.delete_one({'id': callback_id})
        return {"success": True, "message": "Callback cancelled"}
    return {"error": "Callback not found"}


# Twilio voice endpoint
@app.post("/twilio/voice")
async def handle_voice(request: Request):
    # Handle incoming Twilio voice calls
    form = await request.form()
    call_sid = form.get('CallSid')
    from_number = form.get('From')
    
    # Get query parameters for outbound calls
    query_params = dict(request.query_params)
    
    logger.info(f"📞 Incoming call: {call_sid} from {from_number}")
    if query_params:
        logger.info(f"📋 Customer data from query: {query_params}")
    
    # Build WebSocket URL with customer data as parameters
    ngrok_url = os.getenv("NGROK_URL", "").replace("https://", "").replace("http://", "")
    ws_url = f"wss://{ngrok_url}/ws"
    
    # Add customer data as stream parameters
    params_xml = f'<Parameter name="from" value="{from_number}" />'
    for key, value in query_params.items():
        if value:  # Only add non-empty values
            params_xml += f'\n            <Parameter name="{key}" value="{value}" />'
    
    # TwiML response to connect to Media Stream
    twiml = f'''<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}">
{params_xml}
        </Stream>
    </Connect>
</Response>'''
    return Response(content=twiml, media_type="application/xml")


# Twilio WebSocket endpoint
@app.websocket("/ws")
async def twilio_media_stream(websocket: WebSocket):
    # Handle Twilio Media Stream WebSocket connection
    await websocket.accept()
    logger.info("🔌 Twilio WebSocket connection established")
    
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
                
                logger.info(f"📞 Call started: {call_sid} from {customer_phone}")
                
                customer_data = {}
                
                if custom_params.get('customerName'):
                    customer_data = {
                        'customerName': custom_params.get('customerName', ''),
                        'tripRoute': custom_params.get('tripRoute', ''),
                        'journeyDate': custom_params.get('journeyDate', ''),
                        'otaPlatform': custom_params.get('otaPlatform', ''),
                        'operatorWhatsApp': custom_params.get('operatorWhatsApp', '')
                    }
                    logger.info(f"✓ Using customer data from outbound call parameters")
                
                elif calls_collection is not None and customer_phone:
                    try:
                        logger.info("🔍 Fetching customer data from DB (Background)...")
                        def fetch_customer():
                            return calls_collection.find_one(
                                {"customerPhone": customer_phone},
                                sort=[("startTime", -1)]
                            )

                        existing_record = await asyncio.wait_for(
                            asyncio.to_thread(fetch_customer), 
                            timeout=2.0
                        )
                        
                        if existing_record:
                            customer_data = {
                                'customerName': existing_record.get('customerName'),
                                'tripRoute': existing_record.get('tripRoute'),
                                'journeyDate': existing_record.get('journeyDate'),
                                'otaPlatform': existing_record.get('otaPlatform'),
                                'operatorWhatsApp': existing_record.get('operatorWhatsApp')
                            }
                            logger.info("✓ Found customer data in database")
                    except asyncio.TimeoutError:
                        logger.warning("⚠️ DB fetch timed out (skipped to preserve latency)")
                    except Exception as e:
                        logger.error(f"Error fetching customer data: {e}")
                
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
                logger.info(f"🛑 Stream stopped for call {call_sid}")
                break
    
    except WebSocketDisconnect:
        logger.info(f"🔌 WebSocket disconnected for call {call_sid}")
    except Exception as e:
        logger.error(f"❌ WebSocket error: {e}", exc_info=True)
    finally:
        # Cleanup
        if session:
            await session.close()
        if call_sid in active_sessions:
            del active_sessions[call_sid]


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 5050))
    uvicorn.run(app, host="0.0.0.0", port=port)
