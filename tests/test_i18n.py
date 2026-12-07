"""Translation layer: catalogs are well-formed and lookups fall back safely."""

import importlib
import re
import pytest

from src.assets import i18n
from src.assets.locales import de, es, sv, zh


@pytest.fixture(autouse=True)
def _restore_language():
    yield
    i18n.set_language("en")


@pytest.mark.parametrize("mod", [zh, es, de, sv])
def test_catalog_placeholders_and_keys(mod):
    for eng, tra in mod.TEMPLATES.items():
        assert eng.count("{}") == tra.count("{}"), eng
    assert not [k for k in mod.TRANSLATIONS if "{}" in k]


@pytest.mark.parametrize("code", ["zh", "es", "de", "sv"])
def test_tr_translates_templates_and_falls_back(code):
    i18n.set_language(code)
    assert i18n.tr("Config") != "Config"
    assert i18n.tr("some string that is not in any catalog") == "some string that is not in any catalog"
    assert i18n.tr("Stemlight") == "Stemlight"


def test_english_is_identity_and_bad_codes_normalise():
    i18n.set_language("en")
    assert i18n.tr("Config") == "Config"
    assert i18n.normalise_language("zh_CN") == "zh"
    assert i18n.normalise_language("xx") == "en"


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


@pytest.mark.parametrize("mod", [zh, es, de, sv])
def test_main_menu_card_descriptions_are_translated(mod):
    import Main_Menu

    for program in Main_Menu.build_programs():
        assert program.description in mod.TRANSLATIONS, program.description


@pytest.mark.parametrize("code", ["es", "zh", "de", "sv"])
def test_hat_is_never_translated(code):
    """'Hat' is nether tree farming jargon and has to survive translation as is."""
    catalog = importlib.import_module(f"src.assets.locales.{code}")
    entries = {**catalog.TRANSLATIONS, **getattr(catalog, "TEMPLATES", {})}
    hat = re.compile(r"(?<![A-Za-z])hats?(?![A-Za-z])", re.IGNORECASE)
    lost = [en for en, tr in entries.items() if len(hat.findall(tr)) < len(hat.findall(en))]
    assert not lost


@pytest.mark.parametrize("code", ["es", "zh", "de", "sv"])
def test_dropdown_entries_keep_the_name_and_translate_the_tag(code):
    from src.assets.constants import OPTIMISER_DISPLAY_NAMES, SOLVER_DISPLAY_NAMES

    i18n.set_language(code)
    for entry in [*SOLVER_DISPLAY_NAMES.values(), *OPTIMISER_DISPLAY_NAMES.values()]:
        name = entry.split(" (")[0]
        shown = i18n.tr(entry)
        assert re.match(re.escape(name) + r"\s?[(（]", shown), shown
        if not name.startswith("Exact Brute Force"):  # its bracket is a formula
            assert shown != entry, entry


@pytest.mark.parametrize("mod", [zh, es, de, sv])
def test_model_and_optimiser_names_are_never_translated(mod):
    names = re.compile(r"Simulated Annealing|Annealing|Exact Brute Force|Exact Tracking|Brute Force|Branch-and-Bound|\bBnB\b|Kirkwood"
                       r"|\bExact\b|\bLight\b(?! blue)")
    lost = [
        (english, name)
        for catalog in (mod.TRANSLATIONS, mod.TEMPLATES)
        for english, translated in catalog.items()
        for name in set(names.findall(english))
        if not re.search(re.escape(name) + r"(?![A-Za-z])", translated)  # "Exacto" isn't "Exact"
    ]
    assert not lost, lost[:5]


@pytest.mark.parametrize("code", ["es", "zh", "de", "sv"])
def test_brute_force_tooltips_are_translated(code):
    from src.assets import constants

    i18n.set_language(code)
    for text in (constants.OPTIMISER_BRUTE_TOOLTIP, constants.OPTIMISER_BRUTE_CLEARED_TOOLTIP):
        assert i18n.tr(text) != text


@pytest.mark.parametrize("language", ["es", "zh", "de", "sv"])
def test_branch_and_bound_is_never_translated(language):
    import importlib

    catalogue = importlib.import_module(f"src.assets.locales.{language}")
    for table in (catalogue.TRANSLATIONS, getattr(catalogue, "TEMPLATES", {})):
        for english, translated in table.items():
            for name in ("Branch-and-Bound", "BnB"):
                if name in english:
                    assert name in translated, (english, translated)
            assert "分支定界" not in translated


def test_every_language_covers_the_same_strings():
    for mod in (de, sv):
        assert set(mod.TRANSLATIONS) >= set(es.TRANSLATIONS) | set(zh.TRANSLATIONS)
        assert set(mod.TEMPLATES) == set(es.TEMPLATES) | set(zh.TEMPLATES)


@pytest.mark.parametrize("code", ["es", "zh", "de", "sv"])
def test_specific_templates_win_over_generic_ones(code):
    i18n.set_language(code)
    for shown in ("Background Optimisation Error \u2014 x", "BnB complete: 5 layouts checked, best 7"):
        assert "Error \u2014" not in i18n.tr(shown) and "layouts checked" not in i18n.tr(shown)
        assert i18n.tr(shown) != shown
