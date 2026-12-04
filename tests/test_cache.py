from probe.core.cache import Cache, cache_key, prompt_key


def test_key_depends_on_every_part():
    base = cache_key("t", "s", "u", "m")
    assert base != cache_key("t2", "s", "u", "m")
    assert base != cache_key("t", "s", "u", "m2")
    assert base == cache_key("t", "s", "u", "m")


def test_put_get_and_prompt_lookup():
    c = Cache()
    c.put(cache_key("t", "s", "u", "m"), prompt_key("t", "s", "u"), "m", '{"a":1}')
    assert c.get(cache_key("t", "s", "u", "m")) == '{"a":1}'
    assert c.get_by_prompt(prompt_key("t", "s", "u")) == '{"a":1}'
    assert c.get("missing") is None and len(c) == 1


def test_json_roundtrip_and_missing_file(tmp_path):
    c = Cache()
    c.put("k", "p", "m", "{}")
    path = str(tmp_path / "demo.json")
    assert c.export_json(path) == 1
    d = Cache()
    assert d.import_json(path) == 1 and d.get("k") == "{}"
    assert Cache().import_json(str(tmp_path / "nope.json")) == 0


def test_file_backed_cache_persists(tmp_path):
    path = str(tmp_path / "sub" / "c.sqlite")
    Cache(path).put("k", "p", "m", "x")
    assert Cache(path).get("k") == "x"
