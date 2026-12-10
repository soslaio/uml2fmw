from . import context


class CurrentRequestMiddleware:
    """Makes the current request (user, address) available to the audit log."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = context.current_request.set(request)
        try:
            return self.get_response(request)
        finally:
            context.current_request.reset(token)
