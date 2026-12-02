"""Human wording for race findings (TASK-0295).

The owner reads a notification minutes after it arrives, without the run in
head: it has to say what broke in plain language, why it matters, and where
the full story is. Wording is code, not a model — the same finding must read
the same way every night (D6 of SPEC-0036).
"""

from __future__ import annotations

from typing import Any

# (class, oracle) -> (headline, what happened, why it matters, how to fix)
# The headline names the product-level problem, not the probe internals.
_KNOWN: dict[tuple[str, str], tuple[str, str, str, str]] = {
    ("T6", "O5"): (
        "Одну задачу забрали сразу несколько агентов",
        "Несколько агентов одновременно попытались взять одну и ту же задачу. "
        "Правильный ответ: один забирает, остальные получают отказ «уже занято». "
        "Фактически продукт ответил успехом нескольким.",
        "Каждый «победитель» считает задачу своей и начинает работу. "
        "Двое делают одну задачу, история claims расходится с реальностью, "
        "а задача может остаться в неверном статусе.",
        "Проверить транзакцию claim: проверка «свободна» и вставка должны быть "
        "атомарны, проигравший — 409 по контракту, не 500.",
    ),
    ("T4", "O4"): (
        "Двое одновременно создали объект с одинаковым slug",
        "Несколько клиентов одновременно отправили объект с одним и тем же "
        "slug — это уникальный ключ внутри проекта. Ожидался один успех и "
        "отказы 409, а успехов оказалось больше одного.",
        "В базе появляются два объекта с одинаковым адресом: ссылки ведут "
        "не туда, поиск и роутинг начинают путаться, а UI показывает дубль.",
        "Уникальный индекс должен быть единственным арбитром: ловить "
        "IntegrityError и отдавать 409 (образец — TASK-0227/0290).",
    ),
    ("T1", "O1"): (
        "Созданная запись не видна следующему запросу",
        "Клиент создал объект и сразу обратился к его дочернему ресурсу. "
        "Ожидалось, что запись уже видна, — но следующий запрос её не нашёл "
        "или получил ошибку.",
        "Это класс «ответ ушёл раньше commit»: клиент получил успех, "
        "а данные ещё не сохранены. Дальше цепочка «создал → использовал» "
        "падает у любого быстрого клиента, включая UI.",
        "Коммитить до ответа (или явно фиксировать порядок в teardown "
        "зависимостей) — образец: TASK-0140/0210.",
    ),
}

_GENERIC = (
    "Контур гонок нашёл нарушение контракта",
    "Параллельные запросы к одному ресурсу дали результат, которого контракт не допускает.",
    "Поведение под нагрузкой расходится с обещанным; клиенты получают "
    "неверный ответ или неверное состояние данных.",
    "Воспроизвести пробу и разобрать обработчик, который обслуживает этот endpoint.",
)


def verdict_word(verdict: str) -> str:
    return {
        "bug": "воспроизводится стабильно",
        "probabilistic bug": "воспроизводится не всегда",
        "flake": "похоже на флак",
        "env": "прогон не состоялся",
        "clean": "чисто",
    }.get(verdict, verdict)


def headline(finding: dict[str, Any]) -> str:
    klass, oracle = str(finding.get("class", "")), str(finding.get("oracle", ""))
    if (klass, oracle) in _KNOWN:
        return _KNOWN[(klass, oracle)][0]
    if klass == "T6":
        return "Конкурентный claim задачи сломан"
    return _GENERIC[0]


def what_happened(finding: dict[str, Any]) -> str:
    klass, oracle = str(finding.get("class", "")), str(finding.get("oracle", ""))
    return _KNOWN.get((klass, oracle), _GENERIC)[1]


def why_it_matters(finding: dict[str, Any]) -> str:
    klass, oracle = str(finding.get("class", "")), str(finding.get("oracle", ""))
    return _KNOWN.get((klass, oracle), _GENERIC)[2]


def how_to_fix(finding: dict[str, Any]) -> str:
    klass, oracle = str(finding.get("class", "")), str(finding.get("oracle", ""))
    return _KNOWN.get((klass, oracle), _GENERIC)[3]


def evidence_line(finding: dict[str, Any]) -> str:
    """One line with the numbers behind the verdict, for the issue body."""
    return (
        f"{verdict_word(str(finding.get('verdict', '')))}: "
        f"{finding.get('reproducibility', '?')} повторов, "
        f"оракул {finding.get('oracle', '?')}: {finding.get('detail', '')}"
    )


def env_explanation(report: dict[str, Any]) -> str:
    outcome = report.get("outcome")
    if outcome == "stand_unhealthy":
        return (
            "Стенд контура не отвечает на /health. Пробы не запускались — это не дефект продукта."
        )
    if outcome == "auth_failed":
        return (
            "Проба не смогла войти в систему (логин отклонён). Пробы не "
            "запускались — это не дефект продукта, но и не «чисто»."
        )
    if outcome == "budget_exhausted":
        return (
            "Бюджет времени прогона исчерпан — оставшиеся гипотезы не "
            "проверялись. Это ограничение прогона, не дефект продукта; "
            "частичный прогон честно помечен, «чисто» он не значит."
        )
    return "Прогон не состоялся: пробы не запускались."
