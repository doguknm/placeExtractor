import json

from place_extractor import ExtractionResult, run
from place_extractor.models import PlaceCandidate, ResolvedPlace, StageError
from place_extractor.tagging import TaggingRule

from ..conftest import FIXTURE_EXPORT


class FakeExtractor:
    def __init__(self, place_names):
        self._place_names = place_names
        self.messages = None

    def extract(self, messages):
        self.messages = messages
        if not messages:
            return [], []
        candidates = [
            PlaceCandidate(name=name, source=messages[0], confidence=0.9)
            for name in self._place_names
        ]
        return candidates, []


class ExplodingExtractor:
    def extract(self, messages):
        raise AssertionError("extractor should not be called")


class FakeResolver:
    provider = "fake"

    def __init__(self, place_id_by_name=None, fail_names=()):
        self._ids = place_id_by_name or {}
        self._fail = set(fail_names)

    def resolve(self, candidate, city_hint=None):
        if candidate.name in self._fail:
            raise RuntimeError("boom")
        return ResolvedPlace(
            candidate=candidate,
            provider=self.provider,
            place_id=self._ids.get(candidate.name),
            resolved_name=candidate.name,
            resolution_confidence=1.0 if candidate.name in self._ids else 0.0,
        )


class FakePostFetcher:
    def __init__(self, caption=None, error=None, raises=None):
        self.caption = caption
        self.error = error
        self.raises = raises
        self.urls = []

    def fetch(self, shared_url):
        self.urls.append(shared_url)
        if self.raises is not None:
            raise self.raises
        return self.caption, self.error


def test_end_to_end_over_fixture_produces_valid_result(settings):
    result = run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=FakeExtractor(["Walter's Coffee Roastery"]),
        resolver=FakeResolver({"Walter's Coffee Roastery": "ChIJ1"}),
        post_fetcher=FakePostFetcher(),
    )
    assert isinstance(result, ExtractionResult)
    assert result.stats.messages_parsed == 2
    assert result.stats.candidates_extracted == 1
    assert result.stats.places_resolved == 1
    assert result.errors == []
    # contract survives a JSON round-trip (what hosts consume)
    reloaded = ExtractionResult.model_validate(json.loads(result.model_dump_json()))
    assert reloaded.places[0].place_id == "ChIJ1"
    assert reloaded.places[0].candidate.source.sender == "Ay\u015fe"


def test_dedupes_on_place_id(settings):
    result = run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=FakeExtractor(["Walter's", "Walters Coffee"]),  # same real place
        resolver=FakeResolver({"Walter's": "ChIJ1", "Walters Coffee": "ChIJ1"}),
        post_fetcher=FakePostFetcher(),
    )
    assert len(result.places) == 1
    assert result.stats.candidates_extracted == 2


def test_resolver_exception_becomes_stage_error_and_run_continues(settings):
    result = run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=FakeExtractor(["Good Place", "Bad Place"]),
        resolver=FakeResolver({"Good Place": "ChIJ2"}, fail_names={"Bad Place"}),
        post_fetcher=FakePostFetcher(),
    )
    assert [p.place_id for p in result.places] == ["ChIJ2"]
    assert result.stats.resolution_failures == 1
    assert any(e.stage == "resolve" and e.item == "Bad Place" for e in result.errors)


def test_unresolved_place_is_kept_for_host_review(settings):
    result = run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=FakeExtractor(["Mystery Cafe"]),
        resolver=FakeResolver(),  # resolves nothing
        post_fetcher=FakePostFetcher(),
    )
    assert len(result.places) == 1
    assert result.places[0].place_id is None
    assert result.stats.places_resolved == 0
    assert result.stats.resolution_failures == 1


def test_stage_error_model_is_serializable():
    err = StageError(stage="parse", item="x.json", error="bad")
    assert json.loads(err.model_dump_json())["stage"] == "parse"


def test_pipeline_applies_rules_before_resolution(settings):
    result = run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=FakeExtractor(["Walter's Coffee Roastery"]),
        resolver=FakeResolver({"Walter's Coffee Roastery": "ChIJ1"}),
        post_fetcher=FakePostFetcher(),
        rules=[
            TaggingRule(
                rule_type="keyword",
                pattern="Walter",
                field="keywords",
                action="add_keyword",
                value="coffee",
            )
        ],
    )

    assert result.places[0].candidate.keywords == ["coffee"]


def test_fetch_caption_is_passed_to_extractor(settings):
    extractor = FakeExtractor(["Kaputa\u015f Plaj\u0131"])
    fetcher = FakePostFetcher(caption="Kaputa\u015f Plaj\u0131 muhte\u015fem bir plaj")

    result = run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=extractor,
        resolver=FakeResolver({"Kaputa\u015f Plaj\u0131": "place-1"}),
        post_fetcher=fetcher,
    )

    assert result.errors == []
    assert fetcher.urls == ["https://www.instagram.com/reel/ABC123/"]
    assert extractor.messages[0].fetched_caption == "Kaputa\u015f Plaj\u0131 muhte\u015fem bir plaj"
    assert result.places[0].candidate.source.fetched_caption == "Kaputa\u015f Plaj\u0131 muhte\u015fem bir plaj"


def test_fetch_failure_is_stage_error_and_run_continues_with_export_text(settings):
    error = StageError(stage="fetch", item="https://www.instagram.com/reel/ABC123/", error="404")
    extractor = FakeExtractor(["Walter's Coffee Roastery"])

    result = run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=extractor,
        resolver=FakeResolver({"Walter's Coffee Roastery": "ChIJ1"}),
        post_fetcher=FakePostFetcher(error=error),
    )

    assert [p.place_id for p in result.places] == ["ChIJ1"]
    assert any(e.stage == "fetch" for e in result.errors)
    assert extractor.messages[0].fetched_caption is None


def test_post_fetcher_raise_is_stage_error_and_run_continues(settings):
    result = run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=FakeExtractor(["Walter's Coffee Roastery"]),
        resolver=FakeResolver({"Walter's Coffee Roastery": "ChIJ1"}),
        post_fetcher=FakePostFetcher(raises=RuntimeError("network")),
    )

    assert [p.place_id for p in result.places] == ["ChIJ1"]
    assert any(e.stage == "fetch" and "network" in e.error for e in result.errors)


def test_seen_links_skip_before_fetch_and_extract(settings):
    seen_links = {"https://www.instagram.com/reel/ABC123/"}
    fetcher = FakePostFetcher(caption="should not be fetched")
    extractor = FakeExtractor([])

    result = run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=extractor,
        resolver=FakeResolver(),
        post_fetcher=fetcher,
        seen_links=seen_links,
    )

    assert result.stats.messages_parsed == 2
    assert fetcher.urls == []
    assert [message.shared_url for message in extractor.messages] == [None]
    assert result.places == []


def test_seen_links_set_is_updated_with_newly_examined_links(settings):
    seen_links = set()

    run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=FakeExtractor([]),
        resolver=FakeResolver(),
        post_fetcher=FakePostFetcher(),
        seen_links=seen_links,
    )

    assert seen_links == {"www.instagram.com/reel/ABC123"}


def test_run_does_not_write_dedup_state_files(settings, tmp_path):
    before = set(tmp_path.iterdir())

    run(
        FIXTURE_EXPORT,
        settings=settings,
        extractor=FakeExtractor([]),
        resolver=FakeResolver(),
        post_fetcher=FakePostFetcher(),
        seen_links=set(),
    )

    assert set(tmp_path.iterdir()) == before




