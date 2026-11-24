"""CPU loopback SSE fixtures; never calls a model, controller or remote provider."""
from contextlib import contextmanager
import http.server
import json
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from streaming_request import StreamFailure,failure_message,post_stream


@contextmanager
def server(chunks,stall=0):
    done=threading.Event()
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
            try:
                for chunk in chunks:
                    self.wfile.write(b'data: '+json.dumps(chunk).encode()+b'\n\n');self.wfile.flush()
                if stall:done.wait(stall)
                self.wfile.write(b'data: [DONE]\n\n');self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):pass
    httpd=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
    worker=threading.Thread(target=httpd.serve_forever,kwargs={'poll_interval':.01});worker.start()
    try:yield httpd.server_port
    finally:
        done.set();httpd.shutdown();httpd.server_close();worker.join(timeout=2)
        assert not worker.is_alive()


class StreamingTests(unittest.TestCase):
    def test_socket_timeout_race_keeps_deadline_scope_and_original_reason(self):
        self.assertEqual(failure_message(TimeoutError('timed out'),False),
            'Stream timeout (absolute deadline remains enforced): timed out')
        self.assertEqual(failure_message(TimeoutError('timed out'),True),'Absolute stream deadline reached')
        self.assertEqual(failure_message(RuntimeError('upstream failed'),False),'upstream failed')

    def chunk(self,identity='one',finish=None,text='x'):
        return {'id':identity,'choices':[{'delta':{'content':text},'finish_reason':finish}]}

    def test_complete_stream_retains_final_native_metrics_and_reasoning(self):
        first=self.chunk();first['choices'][0]['delta']={'reasoning_content':'thought'}
        final=self.chunk(finish='stop');final.update(usage={'completion_tokens':2},timings={'predicted_n':2,'predicted_ms':100})
        with server([first,final]) as port:row=post_stream(port,'fixture-only',{},2)
        self.assertEqual((row['reasoning'],row['content'],row['finish']),('thought','x','stop'))
        self.assertEqual(row['timings']['predicted_n'],2);self.assertIsNotNone(row['ttft_seconds'])

    def test_passive_phase_callbacks_do_not_change_wire_output_or_deadlines(self):
        phases=[]
        with server([self.chunk(),self.chunk(finish='stop')]) as port:
            row=post_stream(port,'fixture-only',{},2,observe=phases.append)
        self.assertEqual(phases,['before_request','first_token','after_request'])
        self.assertEqual(row['content'],'xx');self.assertEqual(row['finish'],'stop')
        self.assertLessEqual(row['started_monotonic'],row['first_token_monotonic'])
        self.assertLessEqual(row['first_token_monotonic'],row['finished_monotonic'])

    def test_absolute_deadline_interrupts_a_stalled_stream_and_preserves_partial(self):
        started=time.monotonic()
        with server([self.chunk()],stall=2) as port:
            with self.assertRaises(StreamFailure) as caught:post_stream(port,'fixture-only',{},.15)
        self.assertIn('deadline',str(caught.exception));self.assertEqual(caught.exception.partial['content'],'x')
        self.assertLess(time.monotonic()-started,1)
        self.assertFalse(any(t.name=='bounded-sse-deadline' for t in threading.enumerate()))

    def test_changed_identity_missing_finish_and_stream_errors_refuse(self):
        cases=[[self.chunk(),self.chunk('other','stop')],[self.chunk()],
            [self.chunk(),{'error':{'message':'retained failure'}}]]
        for chunks in cases:
            with self.subTest(chunks=chunks),server(chunks) as port:
                with self.assertRaises(StreamFailure):post_stream(port,'fixture-only',{},2)

    def test_byte_bound_refuses_without_unbounded_buffering(self):
        with server([self.chunk(text='x'*1000)]) as port:
            with self.assertRaisesRegex(StreamFailure,'byte bound'):post_stream(port,'fixture-only',{},2,max_bytes=100)


if __name__=='__main__':unittest.main()
