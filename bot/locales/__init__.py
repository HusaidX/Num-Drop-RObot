from bot.locales import ar, en, hi, ko, ru, zh

LANGUAGES = {
    "en": ("English", en.TEXTS),
    "zh": ("中文", zh.TEXTS),
    "ko": ("한국어", ko.TEXTS),
    "hi": ("हिन्दी", hi.TEXTS),
    "ru": ("Русский", ru.TEXTS),
    "ar": ("العربية", ar.TEXTS),
}

DEFAULT_LANG = "en"


def get_text(lang: str | None, key: str, **kwargs) -> str:
    code = (lang or DEFAULT_LANG).lower()
    table = LANGUAGES.get(code, LANGUAGES[DEFAULT_LANG])[1]
    template = table.get(key) or LANGUAGES[DEFAULT_LANG][1].get(key, key)
    return template.format(**kwargs) if kwargs else template
