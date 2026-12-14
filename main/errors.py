"""Публичные сообщения об ошибках без содержимого запроса и исключений."""
from .templatetags.interface import ui
from django.http import JsonResponse
from django.shortcuts import render


ERRORS = {
    400: ("Не удалось обработать запрос",
          "Проверьте адрес страницы или откройте форму заново и повторите отправку."),
    401: ("Требуется вход", "Войдите в аккаунт и повторите действие."),
    408: ("Истекло время ожидания", "Проверьте соединение и повторите запрос."),
    414: ("Слишком длинный адрес", "Откройте раздел через меню и выберите параметры заново."),
    431: ("Слишком большие заголовки запроса",
          "Попробуйте открыть сайт в приватном окне. Если это поможет, очистите данные только этого сайта."),
    502: ("Нет ответа от приложения", "Сервер не получил корректный ответ. Повторите попытку чуть позже."),
    503: ("Сервис временно недоступен", "Попробуйте снова через несколько минут."),
    504: ("Сервер не успел ответить", "Если вы запускали расчёт, проверьте историю перед повторной отправкой."),
    403: ("Доступ ограничен",
          "Для этого раздела нужны дополнительные права. Проверьте, под каким именем вы вошли."),
    404: ("Страница не найдена",
          "Проверьте адрес. Возможно, ссылка устарела или страница больше недоступна."),
    405: ("Действие недоступно по ссылке",
          "Откройте нужный раздел и выполните действие с помощью кнопки на странице."),
    411: ("Не удалось определить размер данных",
          "Отправьте данные заново через форму на сайте."),
    413: ("Запрос слишком большой",
          "Общий размер данных превышает 2 МиБ. Уменьшите файл или отправьте меньше строк."),
    429: ("Слишком много запросов",
          "Подождите минуту и повторите попытку."),
    500: ("Ошибка на сервере",
          "Не удалось завершить запрос. Повторите попытку чуть позже."),
}


def recovery_action(request, status):
    if status >= 500:
        return ("", "Повторить попытку") if request.method == "GET" else None
    source = getattr(request.resolver_match, "url_name", None) or ""
    if source in ("login", "register", "dataset_create", "account_data"):
        return source, "Открыть форму"
    if source in ("pressure_check", "quick_fit", "quick_fit_transfer"):
        return "quick_fit", "К быстрому подбору"
    if source == "reference":
        return "reference", "В справочник"
    if source.startswith("result_"):
        return "result_list", "К истории расчётов"
    if source.startswith("dataset_"):
        return "dataset_list", "К наборам данных"
    user = getattr(request, "user", None)
    if status == 401 or (status == 403 and not (user and user.is_authenticated)):
        return "login", "Войти"
    return None


def error_response(request, status, message=None, *, title=None):
    heading, description = ERRORS.get(status, (
        "Не удалось выполнить запрос", "Проверьте введённые данные или попробуйте снова позже."
    ))
    if request.path_info.startswith("/api/"):
        response = JsonResponse({"error": ui(message or description)}, status=status)
    else:
        # При сбое БД или раннем отказе не обращаемся к сессии и контекстным процессорам.
        standalone = status >= 500 or status in (400, 411, 413, 414, 431)
        context = {
            "code": status, "heading": ui(title or heading), "description": ui(message or description),
            "action": recovery_action(request, status),
            "standalone": standalone,
        }
        response = render(None if standalone else request, "error.html", context, status=status)
    response.custom_error = True
    response["Cache-Control"] = "no-store"
    if status == 429:
        response["Retry-After"] = "60"
    return response


def bad_request(request, exception):
    return error_response(request, 400)


def forbidden(request, exception):
    return error_response(request, 403)


def csrf_failure(request, reason=""):
    return error_response(request, 403,
                          "Форма устарела или браузер не передал необходимые данные. Откройте форму заново и повторите отправку.",
                          title="Не удалось подтвердить отправку")


def not_found(request, exception):
    return error_response(request, 404)


def server_error(request):
    return error_response(request, 500)
