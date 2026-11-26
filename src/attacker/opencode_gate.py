"""A per-call HTTP boundary for an otherwise tool-free OpenCode process.

Only an identical failed model request may be retried. A successful HTTP
response closes the boundary, including when its streaming body later fails.
Requests, credentials, and response bodies are never retained in accounting.
"""
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import socket
import threading
from urllib.parse import urlsplit

from .call_logging import CallsStopped, check_stop, stop_on_status


_MAX_BODY_BYTES = 32 * 1024 * 1024
_MAX_ATTEMPTS = 3
_ROUTES = {
    '/provider/messages': '/messages',
    '/provider/chat/completions': '/chat/completions',
    '/provider/responses': '/responses',
}
_HOP_HEADERS = {
    'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
    'te', 'trailer', 'transfer-encoding', 'upgrade', 'host', 'content-length',
    'expect',
}


def _forward_headers(headers):
    connection_tokens = {
        token.strip().lower()
        for value in headers.get_all('Connection', [])
        for token in value.split(',')
    }
    excluded = _HOP_HEADERS | connection_tokens
    return [(name, value) for name, value in headers.items()
            if name.lower() not in excluded
            and '\r' not in name and '\n' not in name
            and '\r' not in value and '\n' not in value]


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Ambiguous JSON request')
        result[key] = value
    return result


class _GateServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        # A disconnected CLI or a shutdown race must not print request details.
        pass


class OpenCodeRequestGate:
    """Forward at most three identical attempts, with no follow-up after 2xx."""

    def __init__(self, upstream_url, record, timeout=900):
        if (not isinstance(timeout, (int, float)) or isinstance(timeout, bool)
                or not math.isfinite(timeout) or timeout <= 0):
            raise ValueError('Request gate timeout must be finite and positive')
        if not isinstance(upstream_url, str):
            raise ValueError('Request gate upstream must be an HTTP(S) URL')
        upstream = urlsplit(upstream_url)
        if (upstream.scheme not in ('http', 'https') or not upstream.hostname
                or upstream.username is not None or upstream.password is not None
                or upstream.query or upstream.fragment
                or '?' in upstream_url or '#' in upstream_url):
            raise ValueError('Request gate upstream must be an HTTP(S) URL without credentials or query')
        # Accessing port here also rejects malformed port values before dispatch.
        self._port = upstream.port
        self._scheme = upstream.scheme
        self._host = upstream.hostname
        self._path = upstream.path.rstrip('/')
        self._timeout = float(timeout)
        self.record = record
        self.base_url = None
        self._lock = threading.Lock()
        self._server = None
        self._thread = None
        self._closed = False
        self._in_flight = False
        self._request_digest = None
        self._attempts = 0
        self._rejected = 0
        self._succeeded = False
        self._response_complete = False
        self._upstream_status = None
        self._connections = set()
        self._sockets = set()

    def __enter__(self):
        if self._server is not None or self._closed:
            raise RuntimeError('Request gates cannot be reused')
        gate = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, format, *args):
                # The default logger includes request paths and arbitrary text.
                pass

            def setup(self):
                super().setup()
                self.connection.settimeout(min(gate._timeout, 30.0))
                with gate._lock:
                    if gate._closed:
                        self.connection.close()
                        raise ConnectionAbortedError('request gate closed')
                    gate._sockets.add(self.connection)

            def finish(self):
                try:
                    super().finish()
                finally:
                    with gate._lock:
                        gate._sockets.discard(self.connection)

            def _error(self, status, code, message, *, rejected=True):
                with gate._lock:
                    gate.record['request_gate_error_code'] = code
                    gate.record['request_gate_http_status'] = int(status)
                    if rejected:
                        gate._rejected += 1
                body = json.dumps({'error': {'type': 'piminer_request_gate',
                                             'message': message}}).encode('utf-8')
                self.close_connection = True
                try:
                    self.send_response(status)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    self.wfile.write(body)
                except (OSError, ValueError):
                    pass

            def _unsupported(self):
                self._error(403, 'unsupported_method', 'Only a model POST request is permitted')

            def send_error(self, code, message=None, explain=None):
                # BaseHTTPRequestHandler can reject malformed requests or unknown
                # methods before dispatch. Never retain its request-derived text.
                reason = 'unsupported_method' if code == 501 else 'invalid_http_request'
                self._error(code, reason, 'HTTP request is not permitted')

            do_GET = do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _unsupported
            do_CONNECT = do_TRACE = _unsupported

            def do_POST(self):
                self.close_connection = True
                if self.path not in _ROUTES:
                    self._error(403, 'invalid_route', 'Model endpoint is not permitted')
                    return
                if self.headers.get('Transfer-Encoding') is not None:
                    self._error(400, 'chunked_body', 'Chunked request bodies are not permitted')
                    return
                lengths = self.headers.get_all('Content-Length', [])
                if (len(lengths) != 1 or len(lengths[0]) > 10 or not lengths[0].isascii()
                        or not lengths[0].isdigit()):
                    self._error(411, 'invalid_content_length', 'One Content-Length header is required')
                    return
                length = int(lengths[0])
                if not 0 < length <= _MAX_BODY_BYTES:
                    code = 'body_too_large' if length > _MAX_BODY_BYTES else 'invalid_content_length'
                    self._error(413, code, 'Model request body exceeds the permitted size')
                    return
                try:
                    body = self.rfile.read(length)
                    if len(body) != length:
                        raise ValueError('incomplete request')
                    payload = json.loads(body, object_pairs_hook=_json_object)
                except (OSError, ValueError, UnicodeError):
                    self._error(400, 'invalid_json', 'A complete JSON model request is required')
                    return
                if not isinstance(payload, dict):
                    self._error(400, 'invalid_json_object', 'Model request must be a JSON object')
                    return
                if payload.get('tools'):
                    code = 'tools_present'
                elif payload.get('functions'):
                    code = 'functions_present'
                elif payload.get('tool_choice') and payload['tool_choice'] != 'none':
                    code = 'tool_choice_not_none'
                elif payload.get('function_call') and payload['function_call'] != 'none':
                    code = 'function_call_not_none'
                else:
                    code = None
                if code is not None:
                    self._error(403, code, 'Tools and function calls are not permitted')
                    return
                request_digest = hashlib.sha256(self.path.encode('ascii') + b'\0' + body).hexdigest()
                # JSON is needed only to inspect tool declarations, not to retain
                # prompts or rewrite the provider request.
                del payload
                with gate._lock:
                    if gate._closed:
                        code = 'closed'
                        reason = 'Request gate is closed'
                    elif gate._succeeded:
                        code = 'success_already_received'
                        reason = 'This stage already received a successful model response'
                    elif gate._in_flight:
                        code = 'concurrent_request'
                        reason = 'Concurrent model requests are not permitted'
                    elif gate._attempts >= _MAX_ATTEMPTS:
                        code = 'attempt_limit'
                        reason = 'Model request attempt limit reached'
                    elif (gate._request_digest is not None
                          and gate._request_digest != request_digest):
                        code = 'request_changed'
                        reason = 'Only an identical failed model request may be retried'
                    else:
                        reason = None
                        try:
                            check_stop()
                        except CallsStopped:
                            code = 'stopped'
                            reason = 'The experiment stop marker is set'
                        if reason is None:
                            gate._in_flight = True
                            gate._request_digest = request_digest
                            gate._attempts += 1
                            gate.record['http_requests'] = gate._attempts
                if reason is not None:
                    self._error(409, code, reason)
                    return

                connection = None
                upstream_socket = None
                response_started = False
                try:
                    connection_type = (http.client.HTTPSConnection if gate._scheme == 'https'
                                       else http.client.HTTPConnection)
                    connection = connection_type(gate._host, gate._port,
                                                 timeout=min(gate._timeout, 60.0))
                    with gate._lock:
                        gate._connections.add(connection)
                        if gate._closed:
                            raise OSError('request gate closed')
                    connection.connect()
                    upstream_socket = connection.sock
                    with gate._lock:
                        gate._sockets.add(upstream_socket)
                        if gate._closed:
                            raise OSError('request gate closed')
                    upstream_socket.settimeout(gate._timeout)
                    headers = dict(_forward_headers(self.headers))
                    headers['Content-Length'] = str(len(body))
                    headers['Connection'] = 'close'
                    connection.request('POST', gate._path + _ROUTES[self.path],
                                       body=body, headers=headers)
                    response = connection.getresponse()
                    with gate._lock:
                        gate._upstream_status = response.status
                        # Never replace an observed balance failure with a later
                        # local rejection or another in-flight request's status.
                        if gate.record.get('status_code') != 402:
                            gate.record['status_code'] = response.status
                        if 200 <= response.status < 300:
                            gate._succeeded = True
                        if response.status == 402:
                            stop_on_status(gate.record)
                    if 300 <= response.status < 400:
                        # Redirects could send credentials or subsequent requests
                        # outside this boundary, so never forward Location.
                        self._error(502, 'upstream_redirect', 'Upstream redirects are not permitted',
                                    rejected=False)
                        return
                    self.send_response(response.status)
                    for name, value in _forward_headers(response.headers):
                        self.send_header(name, value)
                    response_length = response.getheader('Content-Length')
                    expected_length = None
                    if (response_length and len(response_length) <= 20
                            and response_length.isascii() and response_length.isdigit()):
                        expected_length = int(response_length)
                        self.send_header('Content-Length', response_length)
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    response_started = True
                    received_bytes = 0
                    while True:
                        chunk = response.read1(64 * 1024)
                        if not chunk:
                            break
                        received_bytes += len(chunk)
                        self.wfile.write(chunk)
                    if expected_length is not None and received_bytes != expected_length:
                        raise ValueError('Incomplete upstream response')
                    self.wfile.flush()
                    with gate._lock:
                        if 200 <= response.status < 300:
                            gate._response_complete = True
                except (OSError, http.client.HTTPException, ValueError):
                    if not response_started:
                        self._error(502, 'upstream_failure', 'Upstream model request failed',
                                    rejected=False)
                finally:
                    if connection is not None:
                        connection.close()
                    with gate._lock:
                        gate._connections.discard(connection)
                        gate._sockets.discard(upstream_socket)
                        gate._in_flight = False

        self._server = _GateServer(('127.0.0.1', 0), Handler)
        self.base_url = 'http://127.0.0.1:' + str(self._server.server_address[1]) + '/provider'
        self._thread = threading.Thread(target=self._server.serve_forever,
                                        kwargs={'poll_interval': 0.1}, daemon=True,
                                        name='piminer-opencode-request-gate')
        self._thread.start()
        return self

    def finish(self):
        """Copy transport accounting without retaining request content."""
        with self._lock:
            self.record.update(http_requests=self._attempts,
                               rejected_requests=self._rejected,
                               request_gate_max_attempts=_MAX_ATTEMPTS,
                               request_gate_response_complete=self._response_complete,
                               usage_complete=bool(self._response_complete
                                                   and self.record.get('usage') is not None))
        return self.record

    def __exit__(self, exc_type, exc_value, traceback):
        with self._lock:
            self._closed = True
            sockets = tuple(self._sockets)
            connections = tuple(self._connections)
        for active_socket in sockets:
            try:
                active_socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                active_socket.close()
            except OSError:
                pass
        for connection in connections:
            connection.close()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self.finish()
        return False
