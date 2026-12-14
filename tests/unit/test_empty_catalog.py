"""An empty batch cannot replace the last good catalog or start publication."""
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from zotero_scraper.__main__ import main
from zotero_scraper.cache.release_cache import ReleaseCache
from zotero_scraper.config.settings import ScraperConfig
from zotero_scraper.services.cache_scraper import CacheScraper
from zotero_scraper.services.publisher import PublisherService


@pytest.mark.parametrize("case", ["missing", "empty", "not-a-dir", "no-repos", "no-releases"])
def test_empty_batch_leaves_previous_outputs_and_publication_alone(
    tmp_path: Path, monkeypatch, case: str
):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "addons"
    if case == "not-a-dir":
        source.write_text("not a folder")
    elif case != "missing":
        source.mkdir()
        if case == "no-repos":
            (source / "README.md").write_text("No sources")
        elif case == "no-releases":
            (source / "demo@empty").touch()

    (tmp_path / "release_cache").mkdir()
    for file in ("addon_infos.json", "addon_infos_7.json"):
        (tmp_path / file).write_text('[{"repo":"demo/previous"}]')
    monkeypatch.setattr(
        sys, "argv",
        ["main.py", "--skip-build-cache", "--github_repository", "demo/catalog"],
    )
    with (
        patch("zotero_scraper.__main__.setup_logging"),
        patch.object(PublisherService, "publish") as publish,
        patch.object(PublisherService, "cleanup_caches") as cleanup,
        patch("zotero_scraper.services.cache_scraper.GitHubClient") as github,
    ):
        assert main() == 1
        publish.assert_not_called()
        cleanup.assert_not_called()
        assert not github.return_value.method_calls

    files = sorted(tmp_path.glob("addon_infos*.json"))
    assert [file.name for file in files] == ["addon_infos.json", "addon_infos_7.json"]
    assert all(file.read_text() == '[{"repo":"demo/previous"}]' for file in files)


def test_only_empty_full_catalog_is_blocked(tmp_path: Path):
    """A catalog can legitimately have no matches for one particular version."""
    config = ScraperConfig(input_dir=tmp_path, output_file=tmp_path / "catalog.json")
    (tmp_path / "demo@one").touch()
    scraper = CacheScraper(config, ReleaseCache(tmp_path / "cache"), ["7", "8"])
    info = Mock()
    info.to_dict.return_value = {
        "repo": "demo/one", "releases": [{"targetZoteroVersion": "7"}],
    }
    with patch.object(scraper, "_process_repo", side_effect=[info, None]):
        assert scraper.scrape_all() == [info.to_dict.return_value]
        assert (tmp_path / "catalog_8.json").read_text().strip() == "[]"
        before = {file: file.read_bytes() for file in tmp_path.glob("catalog*.json")}
        assert scraper.scrape_all() == []
        assert not scraper.version_output_files
        assert all(file.read_bytes() == saved for file, saved in before.items())
