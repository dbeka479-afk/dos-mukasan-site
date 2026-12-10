from django.conf import settings
from django.http import HttpResponse
from django.middleware.csp import ContentSecurityPolicyMiddleware


class BrowserRestrictionsMiddleware(ContentSecurityPolicyMiddleware):
    def process_response(self, request, response):
        response.headers.setdefault('Permissions-Policy', settings.PERMISSIONS_POLICY)
        match = getattr(request, 'resolver_match', None)
        if match and 'admin' in match.app_names:
            return response
        return super().process_response(request, response)


class RequestSizeLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            length = int(request.META.get('CONTENT_LENGTH') or 0)
        except ValueError:
            length = 0
        if length > settings.MAX_BODY_BYTES_PUBLIC:
            user = getattr(request, 'user', None)
            staff = bool(user and user.is_authenticated and user.is_staff)
            if not staff or length > settings.MAX_BODY_BYTES_STAFF:
                return HttpResponse('Request body is too large.', status=413, content_type='text/plain')
        return self.get_response(request)
