"""Translation layer: catalogues are well-formed, kept names survive and lookups fall back safely."""

import re
from pathlib import Path

import pytest

from src import i18n
from src.i18n.locales import de, es, sv, zh

CATALOGUES = {"zh": zh, "es": es, "de": de, "sv": sv}


@pytest.fixture(autouse=True)
def _restore_language():
    yield
    i18n.set_language("en")


def test_catalogues_keep_placeholders_and_cover_the_same_strings():
    for code, mod in CATALOGUES.items():
        for eng, tra in mod.TEMPLATES.items():
            assert eng.count("{}") == tra.count("{}"), (code, eng)
        assert not [k for k in mod.TRANSLATIONS if "{}" in k], code
    for mod in (de, sv):
        assert set(mod.TRANSLATIONS) >= set(es.TRANSLATIONS) | set(zh.TRANSLATIONS)
        assert set(mod.TEMPLATES) == set(es.TEMPLATES)
    assert set(es.TEMPLATES) >= set(zh.TEMPLATES)


def test_lookups_translate_fall_back_and_prefer_specific_templates():
    i18n.set_language("en")
    assert i18n.tr("Config") == "Config"
    assert i18n.normalise_language("zh_CN") == "zh"
    assert i18n.normalise_language("xx") == "en"
    for code in CATALOGUES:
        i18n.set_language(code)
        assert i18n.tr("Config") != "Config", code
        assert i18n.tr("not in any catalogue") == "not in any catalogue", code
        assert i18n.tr("Stemlight") == "Stemlight", code
        for shown in ("Background Optimisation Error — x", "BnB complete: 5 layouts checked, best 7"):
            translated = i18n.tr(shown)
            assert translated != shown and "Error —" not in translated, (code, shown)
            assert "layouts checked" not in translated, (code, shown)


def test_template_placeholder_matches_empty_text():
    """A `{}` slot may be empty (e.g. an empty plural suffix) and must still match."""
    i18n._catalogs["zz"] = ({}, [i18n._compile_template("Layout{} found", "Found{}")])
    try:
        i18n._language = "zz"
        assert i18n.tr("Layout found") == "Found"
        assert i18n.tr("Layouts found") == "Founds"
    finally:
        i18n._catalogs.pop("zz", None)
        i18n._cache.clear()
        i18n.set_language("en")


def test_jargon_model_and_optimiser_names_are_never_translated():
    names = re.compile(r"Simulated Annealing|Annealing|Brute Force|Exact Tracking|Brute Force"
                       r"|Branch-and-Bound|\bBnB\b|Kirkwood|\bExact\b|\bLight\b(?! blue)")
    hat = re.compile(r"(?<![A-Za-z])hats?(?![A-Za-z])", re.IGNORECASE)
    for code, mod in CATALOGUES.items():
        entries = {**mod.TRANSLATIONS, **mod.TEMPLATES}
        lost = [
            (english, name)
            for english, translated in entries.items()
            for name in set(names.findall(english))
            if not re.search(re.escape(name) + r"(?![A-Za-z])", translated)  # "Exacto" isn't "Exact"
        ]
        assert not lost, (code, lost[:5])
        assert not [en for en, tr in entries.items() if len(hat.findall(tr)) < len(hat.findall(en))], code
        assert not [tr for tr in entries.values() if "分支定界" in tr], code


def test_both_build_scripts_bundle_the_catalogues():
    """They're imported by name at run time, so a built app would silently stay English without this."""
    root = Path(__file__).resolve().parent.parent
    package = re.search(r'import_module\(f"([\w.]+)\.\{code\}"\)', Path(i18n.__file__).read_text("utf-8")).group(1)
    assert (root / package.replace(".", "/") / "es.py").is_file()
    for script in ("build.sh", "build.bat"):
        assert f"--collect-submodules {package}" in (root / script).read_text("utf-8"), script


def test_menu_cards_dropdowns_and_tooltips_are_translated():
    import stemlight
    from src.core import constants

    for code, mod in CATALOGUES.items():
        for program in stemlight.build_programs():
            assert program.description in mod.TRANSLATIONS, (code, program.description)
        i18n.set_language(code)
        for text in (constants.OPTIMISER_BRUTE_TOOLTIP, constants.OPTIMISER_BRUTE_CLEARED_TOOLTIP):
            assert i18n.tr(text) != text, code
        # dropdown entries keep the model / optimiser name and translate the bracketed tag
        for entry in [*constants.SOLVER_DISPLAY_NAMES.values(), *constants.OPTIMISER_DISPLAY_NAMES.values()]:
            name = entry.split(" (")[0]
            shown = i18n.tr(entry)
            assert re.match(re.escape(name) + r"\s?[(（]", shown), (code, shown)
            if not name.startswith("Brute Force"):  # its bracket is a formula
                assert shown != entry, (code, entry)
