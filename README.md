
# VSTP - Video Streaming Transfer Protocol
## CS544 Term Project Part 3 - Network Protocol Implementation

This folder contains a complete runnable prototype of VSTP with a client, server, PDU serialization, DFA validation, automated tests, report, and Windows run scripts.

## Quick Run on Windows

1. Open Command Prompt in this folder.
2. Start the server:

```cmd
python server.py --host 0.0.0.0 --port 5555
```

3. Open a second Command Prompt in the same folder.
4. Start the client:

```cmd
python client.py --host 127.0.0.1 --port 5555 --demo full
```

Alternative: double-click `run_server.bat`, then double-click `run_client_full.bat`.

## Files

- `protocol.py` - common header and message payload serialization/parsing
- `server.py` - threaded VSTP server with state validation
- `client.py` - command-line VSTP client
- `sample_video.bin` - sample payload used as stream content
- `test_vstp.py` - unit tests for message serialization
- `docs/VSTP_Final_Report.pdf` - final report
- `docs/VSTP_Final_Report.docx` - editable report
- `docs/DEMO_SCRIPT.md` - short script for a 5-minute demo video
- `docs/SCREENSHOT_GUIDE.md` - exact screenshots to capture

## Implemented Protocol Features

- 8-byte common VSTP header
- Big-endian multi-byte fields
- HELLO / HELLO_ACK
- AUTH_REQ / AUTH_ACK
- STREAM_REQ / STREAM_ACK
- DATA / DATA_ACK
- QUALITY_HINT
- PLAYBACK_CMD: PAUSE, RESUME, SEEK
- HEARTBEAT / HEARTBEAT_ACK
- BYE / BYE_ACK
- ERROR
- Client and server DFA states: IDLE, HANDSHAKING, AUTHENTICATING, READY, STREAMING, PAUSED, CLOSING, CLOSED
- Invalid state handling with BAD_MESSAGE error
- Threaded server for multiple clients
- Automated unit tests

## Command Line Options

### Server

```cmd
python server.py --host 0.0.0.0 --port 5555 --video sample_video.bin
```

### Client

```cmd
python client.py --host 127.0.0.1 --port 5555 --token DREXEL2026 --video-id 1 --demo full
```

Valid tokens: `DREXEL2026`, `VALID_TOKEN`, `VSTP_DEMO_TOKEN`.

## Run Tests

```cmd
python -m unittest test_vstp.py
```

Expected result: `OK`.

## Note About QUIC

The Part 2 design defines VSTP as running over QUIC. This classroom implementation uses TCP sockets so the protocol kernel is visible in student-written code: serialization, PDU processing, network send/receive, and DFA enforcement are all implemented directly. A production version would replace the socket layer with QUIC/TLS 1.3 while preserving the VSTP message format and DFA.
