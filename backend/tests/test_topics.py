import asyncio
from datetime import UTC, datetime

from app.models.research_source import ResearchSource
from app.services.discovery import (
    FeedEntry,
    RSSDiscoveryProvider,
    infer_category,
    is_documentary_candidate,
    parse_feed,
)
from app.services.topic_scoring import CRITERIA, score_topic


def create_topic(client, title="The Hidden Systems Beneath a Global City"):
    response = client.post(
        "/api/v1/topics",
        json={
            "title": title,
            "category": "hidden_systems_infrastructure",
            "summary": "A documented infrastructure story with international context.",
            "source_url": "https://example.com/topic",
            "source_publisher": "Example Archive",
            "source_provider": "manual",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_topic_score_is_normalized_and_explained():
    result = score_topic(
        title="Why the Hidden Tunnel Network Still Matters",
        summary="A global infrastructure story with archival evidence.",
        category="hidden_systems_infrastructure",
        source_url="https://example.com/source",
        source_publisher="Public Archive",
    )

    assert set(result.values) == set(CRITERIA)
    assert all(0 <= value <= 1 for value in result.values.values())
    assert 0 <= result.final_score <= 1
    assert set(result.rationale) == set(CRITERIA)
    assert "not verified YouTube competition analytics" in result.rationale["competition_saturation"]


def test_parse_rss_and_atom_entries():
    payload = b"""
    <rss><channel><item><title>RSS discovery</title>
    <link>https://example.com/rss</link><description>&lt;b&gt;Summary&lt;/b&gt;</description>
    <pubDate>Mon, 21 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>
    """
    entries = parse_feed(payload)

    assert entries[0].title == "RSS discovery"
    assert entries[0].summary == "Summary"
    assert entries[0].published_at == datetime(2026, 12, 21, 12, tzinfo=UTC)


def test_discovery_filters_feed_housekeeping_and_prioritizes_subject_category():
    assert not is_documentary_candidate("Volume 13 - Issue 3")
    assert not is_documentary_candidate("Biotech, Spacesuits, and Dragon Preps Wrap Up Workweek")
    assert not is_documentary_candidate("Our 10 Favorite DIY Hands On Projects, 2026 Edition")
    assert is_documentary_candidate("Why Tonga Is Betting on Underwater Volcano Power")
    assert infer_category("NASA's Ascent Spacecraft Completes Initial Thruster Tests", "A history of the mission") == (
        "science_technology_mysteries"
    )
    assert infer_category("The Inventor of the Erector Set Believed Toys Were Transformative", None) == (
        "unusual_inventions_engineering"
    )


def test_discovery_provider_reports_provider_failures(monkeypatch):
    def fail_fetch(_url, _timeout):
        raise OSError("feed unavailable")

    monkeypatch.setattr("app.services.discovery._fetch_feed", fail_fetch)
    result = asyncio.run(
        RSSDiscoveryProvider(retries=1).discover(
            ["https://example.com/unavailable.xml"], limit=10
        )
    )

    assert result.candidates == []
    assert "feed unavailable" in result.failures[0]


def test_topic_api_deduplicates_and_supports_editorial_status(client):
    topic = create_topic(client)

    duplicate = client.post(
        "/api/v1/topics",
        json={
            "title": topic["title"].upper(),
            "category": topic["category"],
        },
    )
    assert duplicate.status_code == 409

    score = client.post(f"/api/v1/topics/{topic['id']}/score")
    assert score.status_code == 200
    assert score.json()["final_score"] > 0

    shortlisted = client.post(f"/api/v1/topics/{topic['id']}/shortlist")
    assert shortlisted.status_code == 200
    assert shortlisted.json()["status"] == "shortlisted"

    approved = client.post(f"/api/v1/topics/{topic['id']}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"


def test_topic_research_persists_sources_and_dossier(client, db, monkeypatch):
    topic = create_topic(client, "The Hidden Tunnel Network")
    assert client.post(f"/api/v1/topics/{topic['id']}/shortlist").status_code == 200

    def fake_fetch(_url, _timeout):
        return [
            FeedEntry(
                title="The Hidden Tunnel Network explained",
                url="https://example.com/tunnel-source",
                summary="A source-reported account of the tunnel network.",
                publisher="Public Archive",
                author="Research Desk",
                published_at=datetime(2026, 12, 21, tzinfo=UTC),
            )
        ]

    monkeypatch.setattr("app.services.research._fetch_feed", fake_fetch)
    response = client.post(
        f"/api/v1/topics/{topic['id']}/research",
        json={"feeds": ["https://example.com/feed.xml"]},
    )

    assert response.status_code == 200
    assert response.json()["source_count"] == 1
    assert response.json()["dossier"]["bibliography"][0]["url"] == (
        "https://example.com/tunnel-source"
    )

    sources = client.get(f"/api/v1/topics/{topic['id']}/sources")
    assert sources.status_code == 200
    assert sources.json()[0]["source_type"] == "secondary"
    assert sources.json()[0]["retrieved_at"] is not None


def test_claim_verification_requires_sources_for_supported_claim(client, db):
    topic = create_topic(client, "A documented infrastructure mystery")
    topic_id = topic["id"]
    source = ResearchSource(
        topic_id=topic_id,
        title="Primary record",
        url="https://example.com/primary-record",
        publisher="Archive",
        source_type="primary",
        retrieved_at=datetime.now(UTC),
    )
    db.add(source)
    db.commit()
    db.refresh(source)

    response = client.post(
        f"/api/v1/topics/{topic_id}/claims",
        json={
            "claim_text": "The infrastructure was built in the twentieth century.",
            "status": "supported",
            "source_ids": [str(source.id)],
            "verification_notes": "Reviewed against the linked record.",
        },
    )
    assert response.status_code == 201
    assert response.json()["source_count"] == 1
    assert response.json()["single_source_warning"] is not None

    missing_sources = client.post(
        f"/api/v1/topics/{topic_id}/claims",
        json={
            "claim_text": "This claim has no evidence.",
            "status": "supported",
        },
    )
    assert missing_sources.status_code == 422
