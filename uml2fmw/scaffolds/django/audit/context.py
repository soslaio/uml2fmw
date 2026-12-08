import contextvars

current_request = contextvars.ContextVar('current_request', default=None)


def current_user():
    request = current_request.get()
    user = getattr(request, 'user', None)
    return user if user is not None and user.is_authenticated else None


def client_ip(request=None):
    request = request or current_request.get()
    return (request.META.get('REMOTE_ADDR', '') if request is not None else '')[:45]
