"""Лимиты однопроцессного стенда с несколькими потоками WSGI."""
import logging
import secrets
import time
from functools import wraps
from threading import BoundedSemaphore, Lock

import numpy as np
from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.dispatch import receiver
from django.utils.cache import add_never_cache_headers

from .errors import error_response

audit = logging.getLogger("stand.audit")
counter_lock = Lock()
calculation_slot = BoundedSemaphore(1)


@receiver(user_logged_in)
def log_login(**kwargs):
    audit.info("login_success")


@receiver(user_login_failed)
def log_failed_login(**kwargs):
    audit.info("login_failed")


def rate_limit(key, limit):
    window = int(time.time()) // 60
    key = f"quota:{window}:{key}"
    with counter_lock:
        if cache.add(key, 1, timeout=61):
            return False
        return cache.incr(key) > limit


class StandSecurity:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.STAND_SOCKET:
            # Только локальный Unix-сокет. Шлюз заменяет заголовок адресом соединения.
            request.META["REMOTE_ADDR"] = request.META.get("HTTP_X_REAL_IP", "unknown")
        length = request.META.get("CONTENT_LENGTH") or "0"
        if not length.isascii() or not length.isdecimal() or len(length) > 16:
            response = error_response(request, 400)
        elif int(length) > settings.DATA_UPLOAD_MAX_MEMORY_SIZE:
            response = error_response(request, 413)
        elif request.method == "POST" and (
            request.META.get("HTTP_TRANSFER_ENCODING") or not request.META.get("CONTENT_LENGTH")
        ):
            response = error_response(request, 411)
        else:
            response = self.get_response(request)
            # Сохраняем Allow, Retry-After и cookies исходного ответа.
            status = response.status_code
            if (400 <= status < 600 and not getattr(response, "custom_error", False)
                    and not response.streaming and response.get("Content-Type", "").startswith("text/html")
                    and not (settings.DEBUG and status == 500)):
                page = error_response(request, status)
                response.content = page.content
                response["Content-Type"] = page["Content-Type"]
                response["Cache-Control"] = page["Cache-Control"]
                response["Content-Length"] = str(len(response.content))
        response["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        if response.status_code < 400 and (
            settings.SESSION_COOKIE_NAME in request.COOKIES
            or settings.SESSION_COOKIE_NAME in response.cookies
            or request.method == "POST"
        ):
            add_never_cache_headers(response)
        if response.status_code in (403, 404, 411, 413, 429):
            audit.info("request_rejected status=%d", response.status_code)
        if 500 <= response.status_code < 600:
            event_id = secrets.token_hex(12)
            response["X-Incident-ID"] = event_id
            response["Cache-Control"] = "no-store"
            operation = getattr(getattr(request, "resolver_match", None), "url_name", None)
            audit.error("server_error id=%s status=%d operation=%s exception=%s",
                        event_id, response.status_code, operation or "unknown",
                        getattr(request, "_failure_type", "none"))
        return response

    def process_exception(self, request, exception):
        request._failure_type = type(exception).__name__

    def process_view(self, request, view, args, kwargs):
        if request.method == "POST" and request.resolver_match.url_name == "login":
            address = request.META.get("REMOTE_ADDR", "unknown")
            if rate_limit(f"login:{address}", settings.LOGIN_PER_MINUTE):
                return error_response(request, 429, "Слишком много попыток входа. Повторите через минуту.")


def api_login_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return error_response(request, 401)
        return view(request, *args, **kwargs)
    return wrapped


def limited_calculation(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        identity = request.user.pk if request.user.is_authenticated else "guest:" + request.META.get("REMOTE_ADDR", "unknown")
        if rate_limit(f"calc:{identity}", settings.CALCULATIONS_PER_MINUTE):
            return error_response(request, 429, "Лимит расчётов достигнут. Повторите через минуту.")
        if not calculation_slot.acquire(blocking=False):
            return error_response(request, 429, "Выполняется другой расчёт. Повторите позже.")
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                return view(request, *args, **kwargs)
        except (FloatingPointError, OverflowError):
            return error_response(request, 400, "Значения выходят за численный диапазон расчёта.")
        finally:
            calculation_slot.release()
    return wrapped
