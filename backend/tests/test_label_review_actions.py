import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID

from app.services.library_service import LibraryService


def make_review_service():
    pattern = SimpleNamespace(
        id=3, human_label="Rain", verified_species_id=12, representative_segment_id=26,
        occurrences=[SimpleNamespace(audio_segment_id=26)],
        extra_metadata={"label_review_records": []},
    )
    result = Mock()
    result.scalar_one_or_none.return_value = pattern
    service = LibraryService.__new__(LibraryService)
    service.session = SimpleNamespace(
        execute=AsyncMock(return_value=result),
        get=AsyncMock(return_value=object()),
        commit=AsyncMock(),
        scalar=AsyncMock(return_value="Reference sound"),
    )
    return service, pattern


def test_confirm_and_correct_save_structured_records():
    service, pattern = make_review_service()
    first = asyncio.run(service.review_label(3, 26, "confirm", 7, reason="listened"))
    assert UUID(first["review_id"])
    assert first["reference_label"] == "Reference sound"
    assert first["label"] == "Rain"
    assert first["decision"] == "confirmed"
    second = asyncio.run(service.review_label(
        3, 26, "correct", 7, corrected_label="Wind", reason="incorrect_label"
    ))
    assert second["previous_label"] == "Rain"
    assert second["label"] == "Wind"
    assert second["decision"] == "provisional"
    assert second["reviewer_id"] == 7
    assert second["recorded_at"].endswith("Z")
    assert set(second) == {
        "review_id", "pattern_id", "clip_id", "action", "reference_label", "previous_label",
        "label", "decision", "reviewer_id", "recorded_at", "reason",
    }
    assert pattern.extra_metadata["label_review_records"] == [first, second]
    assert pattern.human_label == "Wind"


def test_review_rejects_unrelated_clip():
    service, _ = make_review_service()
    try:
        asyncio.run(service.review_label(3, 99, "confirm", 7))
    except ValueError as exc:
        assert "does not belong" in str(exc)
    else:
        raise AssertionError("Unrelated clip accepted")
    service.session.commit.assert_not_awaited()

def test_review_without_verified_reference_records_null():
    service, pattern = make_review_service()
    pattern.verified_species_id = None
    record = asyncio.run(service.review_label(3, 26, "confirm", 7))
    assert record["reference_label"] is None
    service.session.scalar.assert_not_awaited()
