from django.conf import settings
from django.utils import translation
from django.utils.cache import patch_vary_headers


def interface_language(get_response):
    """Keep Russian as the default unless the visitor explicitly chooses English."""
    def middleware(request):
        language = "en" if request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) == "en" else "ru"
        with translation.override(language):
            request.LANGUAGE_CODE = language
            response = get_response(request)
            response.setdefault("Content-Language", language)
            patch_vary_headers(response, ("Cookie",))
            return response
    return middleware
