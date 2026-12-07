"""Translation layer: catalogs are well-formed and lookups fall back safely."""

import importlib
import re
import pytest

from src.assets import i18n
from src.assets.locales import es, zh


@pytest.fixture(autouse=True)
def _restore_language():
    yield
    i18n.set_language("en")


@pytest.mark.parametrize("mod", [zh, es])
def test_catalog_placeholders_and_keys(mod):
    for eng, tra in mod.TEMPLATES.items():
        assert eng.count("{}") == tra.count("{}"), eng
    assert not [k for k in mod.TRANSLATIONS if "{}" in k]


@pytest.mark.parametrize("code", ["zh", "es"])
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


@pytest.mark.parametrize("mod", [zh, es])
def test_main_menu_card_descriptions_are_translated(mod):
    import Main_Menu

    for program in Main_Menu.build_programs():
        assert program.description in mod.TRANSLATIONS, program.description


@pytest.mark.parametrize("code", ["es", "zh"])
def test_hat_is_never_translated(code):
    """'Hat' is nether tree farming jargon and has to survive translation as is."""
    catalog = importlib.import_module(f"src.assets.locales.{code}")
    entries = {**catalog.TRANSLATIONS, **getattr(catalog, "TEMPLATES", {})}
    hat = re.compile(r"(?<![A-Za-z])hats?(?![A-Za-z])", re.IGNORECASE)
    lost = [en for en, tr in entries.items() if len(hat.findall(tr)) < len(hat.findall(en))]
    assert not lost


@pytest.mark.parametrize("code", ["es", "zh"])
def test_every_optimiser_name_is_translated(code):
    from src.assets.constants import OPTIMISER_BRUTE_CLEARED_NAME, OPTIMISER_DISPLAY_NAMES

    i18n.set_language(code)
    assert not [name for name in [*OPTIMISER_DISPLAY_NAMES.values(), OPTIMISER_BRUTE_CLEARED_NAME] if i18n.tr(name) == name]


@pytest.mark.parametrize("code", ["es", "zh"])
def test_brute_force_tooltips_are_translated(code):
    from src.assets import constants

    i18n.set_language(code)
    for text in (constants.OPTIMISER_BRUTE_TOOLTIP, constants.OPTIMISER_BRUTE_CLEARED_TOOLTIP):
        assert i18n.tr(text) != text


@pytest.mark.parametrize("language", ["es", "zh"])
def test_branch_and_bound_is_never_translated(language):
    import importlib

    catalogue = importlib.import_module(f"src.assets.locales.{language}")
    for table in (catalogue.TRANSLATIONS, getattr(catalogue, "TEMPLATES", {})):
        for english, translated in table.items():
            for name in ("Branch-and-Bound", "BnB"):
                if name in english:
                    assert name in translated, (english, translated)
            assert "分支定界" not in translated
