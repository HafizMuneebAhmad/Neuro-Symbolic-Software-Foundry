"""Infrastructure outages escape task-failure conversion so checkpoints remain resumable."""


class InfrastructureUnavailable(RuntimeError):
    pass


def is_infrastructure_error(error):
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if isinstance(error, (InfrastructureUnavailable, ConnectionError, TimeoutError)):
            return True
        module = type(error).__module__
        name = type(error).__name__
        if module.startswith(('requests.', 'httpx', 'httpcore', 'urllib3.')) and any(part in name for part in ('Connection', 'Connect', 'Timeout', 'Network', 'ReadError', 'WriteError', 'Protocol')):
            return True
        if module.startswith('docker.errors'):
            return True
        code = getattr(error, 'status_code', None) or getattr(error, 'code', None)
        if isinstance(code, int) and code in (408, 429, 500, 502, 503, 504):
            return True
        if module.startswith(('google.', 'grpc')) and name in ('ServiceUnavailable', 'DeadlineExceeded', 'TooManyRequests', 'ResourceExhausted', 'InternalServerError', 'GatewayTimeout'):
            return True
        error = error.__cause__ or error.__context__
    return False
