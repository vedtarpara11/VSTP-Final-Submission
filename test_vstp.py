
"""Unit tests for VSTP PDU serialization."""
import unittest
from protocol import *

class TestVSTPSerialization(unittest.TestCase):
    def test_hello_payload(self):
        p = build_hello(3,4,1,1,1)
        d = parse_hello(p)
        self.assertEqual(d['version'], 1)
        self.assertEqual(d['codec'], 3)
        self.assertEqual(d['resolution'], 4)
        self.assertEqual(d['auth'], 1)

    def test_auth_payload(self):
        d = parse_auth_req(build_auth_req('DREXEL2026'))
        self.assertEqual(d['token'], 'DREXEL2026')

    def test_stream_payload(self):
        d = parse_stream_req(build_stream_req(1,2000,0,0))
        self.assertEqual(d['video_id'], 1)
        self.assertEqual(d['start_offset_ms'], 2000)

    def test_data_payload(self):
        d = parse_data(build_data(5,4000,2,0,b'abc'))
        self.assertEqual(d['chunk_seq'], 5)
        self.assertEqual(d['timestamp_ms'], 4000)
        self.assertEqual(d['quality'], 2)
        self.assertEqual(d['data'], b'abc')

    def test_error_payload(self):
        d = parse_error(build_error(ErrorCode.BAD_MESSAGE, 1))
        self.assertEqual(d['error_code'], ErrorCode.BAD_MESSAGE)
        self.assertEqual(d['fatal'], 1)

if __name__ == '__main__': unittest.main()
