
"""
protocol.py - VSTP message definitions and serialization helpers.

VSTP common header format from the Part 2 specification:
| Version (1 byte) | Message Type (1 byte) | Flags (2 bytes) | Payload Length (4 bytes) |
All multi-byte fields use big-endian network byte order.
"""
from __future__ import annotations

import socket
import struct
import time
from enum import IntEnum
from typing import Optional, Tuple

VSTP_VERSION = 1
HEADER_SIZE = 8
MAX_TOKEN_LEN = 255
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5555

# Flag bit masks
FLAG_FIN = 0x0001
FLAG_ERR = 0x0002
FLAG_ABR = 0x0004
FLAG_SEEK = 0x0008

class MsgType(IntEnum):
    HELLO = 0x01
    HELLO_ACK = 0x02
    AUTH_REQ = 0x03
    AUTH_ACK = 0x04
    STREAM_REQ = 0x05
    STREAM_ACK = 0x06
    DATA = 0x07
    DATA_ACK = 0x08
    QUALITY_HINT = 0x09
    PLAYBACK_CMD = 0x0A
    HEARTBEAT = 0x0B
    HEARTBEAT_ACK = 0x0C
    BYE = 0x0D
    BYE_ACK = 0x0E
    ERROR = 0xFF

class State(str):
    IDLE = "IDLE"
    HANDSHAKING = "HANDSHAKING"
    AUTHENTICATING = "AUTHENTICATING"
    READY = "READY"
    STREAMING = "STREAMING"
    PAUSED = "PAUSED"
    CLOSING = "CLOSING"
    CLOSED = "CLOSED"

class ErrorCode(IntEnum):
    VERSION_MISMATCH = 0x0001
    AUTH_FAILED = 0x0002
    VIDEO_NOT_FOUND = 0x0003
    SESSION_EXPIRED = 0x0004
    BAD_MESSAGE = 0x0005
    SEEK_OUT_OF_RANGE = 0x0006
    INTERNAL_ERROR = 0x00FF

class PlaybackCommand(IntEnum):
    PAUSE = 1
    RESUME = 2
    SEEK = 3

def msg_name(msg_type: int) -> str:
    try:
        return MsgType(msg_type).name
    except ValueError:
        return f"UNKNOWN({msg_type})"

def recv_exact(sock: socket.socket, n: int) -> bytes:
    """Receive exactly n bytes from a socket."""
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("Socket closed before receiving expected bytes")
        data += chunk
    return data

def send_message(sock: socket.socket, msg_type: int, payload: bytes = b"", flags: int = 0) -> None:
    """Serialize and send one VSTP PDU."""
    header = struct.pack("!BBHI", VSTP_VERSION, int(msg_type), int(flags), len(payload))
    sock.sendall(header + payload)

def recv_message(sock: socket.socket) -> Tuple[int, int, bytes]:
    """Receive and parse one VSTP PDU. Returns (msg_type, flags, payload)."""
    header = recv_exact(sock, HEADER_SIZE)
    version, msg_type, flags, payload_length = struct.unpack("!BBHI", header)
    if version != VSTP_VERSION:
        raise ValueError(f"Unsupported VSTP version: {version}")
    if payload_length > 20_000_000:
        raise ValueError("Payload length rejected as too large")
    payload = recv_exact(sock, payload_length) if payload_length else b""
    return msg_type, flags, payload

# Payload builders/parsers ----------------------------------------------------
def build_hello(codec_preference=3, max_resolution=4, abr_enabled=1, chunk_size_kb=1, auth_method=1) -> bytes:
    return struct.pack("!BBBBHBB", VSTP_VERSION, codec_preference, max_resolution, abr_enabled, chunk_size_kb, auth_method, 0)

def parse_hello(payload: bytes) -> dict:
    version, codec, res, abr, chunk, auth, reserved = struct.unpack("!BBBBHBB", payload)
    return {"version":version,"codec":codec,"resolution":res,"abr":abr,"chunk_size_kb":chunk,"auth":auth,"reserved":reserved}

def build_hello_ack(status=0, codec=1, resolution=3, abr=1, chunk_size_kb=1, session_id=0) -> bytes:
    return struct.pack("!BBBBHI", status, codec, resolution, abr, chunk_size_kb, session_id)

def parse_hello_ack(payload: bytes) -> dict:
    status, codec, res, abr, chunk, sid = struct.unpack("!BBBBHI", payload)
    return {"status":status,"codec":codec,"resolution":res,"abr":abr,"chunk_size_kb":chunk,"session_id":sid}

def build_auth_req(token: str, auth_method=1) -> bytes:
    raw = token.encode("utf-8")[:MAX_TOKEN_LEN]
    return struct.pack("!BB", auth_method, len(raw)) + raw.ljust(MAX_TOKEN_LEN, b"\x00")

def parse_auth_req(payload: bytes) -> dict:
    auth_method, token_len = struct.unpack("!BB", payload[:2])
    token = payload[2:2+token_len].decode("utf-8", errors="replace")
    return {"auth_method":auth_method,"token_len":token_len,"token":token}

def build_auth_ack(status=0, reason=0) -> bytes:
    return struct.pack("!BB", status, reason)

def parse_auth_ack(payload: bytes) -> dict:
    status, reason = struct.unpack("!BB", payload)
    return {"status":status,"reason":reason}

def build_stream_req(video_id=1, start_offset_ms=0, language_track=0, subtitle_track=0) -> bytes:
    return struct.pack("!IIBB", video_id, start_offset_ms, language_track, subtitle_track)

def parse_stream_req(payload: bytes) -> dict:
    video_id, offset, lang, sub = struct.unpack("!IIBB", payload)
    return {"video_id":video_id,"start_offset_ms":offset,"language_track":lang,"subtitle_track":sub}

def build_stream_ack(status=0, initial_quality=3, total_duration_ms=0, total_chunks=0) -> bytes:
    return struct.pack("!BBIIB", status, initial_quality, total_duration_ms, total_chunks, 0)

def parse_stream_ack(payload: bytes) -> dict:
    status, quality, duration, chunks, reserved = struct.unpack("!BBIIB", payload)
    return {"status":status,"initial_quality":quality,"total_duration_ms":duration,"total_chunks":chunks,"reserved":reserved}

def build_data(chunk_seq: int, timestamp_ms: int, quality: int, is_last_chunk: int, data: bytes) -> bytes:
    return struct.pack("!IIBBH", chunk_seq, timestamp_ms, quality, is_last_chunk, len(data)) + data

def parse_data(payload: bytes) -> dict:
    seq, timestamp, quality, is_last, length = struct.unpack("!IIBBH", payload[:12])
    data = payload[12:12+length]
    return {"chunk_seq":seq,"timestamp_ms":timestamp,"quality":quality,"is_last":is_last,"data_length":length,"data":data}

def build_data_ack(chunk_seq: int, status=0) -> bytes:
    return struct.pack("!IB", chunk_seq, status)

def parse_data_ack(payload: bytes) -> dict:
    seq, status = struct.unpack("!IB", payload)
    return {"chunk_seq_acked":seq,"status":status}

def build_quality_hint(direction: int, target_quality: int, buffer_level_ms: int) -> bytes:
    return struct.pack("!BBH", direction, target_quality, buffer_level_ms)

def parse_quality_hint(payload: bytes) -> dict:
    direction, target, buffer_ms = struct.unpack("!BBH", payload)
    return {"direction":direction,"target_quality":target,"buffer_level_ms":buffer_ms}

def build_playback_cmd(command: int, seek_target_ms: int = 0) -> bytes:
    return struct.pack("!BBI", int(command), 0, seek_target_ms)

def parse_playback_cmd(payload: bytes) -> dict:
    command, reserved, seek = struct.unpack("!BBI", payload)
    return {"command":command,"reserved":reserved,"seek_target_ms":seek}

def build_heartbeat(timestamp: Optional[int] = None) -> bytes:
    return struct.pack("!I", int(time.time()) if timestamp is None else timestamp)

def parse_heartbeat(payload: bytes) -> dict:
    (timestamp,) = struct.unpack("!I", payload)
    return {"timestamp":timestamp}

def build_bye(reason: int = 0) -> bytes:
    return struct.pack("!B3s", reason, b"\x00\x00\x00")

def parse_bye(payload: bytes) -> dict:
    reason, _ = struct.unpack("!B3s", payload)
    return {"reason":reason}

def build_error(error_code: int, fatal: int = 1) -> bytes:
    return struct.pack("!HBB", int(error_code), int(fatal), 0)

def parse_error(payload: bytes) -> dict:
    code, fatal, reserved = struct.unpack("!HBB", payload)
    return {"error_code":code,"fatal":fatal,"reserved":reserved}
