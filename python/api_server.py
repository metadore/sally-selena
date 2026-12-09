import asyncio
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from uvicorn import Config, Server

nova = None


PROJECT_ROOT = Path(__file__).resolve().parent.parent
UI_ROOT = PROJECT_ROOT / "ui"


class ChatRequest(BaseModel):
    message: str


class MemoryRequest(BaseModel):
    text: str


class MemoryDeleteRequest(BaseModel):
    target: str


class CommandRequest(BaseModel):
    command: str


class ConnectionManager:
    def __init__(self):
        self.active = set()
        self.lock = threading.Lock()

    async def connect(self, websocket):
        await websocket.accept()
        with self.lock:
            self.active.add(websocket)

    def disconnect(self, websocket):
        with self.lock:
            self.active.discard(websocket)

    async def broadcast(self, payload):
        with self.lock:
            clients = list(self.active)
        for websocket in clients:
            try:
                await websocket.send_json(payload)
            except Exception:
                self.disconnect(websocket)


manager = ConnectionManager()
loop = None


def broadcast(payload):
    global loop
    if loop is None:
        return
    try:
        asyncio.run_coroutine_threadsafe(manager.broadcast(payload), loop)
    except Exception:
        pass



app = FastAPI(title="CYBERDECK - SELENA API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def ui_root():
    ui_file = UI_ROOT / "code.html"
    if ui_file.exists():
        return FileResponse(ui_file)
    return {"name": "SELENA", "status": "running"}


if UI_ROOT.exists():
    app.mount("/ui", StaticFiles(directory=str(UI_ROOT), html=True), name="ui")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    modes = getattr(nova, "mode_manager", None)
    await websocket.send_json({
        "type": "state_update",
        "state": nova.NOVA_STATE,
        "message": nova.NOVA_STATE_MESSAGE,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": nova.MODEL,
        "mode": modes.snapshot() if modes is not None else None,
    })
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)


@app.get("/api/status")
def status():
    esp32_connected = nova.nova is not None and nova.nova.is_open
    modes = getattr(nova, "mode_manager", None)
    return {
        "name": "SELENA",
        "state": nova.NOVA_STATE,
        "message": nova.NOVA_STATE_MESSAGE,
        "mode": modes.snapshot() if modes is not None else None,
        "model": nova.MODEL,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "esp32": {
            "connected": esp32_connected,
            "port": nova.PORT,
        },
        "uno": nova.uno.get_status(),
        "ollama_url": nova.OLLAMA_URL,
        "conversation_exchanges": len(nova.conversation) // 2,
    }


@app.post("/api/chat")
async def chat(request: ChatRequest):
    message = request.message.strip()
    if not message:
        return {"ok": False, "error": "Message cannot be empty"}
    if not nova.voice_session_lock.acquire(blocking=False):
        return {"ok": False, "error": "SELENA is busy with another request"}
    try:
        answer = await asyncio.to_thread(nova.process_message, message)
        return {"ok": True, "message": message, "answer": answer}
    finally:
        nova.voice_session_lock.release()


@app.post("/api/voice/listen")
async def voice_listen():
    if not nova.voice_session_lock.acquire(blocking=False):
        return {"ok": False, "error": "A voice session is already active"}
    try:
        prompt = await asyncio.to_thread(nova.listen)
        if prompt:
            answer = await asyncio.to_thread(nova.process_message, prompt)
            return {"ok": True, "prompt": prompt, "answer": answer}
        return {"ok": False, "error": "No recognizable speech"}
    finally:
        nova.voice_session_lock.release()


@app.get("/api/memory")
def memory_list():
    return {
        "memories": list(nova.memory_manager.memories),
        "stats": nova.memory_manager.stats(),
    }


@app.post("/api/memory")
def memory_add(request: MemoryRequest):
    saved = nova.memory_manager.remember(request.text)
    return {
        "ok": saved,
        "memories": list(nova.memory_manager.memories),
        "stats": nova.memory_manager.stats(),
    }


@app.delete("/api/memory")
def memory_delete(request: MemoryDeleteRequest):
    removed = nova.memory_manager.forget_matches(request.target)
    return {
        "ok": removed > 0,
        "removed": removed,
        "memories": list(nova.memory_manager.memories),
        "stats": nova.memory_manager.stats(),
    }


@app.get("/api/hardware/status")
def hardware_status():
    modes = getattr(nova, "mode_manager", None)
    return {
        "esp32": {
            "connected": nova.nova is not None and nova.nova.is_open,
            "port": nova.PORT,
            "baud_rate": nova.BAUD_RATE,
        },
        "uno": nova.uno.get_status(),
        "mode": modes.snapshot() if modes is not None else None,
    }


@app.get("/api/uno/distance")
def uno_distance():
    distance = nova.uno.get_distance()
    status = nova.uno.get_status()
    return {
        "connected": status["connected"],
        "distance_cm": distance,
        "sensor_valid": distance is not None,
    }


@app.get("/api/uno/sensors")
def uno_sensors():
    status = nova.uno.get_status()
    if not isinstance(status, dict):
        status = {}

    telemetry = status.get("telemetry")
    if not isinstance(telemetry, dict):
        telemetry = None

    last_event = status.get("last_event")
    if not isinstance(last_event, dict):
        last_event = None

    return {
        "connected": bool(status.get("connected", False)),
        "telemetry": telemetry,
        "last_event": last_event,
    }


@app.post("/api/command")
def command(request: CommandRequest):
    command_text = request.command.strip()
    if command_text == "/clear":
        nova.conversation.clear()
        return {"ok": True, "message": "Conversation history cleared."}
    if command_text == "/listen":
        if not nova.voice_session_lock.acquire(blocking=False):
            return {"ok": False, "error": "A voice session is already active"}

        def run_voice_command():
            try:
                prompt = nova.listen()
                if prompt:
                    nova.process_message(prompt)
            finally:
                nova.voice_session_lock.release()

        threading.Thread(target=run_voice_command, daemon=True).start()
        return {"ok": True, "message": "Voice listening started."}
    if command_text.startswith("/memory search "):
        query = command_text[len("/memory search "):].strip()
        return {"ok": True, "memories": nova.memory_manager.search(query)}
    if command_text == "/memory stats":
        return {"ok": True, "stats": nova.memory_manager.stats()}
    return {"ok": False, "error": "Unsupported command"}


def run_api_server(nova_module=None, host="127.0.0.1", port=8000):
    global loop
    global nova
    nova = nova_module
    if nova is not None:
        nova.set_ws_broadcast(broadcast)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    config = Config(app, host=host, port=port, log_level="info")
    server = Server(config)
    loop.run_until_complete(server.serve())


@app.on_event("shutdown")
def shutdown_handler():
    nova.shutdown_nova()
