from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from click import BadParameter

from testledger.cli import _load_config
from testledger.config import Config

SOURCE_CASES = [
    ("github", {"repo": "acme/shop"}, "max_runs", 200),
    ("gitlab", {"project": "acme/shop"}, "max_pipelines", 100),
    ("jenkins", {"url": "https://ci.example.com", "job": "shop/main"}, "max_builds", 100),
    ("azure_devops", {"org_url": "https://dev.azure.com/acme", "project": "shop"}, "max_builds", 100),
]


def _load_source_config(tmp_path: Path, source: str, values: dict) -> Config:
    path = tmp_path / "testledger.yml"
    path.write_text(yaml.safe_dump({"sources": {source: values}}), encoding="utf-8")
    return _load_config(path)


@pytest.mark.parametrize(("source", "minimal", "limit_field", "default_limit"), SOURCE_CASES)
def test_ci_source_models_apply_defaults(
    tmp_path: Path, source: str, minimal: dict, limit_field: str, default_limit: int
) -> None:
    config = _load_source_config(tmp_path, source, minimal)
    model = getattr(config.sources, source)

    assert getattr(model, limit_field) == default_limit
    assert model is not None


@pytest.mark.parametrize(("source", "minimal", "limit_field", "_default"), SOURCE_CASES)
def test_ci_source_models_reject_unknown_keys(
    tmp_path: Path, source: str, minimal: dict, limit_field: str, _default: int
) -> None:
    with pytest.raises(BadParameter, match=re.escape(f"sources.{source}.unexpected_option")):
        _load_source_config(tmp_path, source, {**minimal, "unexpected_option": True})


@pytest.mark.parametrize(("source", "minimal", "limit_field", "_default"), SOURCE_CASES)
def test_ci_source_models_reject_non_numeric_limits(
    tmp_path: Path, source: str, minimal: dict, limit_field: str, _default: int
) -> None:
    with pytest.raises(BadParameter, match=re.escape(f"sources.{source}.{limit_field}")):
        _load_source_config(tmp_path, source, {**minimal, limit_field: "lots"})


@pytest.mark.parametrize(
    ("source", "incomplete", "missing_field"),
    [
        ("github", {"workflow": "ci.yml"}, "repo"),
        ("gitlab", {"url": "https://gitlab.com"}, "project"),
        ("jenkins", {"url": "https://ci.example.com"}, "job"),
        ("azure_devops", {"org_url": "https://dev.azure.com/acme"}, "project"),
    ],
)
def test_ci_source_models_require_connection_identifiers(
    tmp_path: Path, source: str, incomplete: dict, missing_field: str
) -> None:
    with pytest.raises(BadParameter, match=re.escape(f"sources.{source}.{missing_field}")):
        _load_source_config(tmp_path, source, incomplete)


@pytest.mark.parametrize(("source", "minimal", "limit_field", "_default"), SOURCE_CASES)
def test_ci_source_models_require_positive_limits(
    tmp_path: Path, source: str, minimal: dict, limit_field: str, _default: int
) -> None:
    with pytest.raises(BadParameter, match=re.escape(f"sources.{source}.{limit_field}")):
        _load_source_config(tmp_path, source, {**minimal, limit_field: 0})


@pytest.mark.parametrize(
    ("source", "values", "field"),
    [
        ("github", {"repo": "acme"}, "repo"),
        ("gitlab", {"project": "acme"}, "project"),
    ],
)
def test_ci_source_models_validate_repository_identifiers(
    tmp_path: Path, source: str, values: dict, field: str
) -> None:
    with pytest.raises(BadParameter, match=re.escape(f"sources.{source}.{field}")):
        _load_source_config(tmp_path, source, values)


def test_ci_source_models_keep_existing_environment_defaults(tmp_path: Path) -> None:
    github = _load_source_config(tmp_path, "github", {"repo": "acme/shop"}).sources.github
    assert github is not None
    assert (github.workflow, github.token_env, github.artifact_name_contains) == (
        None,
        "GITHUB_TOKEN",
        "test",
    )

    gitlab = _load_source_config(tmp_path, "gitlab", {"project": "acme/shop"}).sources.gitlab
    assert gitlab is not None
    assert (gitlab.url, gitlab.token_env) == ("https://gitlab.com", "GITLAB_TOKEN")

    jenkins = _load_source_config(
        tmp_path, "jenkins", {"url": "https://ci.example.com", "job": "shop/main"}
    ).sources.jenkins
    assert jenkins is not None
    assert (jenkins.user_env, jenkins.token_env) == ("JENKINS_USER", "JENKINS_TOKEN")

    azure = _load_source_config(
        tmp_path, "azure_devops", {"org_url": "https://dev.azure.com/acme", "project": "shop"}
    ).sources.azure_devops
    assert azure is not None
    assert (azure.definition, azure.token_env) == (None, "AZURE_DEVOPS_TOKEN")


def test_init_and_demo_style_configs_still_load(tmp_path: Path) -> None:
    init_path = tmp_path / "init.yml"
    init_path.write_text(Config().dump_example(), encoding="utf-8")
    assert _load_config(init_path) == Config()

    demo_path = tmp_path / "demo.yml"
    demo_path.write_text(
        """
org_name: Acme Commerce (demo)
window_days: 90
rates:
  engineer_hourly_usd: 75
  ci_minute_usd: 0.008
  triage_minutes_per_false_alarm: 18
  maintenance_minutes_per_line: 1.5
  regression_value_usd: 2000
sources:
  junit_globs: ["ci-reports/**/TEST-*.xml"]
  cucumber_globs: ["ci-reports/**/cucumber.json"]
  git_repo: "."
""",
        encoding="utf-8",
    )
    assert _load_config(demo_path).org_name == "Acme Commerce (demo)"
