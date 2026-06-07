
.PHONY: server client test
server:
	python3 server.py --host 0.0.0.0 --port 5555
client:
	python3 client.py --host 127.0.0.1 --port 5555 --demo full
test:
	python3 -m unittest test_vstp.py
