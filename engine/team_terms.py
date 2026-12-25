"""Labels for the team progress line."""

def terms(lang):
    if lang == "ru":
        return ("Раунд", "Файлы", "Запросы")
    return ("Round", "Files", "Requests")


def revision_terms(lang):
    if lang == "ru":
        return ("Доработка", "Без правок")
    return ("Rework", "Carried over")
