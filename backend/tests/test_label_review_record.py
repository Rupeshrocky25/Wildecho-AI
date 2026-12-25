import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from app.services.library_service import LibraryService


def test_provisional_sound_label_records_review_provenance():
    pattern = SimpleNamespace(
        pattern_id="pattern-test",
        name="Sound",
        status=None,
        extra_metadata={"identification_history": [{"action": "earlier"}]},
        representative_segment=None,
    )
    result = Mock()
    result.scalar_one_or_none.return_value = pattern
    session = SimpleNamespace(execute=AsyncMock(return_value=result), commit=AsyncMock())
    service = LibraryService.__new__(LibraryService)
    service.session = session

    asyncio.run(service.identify_pattern(
        pattern_id=1,
        label="Rain",
        verified_by=7,
        is_biological=False,
        sound_category="weather",
        notes="Descriptive label",
        identification_status="provisional",
    ))

    history = pattern.extra_metadata["identification_history"]
    assert history[0]["action"] == "earlier"
    assert history[-1]["human_label"] == "Rain"
    assert history[-1]["identification_status"] == "provisional"
    assert history[-1]["verified_by"] == 7
    assert history[-1]["timestamp"]
    assert history[-1]["notes"] == "Descriptive label"
    session.commit.assert_awaited_once()
