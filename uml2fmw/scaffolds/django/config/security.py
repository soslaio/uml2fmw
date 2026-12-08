"""Security headers not covered by Django's own settings."""

# No inline scripts, no third-party resources, no framing. The admin site uses inline styles.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
ADMIN_CSP = CSP.replace("style-src 'self'", "style-src 'self' 'unsafe-inline'")


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        admin = request.path.startswith('/admin/')
        response.headers.setdefault('Content-Security-Policy', ADMIN_CSP if admin else CSP)
        response.headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=()')
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated:
            response.headers.setdefault('Cache-Control', 'no-store')  # pages with private data
        return response
