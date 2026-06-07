
# Clean Step-by-Step Windows Run Guide for Screenshots

## Before You Start

1. Install Python 3 from python.org.
2. During installation, check **Add Python to PATH**.
3. Extract the zip file.
4. Open the extracted folder.

## Step 1 - Open Command Prompt in the Project Folder

In the project folder, click the address bar, type:

```cmd
cmd
```

Press Enter.

## Step 2 - Check Python

```cmd
python --version
```

If that does not work, use:

```cmd
py --version
```

## Step 3 - Run Tests First

```cmd
python -m unittest test_vstp.py
```

Expected result:

```text
OK
```

Take screenshot: `screenshot_06_tests_ok.png`

## Step 4 - Start the Server

Open Command Prompt window 1 in the project folder and run:

```cmd
python server.py --host 0.0.0.0 --port 5555
```

Expected line:

```text
VSTP server listening on 0.0.0.0:5555
```

Take screenshot: `screenshot_01_server_start.png`

## Step 5 - Start the Client

Open Command Prompt window 2 in the same project folder and run:

```cmd
python client.py --host 127.0.0.1 --port 5555 --demo full
```

## Step 6 - Screenshots to Capture

Capture these from the server and client windows:

1. HELLO / HELLO_ACK
2. AUTH_REQ / AUTH_ACK
3. STREAM_REQ / STREAM_ACK
4. DATA / DATA_ACK chunks
5. QUALITY_HINT
6. PLAYBACK_CMD PAUSE
7. PLAYBACK_CMD RESUME
8. PLAYBACK_CMD SEEK
9. HEARTBEAT / HEARTBEAT_ACK
10. BYE / BYE_ACK

## Step 7 - Stop the Server

After the demo finishes, go to the server window and press:

```cmd
Ctrl + C
```

## Easy Option

You can also double-click:

1. `run_server.bat`
2. `run_client_full.bat`
3. `run_tests.bat`

But using Command Prompt manually is better for screenshots.
