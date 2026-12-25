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
        "label", "decision", "reviewer_id", "recorded_at", "reason", "provenance",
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
    assert service.session.scalar.await_count == 1  # filename lookup only

def test_documented_example_matches_persisted_review_fields():
    import json
    from pathlib import Path
    from datetime import datetime

    example_path = Path(__file__).resolve().parents[2] / "docs" / "label-review-record.example.json"
    example = json.loads(example_path.read_text(encoding="utf-8"))
    service, pattern = make_review_service()
    saved = asyncio.run(service.review_label(
        3, 26, "correct", 7, corrected_label="Wind", reason="incorrect_label"
    ))

    # Exact field equality also excludes recording paths and location metadata.
    assert set(example) == set(saved) == {
        "review_id", "pattern_id", "clip_id", "action", "reference_label",
        "previous_label", "label", "decision", "reviewer_id", "recorded_at", "reason", "provenance",
    }
    UUID(example["review_id"])
    assert datetime.fromisoformat(example["recorded_at"].replace("Z", "+00:00")).tzinfo
    assert isinstance(example["clip_id"], int)
    assert example["reference_label"]
    assert example["action"] == "correct"
    assert example["decision"] == "provisional"
    assert example["reviewer_id"] > 0
    assert pattern.extra_metadata["label_review_records"][-1] == saved


def test_correction_with_coordinates_is_rejected():
    service, pattern = make_review_service()
    for text in ("Rain 12.9716, 77.5946", "Rain at GPS point", "Rain lat: 12", "Rain 12\u00b0N"):
        try:
            asyncio.run(service.review_label(3, 26, "correct", 7, corrected_label=text))
        except ValueError as exc:
            assert "location" in str(exc)
        else:
            raise AssertionError("Location text accepted: " + text)
    assert pattern.human_label == "Rain"
    service.session.commit.assert_not_awaited()


def test_old_label_with_coordinates_is_redacted_in_record():
    service, pattern = make_review_service()
    pattern.human_label = "Koel 12.9716, 77.5946"
    record = asyncio.run(service.review_label(3, 26, "correct", 7, corrected_label="Asian Koel"))
    assert record["previous_label"] == "[location removed]"


def test_sample_provenance_is_saved_without_filename_or_location():
    service, pattern = make_review_service()
    pattern.verified_species_id = None
    service.session.scalar = AsyncMock(return_value="XC825550 - Indian Flying Fox 12.9716, 77.5946.mp3")
    record = asyncio.run(service.review_label(3, 26, "confirm", 7))
    assert record["provenance"]["sample_clip_id"] == "WSA-AUD-0003"
    assert "12.9716" not in str(record) and ".mp3" not in str(record)


def test_unlisted_clip_provenance_is_not_recorded():
    service, _ = make_review_service()
    record = asyncio.run(service.review_label(3, 26, "confirm", 7))
    assert set(record["provenance"].values()) == {"not recorded"}


def test_complete_saved_record_matches_example_and_excludes_location_fields():
    import json
    from pathlib import Path

    example = json.loads((Path(__file__).resolve().parents[2] /
                          "docs/label-review-record.example.json").read_text(encoding="utf-8"))
    service, pattern = make_review_service()
    pattern.human_label = example["previous_label"]
    service.session.scalar = AsyncMock(side_effect=[
        example["reference_label"], "XC825550 sample.mp3"
    ])
    saved = asyncio.run(service.review_label(
        example["pattern_id"], example["clip_id"], "correct", example["reviewer_id"],
        corrected_label=example["label"], reason=example["reason"]
    ))

    # The generated UUID and timestamp vary on each review.
    assert {k: v for k, v in saved.items() if k not in {"review_id", "recorded_at"}} == {
        k: v for k, v in example.items() if k not in {"review_id", "recorded_at"}
    }
    assert set(saved["provenance"]) == {
        "sample_clip_id", "source", "credit", "permission_basis",
        "reference_label_source", "handling_restrictions", "sample_type",
        "scope_confirmation", "workspace_approval",
    }
    excluded = {"location", "latitude", "longitude", "coordinates", "gps",
                "recording_location", "filename", "file_path"}
    assert excluded.isdisjoint(saved)
    assert excluded.isdisjoint(saved["provenance"])
    assert pattern.extra_metadata["label_review_records"][-1] == saved
    service.session.commit.assert_awaited_once()
