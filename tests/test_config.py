from pathlib import Path

from dynasty.config import RenderConfig, load_config_file, merge_config


def test_cli_string_contains_core_flags():
    cfg = RenderConfig(preset="tudors", mode="tree", theme="parchment", aspect="9:16")
    text = cfg.to_cli()
    assert "--preset tudors" in text
    assert "--mode tree" in text
    assert "--theme parchment" in text
    assert "--aspect 9:16" in text


def test_load_toml_yaml_json(tmp_path: Path):
    toml = tmp_path / "a.toml"
    toml.write_text('theme = "encyclopedia"\nfps = 12\n', encoding="utf-8")
    yaml = tmp_path / "b.yaml"
    yaml.write_text("mode: timeline\ngrain: 0.2\n", encoding="utf-8")
    js = tmp_path / "c.json"
    js.write_text('{"aspect": "9:16", "font_scale": 1.2}', encoding="utf-8")
    cfg = merge_config(RenderConfig(), load_config_file(toml))
    cfg = merge_config(cfg, load_config_file(yaml))
    cfg = merge_config(cfg, load_config_file(js))
    assert cfg.theme == "encyclopedia"
    assert cfg.fps == 12
    assert cfg.mode == "timeline"
    assert cfg.grain == 0.2
    assert cfg.aspect == "9:16"
    assert cfg.font_scale == 1.2


def test_invalid_mode():
    cfg = RenderConfig(mode="spiral")
    try:
        cfg.validate()
    except ValueError:
        return
    raise AssertionError("expected ValueError")
