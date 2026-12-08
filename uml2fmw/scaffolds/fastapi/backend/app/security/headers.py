"""HTTP security headers and request size limit."""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .. import config

# No inline scripts or styles, no third-party resources, no framing.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
# The interactive API documentation (Swagger UI) loads its code from a CDN and uses inline scripts.
DOCS_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https:; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
DOCS_PATHS = ('/docs', '/docs/oauth2-redirect')


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        length = request.headers.get('content-length')
        if length is not None and length.isdigit() and int(length) > config.MAX_REQUEST_BYTES:
            return JSONResponse({'detail': 'Request too large.'}, status_code=413)
        response = await call_next(request)
        headers = response.headers
        headers.setdefault('Content-Security-Policy', DOCS_CSP if request.url.path in DOCS_PATHS else CSP)
        headers.setdefault('X-Content-Type-Options', 'nosniff')
        headers.setdefault('X-Frame-Options', 'DENY')
        headers.setdefault('Referrer-Policy', 'same-origin')
        headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=()')
        headers.setdefault('Cross-Origin-Opener-Policy', 'same-origin')
        if request.url.path.startswith('/api/'):
            headers.setdefault('Cache-Control', 'no-store')
        if config.PRODUCTION:
            headers.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
        return response
