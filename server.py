
"""server.py - VSTP server implementation."""
from __future__ import annotations

import argparse, os, random, socket, threading
from protocol import *

SERVER_CODECS = [1, 2]       # H.264 and H.265 in prototype
SERVER_MAX_RESOLUTION = 3    # 1080p max
VALID_TOKENS = {"DREXEL2026", "VALID_TOKEN", "VSTP_DEMO_TOKEN"}

class VSTPSession:
    """Handles one VSTP client session and enforces the server-side DFA."""
    def __init__(self, conn: socket.socket, addr, video_path: str):
        self.conn, self.addr = conn, addr
        self.video_path = video_path
        self.state = State.IDLE
        self.session_id = random.randint(100000, 999999)
        self.chunk_size_kb = 1  # classroom demo size
        self.quality = 3
        self.video_data = self.load_video()
        self.current_chunk_index = 0
        self.total_chunks = 1

    def load_video(self) -> bytes:
        if not os.path.exists(self.video_path):
            with open(self.video_path, 'wb') as f:
                f.write(("Simulated VSTP video content. " * 300).encode())
        with open(self.video_path, 'rb') as f:
            return f.read()

    def log(self, text: str):
        print(f"[SERVER][{self.addr[0]}:{self.addr[1]}][{self.state}] {text}", flush=True)

    def set_state(self, new_state: str):
        self.log(f"STATE {self.state} -> {new_state}")
        self.state = new_state

    def reject_if_wrong_state(self, allowed) -> bool:
        if self.state not in allowed:
            self.send_error(ErrorCode.BAD_MESSAGE, fatal=1)
            return True
        return False

    def send_error(self, code: int, fatal: int = 1):
        send_message(self.conn, MsgType.ERROR, build_error(code, fatal), FLAG_ERR)
        self.log(f"Sent ERROR {code} fatal={fatal}")
        if fatal:
            self.set_state(State.CLOSING)

    def run(self):
        self.conn.settimeout(30)
        self.log("Client connected")
        try:
            while self.state != State.CLOSED:
                msg_type, flags, payload = recv_message(self.conn)
                self.log(f"Received {msg_name(msg_type)}")
                if msg_type == MsgType.HELLO: self.handle_hello(payload)
                elif msg_type == MsgType.AUTH_REQ: self.handle_auth(payload)
                elif msg_type == MsgType.STREAM_REQ: self.handle_stream_req(payload)
                elif msg_type == MsgType.HEARTBEAT: self.handle_heartbeat(payload)
                elif msg_type == MsgType.BYE: self.handle_bye(payload)
                else: self.send_error(ErrorCode.BAD_MESSAGE, fatal=1)
        except Exception as e:
            self.log(f"Session ended: {e}")
        finally:
            try: self.conn.close()
            except OSError: pass
            self.state = State.CLOSED
            self.log("Connection closed")

    def handle_hello(self, payload: bytes):
        if self.reject_if_wrong_state([State.IDLE]): return
        hello = parse_hello(payload)
        self.set_state(State.HANDSHAKING)
        if hello['version'] != VSTP_VERSION:
            send_message(self.conn, MsgType.HELLO_ACK, build_hello_ack(status=1, session_id=self.session_id))
            self.set_state(State.CLOSED); return
        codec = hello['codec'] if hello['codec'] in SERVER_CODECS else 1
        resolution = min(hello['resolution'], SERVER_MAX_RESOLUTION)
        abr = 1 if hello['abr'] else 0
        # The design lists 256/512/1024 KB chunks. This prototype also accepts 1 KB for visible demo output.
        self.chunk_size_kb = hello['chunk_size_kb'] if hello['chunk_size_kb'] in (1, 256, 512, 1024) else 1
        if self.chunk_size_kb > 4: self.chunk_size_kb = 1
        send_message(self.conn, MsgType.HELLO_ACK,
                     build_hello_ack(0, codec, resolution, abr, self.chunk_size_kb, self.session_id),
                     FLAG_ABR if abr else 0)
        self.log(f"HELLO_ACK sent session={self.session_id} codec={codec} resolution={resolution}")
        self.set_state(State.AUTHENTICATING if hello['auth'] == 1 else State.READY)

    def handle_auth(self, payload: bytes):
        if self.reject_if_wrong_state([State.AUTHENTICATING]): return
        auth = parse_auth_req(payload)
        if auth['token'] in VALID_TOKENS:
            send_message(self.conn, MsgType.AUTH_ACK, build_auth_ack(0, 0))
            self.log("Authentication accepted")
            self.set_state(State.READY)
        else:
            send_message(self.conn, MsgType.AUTH_ACK, build_auth_ack(1, 1))
            self.send_error(ErrorCode.AUTH_FAILED, fatal=1)
            self.send_bye_and_close(1)

    def handle_stream_req(self, payload: bytes):
        if self.reject_if_wrong_state([State.READY]): return
        req = parse_stream_req(payload)
        if req['video_id'] != 1:
            send_message(self.conn, MsgType.STREAM_ACK, build_stream_ack(status=1))
            self.log("STREAM_ACK video not found")
            return
        chunk_bytes = self.chunk_size_kb * 1024
        self.total_chunks = max(1, (len(self.video_data) + chunk_bytes - 1)//chunk_bytes)
        self.current_chunk_index = max(0, min(req['start_offset_ms']//1000, self.total_chunks-1))
        send_message(self.conn, MsgType.STREAM_ACK, build_stream_ack(0, self.quality, self.total_chunks*1000, self.total_chunks))
        self.log(f"STREAM_ACK OK total_chunks={self.total_chunks}")
        self.set_state(State.STREAMING)
        self.stream_loop()

    def stream_loop(self):
        chunk_bytes = self.chunk_size_kb * 1024
        while self.state == State.STREAMING and self.current_chunk_index < self.total_chunks:
            seq = self.current_chunk_index + 1
            start, end = self.current_chunk_index*chunk_bytes, min(len(self.video_data), (self.current_chunk_index+1)*chunk_bytes)
            data = self.video_data[start:end]
            is_last = 1 if seq >= self.total_chunks else 0
            send_message(self.conn, MsgType.DATA, build_data(seq, self.current_chunk_index*1000, self.quality, is_last, data), FLAG_FIN if is_last else 0)
            self.log(f"Sent DATA chunk={seq}/{self.total_chunks} bytes={len(data)} last={is_last}")
            msg_type, flags, payload = recv_message(self.conn)
            self.log(f"Received {msg_name(msg_type)} during STREAMING")
            if msg_type == MsgType.DATA_ACK:
                ack = parse_data_ack(payload)
                if ack['chunk_seq_acked'] == seq: self.current_chunk_index += 1
                else: self.send_error(ErrorCode.BAD_MESSAGE, fatal=0)
            elif msg_type == MsgType.QUALITY_HINT:
                hint = parse_quality_hint(payload)
                self.quality = max(1, min(4, hint['target_quality']))
                self.log(f"QUALITY_HINT applied target_quality={self.quality}, buffer={hint['buffer_level_ms']}ms")
            elif msg_type == MsgType.PLAYBACK_CMD:
                self.handle_playback_cmd(payload, flags)
            elif msg_type == MsgType.BYE:
                self.handle_bye(payload); return
            elif msg_type == MsgType.HEARTBEAT:
                self.handle_heartbeat(payload)
            else:
                self.send_error(ErrorCode.BAD_MESSAGE, fatal=1); return
        if self.state == State.STREAMING and self.current_chunk_index >= self.total_chunks:
            self.set_state(State.READY)
            self.log("Video complete; READY for another STREAM_REQ")

    def handle_playback_cmd(self, payload: bytes, flags: int):
        if self.reject_if_wrong_state([State.STREAMING, State.PAUSED]): return
        cmd = parse_playback_cmd(payload)
        if cmd['command'] == PlaybackCommand.PAUSE:
            self.set_state(State.PAUSED)
            self.log("PAUSE accepted")
            self.pause_loop()
        elif cmd['command'] == PlaybackCommand.RESUME:
            self.set_state(State.STREAMING)
        elif cmd['command'] == PlaybackCommand.SEEK:
            if not (flags & FLAG_SEEK):
                self.send_error(ErrorCode.BAD_MESSAGE, fatal=0)
            target = cmd['seek_target_ms']//1000
            if target >= self.total_chunks:
                self.send_error(ErrorCode.SEEK_OUT_OF_RANGE, fatal=0)
                target = self.total_chunks - 1
            self.current_chunk_index = max(0, target)
            self.set_state(State.STREAMING)
            self.log(f"SEEK accepted; next chunk={self.current_chunk_index+1}")
        else:
            self.send_error(ErrorCode.BAD_MESSAGE, fatal=0)

    def pause_loop(self):
        while self.state == State.PAUSED:
            msg_type, flags, payload = recv_message(self.conn)
            self.log(f"Received {msg_name(msg_type)} during PAUSED")
            if msg_type == MsgType.PLAYBACK_CMD:
                cmd = parse_playback_cmd(payload)
                if cmd['command'] == PlaybackCommand.RESUME:
                    self.set_state(State.STREAMING); return
                if cmd['command'] == PlaybackCommand.SEEK:
                    self.handle_playback_cmd(payload, flags); return
            elif msg_type == MsgType.QUALITY_HINT:
                hint = parse_quality_hint(payload); self.quality = hint['target_quality']
            elif msg_type == MsgType.HEARTBEAT:
                self.handle_heartbeat(payload)
            elif msg_type == MsgType.BYE:
                self.handle_bye(payload); return
            else:
                self.send_error(ErrorCode.BAD_MESSAGE, fatal=1); return

    def handle_heartbeat(self, payload: bytes):
        hb = parse_heartbeat(payload)
        send_message(self.conn, MsgType.HEARTBEAT_ACK, build_heartbeat(hb['timestamp']))
        self.log("HEARTBEAT_ACK sent")

    def handle_bye(self, payload: bytes):
        parse_bye(payload)
        self.set_state(State.CLOSING)
        send_message(self.conn, MsgType.BYE_ACK, build_bye(0), FLAG_FIN)
        self.log("BYE_ACK sent")
        self.set_state(State.CLOSED)

    def send_bye_and_close(self, reason=1):
        try: send_message(self.conn, MsgType.BYE, build_bye(reason), FLAG_FIN)
        except OSError: pass
        self.set_state(State.CLOSED)

def serve_client(conn, addr, video_path):
    VSTPSession(conn, addr, video_path).run()

def main():
    parser = argparse.ArgumentParser(description='VSTP server')
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--port', type=int, default=DEFAULT_PORT)
    parser.add_argument('--video', default='sample_video.bin')
    parser.add_argument('--single', action='store_true', help='stop after one client, useful for grading/demo')
    args = parser.parse_args()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((args.host, args.port))
        server.listen()
        print(f"VSTP server listening on {args.host}:{args.port}", flush=True)
        print("Valid tokens: DREXEL2026, VALID_TOKEN, VSTP_DEMO_TOKEN", flush=True)
        while True:
            conn, addr = server.accept()
            t = threading.Thread(target=serve_client, args=(conn, addr, args.video), daemon=True)
            t.start()
            if args.single:
                t.join(); break

if __name__ == '__main__': main()
