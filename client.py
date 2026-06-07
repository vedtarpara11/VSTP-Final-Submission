
"""client.py - VSTP client implementation."""
from __future__ import annotations

import argparse, socket, time
from protocol import *

class VSTPClient:
    """A command-line VSTP client with client-side DFA validation."""
    def __init__(self, host: str, port: int, token: str, video_id: int, demo: str):
        self.host, self.port, self.token, self.video_id, self.demo = host, port, token, video_id, demo
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.state = State.IDLE
        self.received = bytearray()
        self.pause_done = False
        self.seek_done = False
        self.hint_done = False

    def log(self, text: str): print(f"[CLIENT][{self.state}] {text}", flush=True)
    def set_state(self, new_state: str): self.log(f"STATE {self.state} -> {new_state}"); self.state = new_state

    def run(self):
        self.sock.connect((self.host, self.port)); self.log(f"Connected to {self.host}:{self.port}")
        self.handshake(); self.authenticate(); self.request_stream(); self.stream_loop(); self.heartbeat(); self.close()

    def handshake(self):
        send_message(self.sock, MsgType.HELLO, build_hello(codec_preference=3, max_resolution=4, abr_enabled=1, chunk_size_kb=1, auth_method=1), FLAG_ABR)
        self.set_state(State.HANDSHAKING); self.log("Sent HELLO")
        msg_type, flags, payload = recv_message(self.sock)
        if msg_type != MsgType.HELLO_ACK: raise RuntimeError('Expected HELLO_ACK')
        ack = parse_hello_ack(payload)
        self.log(f"Received HELLO_ACK session_id={ack['session_id']} codec={ack['codec']} resolution={ack['resolution']} chunk={ack['chunk_size_kb']}KB")
        if ack['status'] != 0: self.set_state(State.CLOSED); raise RuntimeError('HELLO rejected')
        self.set_state(State.AUTHENTICATING)

    def authenticate(self):
        send_message(self.sock, MsgType.AUTH_REQ, build_auth_req(self.token))
        self.log('Sent AUTH_REQ')
        msg_type, flags, payload = recv_message(self.sock)
        if msg_type != MsgType.AUTH_ACK: raise RuntimeError('Expected AUTH_ACK')
        ack = parse_auth_ack(payload)
        self.log(f"Received AUTH_ACK status={ack['status']} reason={ack['reason']}")
        if ack['status'] != 0:
            self.set_state(State.CLOSING); raise RuntimeError('Authentication failed')
        self.set_state(State.READY)

    def request_stream(self):
        send_message(self.sock, MsgType.STREAM_REQ, build_stream_req(video_id=self.video_id, start_offset_ms=0))
        self.log('Sent STREAM_REQ')
        msg_type, flags, payload = recv_message(self.sock)
        if msg_type != MsgType.STREAM_ACK: raise RuntimeError('Expected STREAM_ACK')
        ack = parse_stream_ack(payload)
        self.log(f"Received STREAM_ACK status={ack['status']} total_chunks={ack['total_chunks']} duration={ack['total_duration_ms']}ms")
        if ack['status'] != 0: raise RuntimeError('Stream request rejected')
        self.set_state(State.STREAMING)

    def stream_loop(self):
        while self.state == State.STREAMING:
            msg_type, flags, payload = recv_message(self.sock)
            if msg_type == MsgType.DATA:
                data = parse_data(payload)
                self.received.extend(data['data'])
                print(f"[CLIENT][STREAMING] Received DATA chunk={data['chunk_seq']} quality={data['quality']} bytes={data['data_length']} last={data['is_last']}", flush=True)
                # Full demo visibly exercises adaptive quality, pause/resume, and seek.
                if self.demo == 'full' and data['chunk_seq'] == 2 and not self.hint_done:
                    send_message(self.sock, MsgType.QUALITY_HINT, build_quality_hint(0, 2, 900)); self.hint_done=True; self.log('Sent QUALITY_HINT target_quality=2'); continue
                if self.demo == 'full' and data['chunk_seq'] == 3 and not self.pause_done:
                    send_message(self.sock, MsgType.PLAYBACK_CMD, build_playback_cmd(PlaybackCommand.PAUSE)); self.pause_done=True; self.set_state(State.PAUSED); self.log('Sent PLAYBACK_CMD PAUSE'); time.sleep(1); self.resume(); continue
                if self.demo == 'full' and data['chunk_seq'] == 4 and not self.seek_done:
                    send_message(self.sock, MsgType.PLAYBACK_CMD, build_playback_cmd(PlaybackCommand.SEEK, seek_target_ms=1000), FLAG_SEEK); self.seek_done=True; self.log('Sent PLAYBACK_CMD SEEK to 1000ms'); continue
                send_message(self.sock, MsgType.DATA_ACK, build_data_ack(data['chunk_seq'], 0)); self.log(f"Sent DATA_ACK chunk={data['chunk_seq']}")
                if data['is_last']:
                    self.set_state(State.READY); self.log(f"Video complete; total received bytes={len(self.received)}"); return
            elif msg_type == MsgType.ERROR:
                err = parse_error(payload); self.log(f"Received ERROR code={err['error_code']} fatal={err['fatal']}")
                if err['fatal']: self.set_state(State.CLOSING); return
            elif msg_type == MsgType.BYE:
                send_message(self.sock, MsgType.BYE_ACK, build_bye(0)); self.set_state(State.CLOSED); return
            else:
                raise RuntimeError(f"Unexpected message: {msg_name(msg_type)}")

    def resume(self):
        send_message(self.sock, MsgType.PLAYBACK_CMD, build_playback_cmd(PlaybackCommand.RESUME))
        self.set_state(State.STREAMING); self.log('Sent PLAYBACK_CMD RESUME')

    def heartbeat(self):
        if self.state != State.READY: return
        ts = int(time.time())
        send_message(self.sock, MsgType.HEARTBEAT, build_heartbeat(ts)); self.log('Sent HEARTBEAT')
        msg_type, flags, payload = recv_message(self.sock)
        if msg_type == MsgType.HEARTBEAT_ACK:
            hb = parse_heartbeat(payload); self.log(f"Received HEARTBEAT_ACK echoed_timestamp={hb['timestamp']}")

    def close(self):
        if self.state == State.CLOSED: return
        send_message(self.sock, MsgType.BYE, build_bye(0), FLAG_FIN); self.set_state(State.CLOSING); self.log('Sent BYE')
        try:
            msg_type, flags, payload = recv_message(self.sock)
            if msg_type == MsgType.BYE_ACK: self.log('Received BYE_ACK')
        except Exception: pass
        self.set_state(State.CLOSED); self.sock.close()

def main():
    p = argparse.ArgumentParser(description='VSTP client')
    p.add_argument('--host', default=DEFAULT_HOST, help='server hostname or IP')
    p.add_argument('--port', type=int, default=DEFAULT_PORT)
    p.add_argument('--token', default='DREXEL2026')
    p.add_argument('--video-id', type=int, default=1)
    p.add_argument('--demo', choices=['basic','full'], default='full')
    args = p.parse_args()
    VSTPClient(args.host, args.port, args.token, args.video_id, args.demo).run()
if __name__ == '__main__': main()
