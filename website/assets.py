from django.conf import settings
from django.contrib.staticfiles.storage import StaticFilesStorage


class VersionedStaticFilesStorage(StaticFilesStorage):
    """Invalidate cached first-party styles and scripts after edits."""

    def url(self, name):
        url = super().url(name)
        if not name.startswith(("css/", "js/")):
            return url
        # runserver serves source files, WhiteNoise serves collectstatic output.
        path = settings.STATICFILES_DIRS[0] / name if settings.DEBUG else settings.STATIC_ROOT / name
        try:
            return f"{url}?v={path.stat().st_mtime_ns}"
        except FileNotFoundError:
            return url
