from dynasty.models import DocumentError, list_presets, load_document, load_preset, parse_document


def test_builtin_presets_load():
    assert list_presets() == ["julio-claudian", "tudors", "tokugawa"]
    for preset in list_presets():
        doc = load_preset(preset)
        assert doc.people
        assert doc.successions
        assert doc.end_year > doc.start_year
        ids = {p.id for p in doc.people}
        for suc in doc.successions:
            assert suc.ruler in ids
        for rel in doc.relations:
            assert rel.source in ids and rel.target in ids


def test_julio_claudian_year_format():
    doc = load_preset("julio-claudian")
    assert doc.format_year(-27) == "27 BC"
    assert doc.format_year(14) == "AD 14"
    suc = doc.active_succession(40)
    assert suc is not None
    assert suc.ruler == "caligula"


def test_tudors_and_tokugawa_succession():
    tudors = load_preset("tudors")
    assert tudors.active_succession(1558).ruler == "elizabeth-i"
    assert tudors.active_succession(1554).ruler == "mary-i"
    tokugawa = load_preset("tokugawa")
    assert tokugawa.active_succession(1716).ruler == "yoshimune"
    assert tokugawa.parallel


def test_load_document_defaults_to_preset():
    doc = load_document()
    assert doc.id == "julio-claudian"


def test_invalid_document():
    try:
        parse_document({"people": []})
    except DocumentError:
        return
    raise AssertionError("expected DocumentError")


def test_unknown_preset():
    try:
        load_preset("habsburg")
    except DocumentError as exc:
        assert "unknown preset" in str(exc)
        return
    raise AssertionError("expected DocumentError")
