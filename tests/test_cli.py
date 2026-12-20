import json

import pytest

from ptmweave.cache import Cache
from ptmweave.cli import main

from . import fake_sources
from .helpers import FIXTURES, seed_uniprot


@pytest.fixture
def cache_dir(tmp_path, monkeypatch):
    fake_sources.install(monkeypatch)
    seed_uniprot(Cache(tmp_path / "cache"))
    return tmp_path / "cache"


def test_sources_lists_every_connector(capsys):
    assert main(["sources"]) == 0
    out = capsys.readouterr().out
    for name in ("omnipath", "dbptm", "ptmcode", "kinase_library", "kinet", "proteomicsdb", "uniprot"):
        assert name in out
    assert main(["sources", "-v"]) == 0
    assert "No licence or terms of use" in capsys.readouterr().out


def test_build_show_check_licences(cache_dir, tmp_path, capsys):
    out = tmp_path / "net"
    rc = main(["build", str(FIXTURES / "entities.csv"), "-o", str(out), "--sources", "fake,fakenc",
               "--expand", "upstream:1", "--min-score", "fake=0.5", "--cache", str(cache_dir), "--csv"])
    assert rc == 0
    text = capsys.readouterr()
    assert "warning: Fake NC is in this network" in text.err
    assert "NON-COMMERCIAL" in text.out
    assert (out / "edges.csv").is_file()
    assert main(["show", str(out)]) == 0
    assert "unmapped input entities: 4" in capsys.readouterr().out
    assert main(["check", str(out)]) == 0
    assert "valid ptmweave-network/1" in capsys.readouterr().out
    assert main(["licences", str(out)]) == 0
    lic = capsys.readouterr().out
    assert "non-commercial data: YES" in lic and "CC BY-NC 4.0" in lic
    assert main(["licences", str(out), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["licences"]["non_commercial"] is True


def test_check_fails_on_a_broken_network(cache_dir, tmp_path, capsys):
    out = tmp_path / "net"
    main(["build", str(FIXTURES / "entities.csv"), "-o", str(out), "--sources", "fake", "--cache", str(cache_dir)])
    m = json.loads((out / "manifest.json").read_text())
    del m["unmapped"]
    (out / "manifest.json").write_text(json.dumps(m))
    capsys.readouterr()
    assert main(["check", str(out)]) == 1
    assert "unmapped" in capsys.readouterr().out


def test_errors_are_reported_not_raised(cache_dir, tmp_path, capsys):
    assert main(["fetch", "fakeoff"]) == 1
    assert "fakeoff is off: No terms found" in capsys.readouterr().err
    assert main(["build", str(FIXTURES / "entities.csv"), "-o", str(tmp_path / "n"), "--sources", "fake",
                 "--cache", str(tmp_path / "empty"), "--offline"]) == 1
    assert "ptmweave fetch uniprot" in capsys.readouterr().err
    assert main(["cache-dir", "--cache", str(cache_dir)]) == 0
    assert capsys.readouterr().out.strip() == str(cache_dir)


def test_clear_index_and_no_index(tmp_path, capsys):
    from ptmweave import index
    from ptmweave.cache import Cache

    from .helpers import seed_uniprot
    from .test_omnipath import seed_omnipath

    c = Cache(tmp_path / "cache")
    seed_uniprot(c)
    seed_omnipath(c)
    args = [str(FIXTURES / "entities.csv"), "--sources", "omnipath", "--cache", str(c.root), "--offline"]
    assert main(["build", *args, "-o", str(tmp_path / "a"), "--no-index"]) == 0
    assert not (c.folder("omnipath") / index.FOLDER).exists()
    assert main(["build", *args, "-o", str(tmp_path / "b")]) == 0
    assert main(["clear-index", "omnipath", "--cache", str(c.root)]) == 0
    assert "removed 1 index file(s)" in capsys.readouterr().out
