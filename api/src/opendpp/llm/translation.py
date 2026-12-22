TRANSLATED_TEXT_PATHS = {
    ("identification", "productName"),
    ("composition", "materials", "*", "name"),
    ("compliance", "substancesOfConcern", "*", "name"),
    ("lifecycleGuidance", "careInstructions", "*"),
    ("lifecycleGuidance", "repairGuidance"),
    ("authority", "economicOperator", "address"),
    ("opendpp:changeSummary",),
}


def check_translation(source, translated, path=()):
    if type(source) is not type(translated):
        raise ValueError("Translation changed a value type")
    if isinstance(source, dict):
        if source.keys() != translated.keys():
            raise ValueError("Translation changed the document structure")
        for key in source:
            check_translation(source[key], translated[key], (*path, key))
    elif isinstance(source, list):
        if len(source) != len(translated):
            raise ValueError("Translation changed the document structure")
        for original, result in zip(source, translated, strict=True):
            check_translation(original, result, (*path, "*"))
    elif isinstance(source, str) and path in TRANSLATED_TEXT_PATHS:
        if not translated.strip() or len(translated) > max(4096, len(source) * 8):
            raise ValueError("Translation returned invalid text")
    elif translated != source:
        raise ValueError("Translation changed a protected value")


