from place_extractor.models import PlaceCandidate, RunStats


def test_no_trending_or_popularity_fields_added_to_contract_models():
    forbidden = {"trending", "popularity", "ranking", "frequency", "highly_searched"}
    stats_fields = set(RunStats.model_fields)
    candidate_fields = set(PlaceCandidate.model_fields)

    assert stats_fields.isdisjoint(forbidden)
    assert candidate_fields.isdisjoint(forbidden)
