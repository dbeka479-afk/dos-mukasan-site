import re

from django.conf import settings
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.views.static import serve

RANGE = re.compile(r'^bytes=(\d*)-(\d*)$')
BLOCK = 64 * 1024


class _Part:
    def __init__(self, f, length):
        self.f, self.left = f, length

    def __iter__(self):
        return self

    def __next__(self):
        if self.left <= 0:
            raise StopIteration
        data = self.f.read(min(BLOCK, self.left))
        if not data:
            raise StopIteration
        self.left -= len(data)
        return data

    def close(self):
        self.f.close()


def serve_media(request, path):
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    if not isinstance(response, FileResponse):
        return response
    response['Accept-Ranges'] = 'bytes'

    match = RANGE.match(request.headers.get('Range', '').strip())
    if_range = request.headers.get('If-Range')
    if not match or not any(match.groups()) or (if_range and if_range != response.get('Last-Modified')):
        return response

    size = int(response['Content-Length'])
    first, last = match.groups()
    if first:
        start = int(first)
        end = min(int(last), size - 1) if last else size - 1
    else:
        start, end = max(0, size - int(last)), size - 1
    if start >= size or start > end:
        response.close()
        refused = HttpResponse(status=416)
        refused['Content-Range'] = f'bytes */{size}'
        return refused

    f = response.file_to_stream
    f.seek(start)
    partial = StreamingHttpResponse(_Part(f, end - start + 1), status=206, content_type=response['Content-Type'])
    partial['Content-Length'] = str(end - start + 1)
    partial['Content-Range'] = f'bytes {start}-{end}/{size}'
    partial['Accept-Ranges'] = 'bytes'
    if response.get('Last-Modified'):
        partial['Last-Modified'] = response['Last-Modified']
    return partial
