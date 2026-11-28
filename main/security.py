"""Лимиты однопроцессного стенда с несколькими потоками WSGI."""
import logging
import time
from functools import wraps
from threading import BoundedSemaphore, Lock

import numpy as np
from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.dispatch import receiver
from django.http import HttpResponse, JsonResponse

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


def refusal(request, message, status):
    if request.path.startswith("/api/"):
        response = JsonResponse({"error": message}, status=status)
    else:
        response = HttpResponse(message, content_type="text/plain; charset=utf-8", status=status)
    if status == 429:
        response["Retry-After"] = "60"
    return response


class StandSecurity:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        length = request.META.get("CONTENT_LENGTH") or "0"
        if not length.isascii() or not length.isdecimal() or len(length) > 16:
            response = refusal(request, "Некорректная длина запроса.", 400)
        elif int(length) > settings.DATA_UPLOAD_MAX_MEMORY_SIZE:
            response = refusal(request, "Размер запроса превышает 2 МиБ.", 413)
        elif request.method == "POST" and (
            request.META.get("HTTP_TRANSFER_ENCODING") or not request.META.get("CONTENT_LENGTH")
        ):
            response = refusal(request, "Для загрузки требуется Content-Length.", 411)
        else:
            response = self.get_response(request)
        response["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        if response.status_code in (403, 404, 411, 413, 429):
            audit.info("request_rejected status=%d", response.status_code)
        return response

    def process_view(self, request, view, args, kwargs):
        if request.method == "POST" and request.resolver_match.url_name == "login":
            address = request.META.get("REMOTE_ADDR", "unknown")
            if rate_limit(f"login:{address}", settings.LOGIN_PER_MINUTE):
                return refusal(request, "Слишком много попыток входа. Повторите через минуту.", 429)


def limited_calculation(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        identity = request.user.pk if request.user.is_authenticated else "guest:" + request.META.get("REMOTE_ADDR", "unknown")
        if rate_limit(f"calc:{identity}", settings.CALCULATIONS_PER_MINUTE):
            return refusal(request, "Лимит расчётов достигнут. Повторите через минуту.", 429)
        if not calculation_slot.acquire(blocking=False):
            return refusal(request, "Выполняется другой расчёт. Повторите позже.", 429)
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                return view(request, *args, **kwargs)
        except (FloatingPointError, OverflowError):
            return refusal(request, "Значения выходят за численный диапазон расчёта.", 400)
        finally:
            calculation_slot.release()
    return wrapped
