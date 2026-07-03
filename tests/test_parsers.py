import json
from pathlib import Path

import pytest

from periscope.ingest.parsers import parse_package_lock, parse_requirements_txt

LOCKFILE = {
    "name": "demo-app",
    "lockfileVersion": 3,
    "packages": {
        "": {
            "name": "demo-app",
            "dependencies": {"express": "^4.18.0"},
            "devDependencies": {"jest": "^29.0.0"},
        },
        "node_modules/express": {
            "version": "4.18.2",
            "dependencies": {"body-parser": "1.20.1"},
        },
        "node_modules/body-parser": {"version": "1.20.1"},
        "node_modules/jest": {"version": "29.7.0"},
    },
}


def test_parse_package_lock(tmp_path: Path):
    lock = tmp_path / "package-lock.json"
    lock.write_text(json.dumps(LOCKFILE))
    m = parse_package_lock(lock)

    assert m.ecosystem == "npm"
    assert {"name": "express", "version": "4.18.2"} in m.versions
    assert len(m.versions) == 3

    direct = {(d["name"], d["scope"]) for d in m.direct}
    assert ("express", "prod") in direct
    assert ("jest", "dev") in direct

    assert {
        "from_name": "express",
        "from_version": "4.18.2",
        "to_name": "body-parser",
        "to_version": "1.20.1",
    } in m.edges


def test_parse_package_lock_rejects_v1(tmp_path: Path):
    lock = tmp_path / "package-lock.json"
    lock.write_text(json.dumps({"lockfileVersion": 1}))
    with pytest.raises(ValueError):
        parse_package_lock(lock)


def test_parse_requirements_txt(tmp_path: Path):
    reqs = tmp_path / "requirements.txt"
    reqs.write_text(
        "requests==2.31.0\n"
        "Flask==3.0.0  # comment\n"
        "unpinned-package\n"
        "-r other.txt\n"
    )
    m = parse_requirements_txt(reqs)
    assert m.ecosystem == "PyPI"
    assert {"name": "requests", "version": "2.31.0"} in m.versions
    assert {"name": "flask", "version": "3.0.0"} in m.versions
    assert len(m.versions) == 2  # unpinned + -r lines skipped
