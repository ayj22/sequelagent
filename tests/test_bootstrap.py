from analyst import bootstrap


def test_existing_data_is_left_alone(tmp_path, monkeypatch):
    serving = tmp_path / "serving.duckdb"
    serving.write_bytes(b"")
    monkeypatch.setattr(bootstrap.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rebuilt")))
    assert bootstrap.ensure_data(serving) is False
