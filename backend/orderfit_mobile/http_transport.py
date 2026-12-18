from urllib.request import HTTPRedirectHandler


class RefuseRedirects(HTTPRedirectHandler):
    """Keep provider requests and their credentials on the configured endpoint."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
