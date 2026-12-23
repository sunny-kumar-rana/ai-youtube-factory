from app.services.commons_media import _commercially_reusable_license, _file_record


def test_commons_import_licence_allowlist_is_commercial_and_adaptation_safe():
    assert _commercially_reusable_license("Public domain")
    assert _commercially_reusable_license("CC0 1.0")
    assert _commercially_reusable_license("CC BY 4.0")
    assert not _commercially_reusable_license("CC BY-SA 4.0")
    assert not _commercially_reusable_license("CC BY-NC 4.0")
    assert not _commercially_reusable_license("CC BY-ND 4.0")
    assert not _commercially_reusable_license("")


def test_commons_record_carries_attribution_and_stays_human_review_only():
    record = _file_record({
        "title": "File:Public example.jpg",
        "imageinfo": [{
            "mime": "image/jpeg",
            "url": "https://upload.wikimedia.org/example.jpg",
            "thumburl": "https://upload.wikimedia.org/thumb.jpg",
            "extmetadata": {
                "LicenseShortName": {"value": "CC BY 4.0"},
                "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                "Artist": {"value": "Example Author"},
            },
        }],
    })
    assert record["auto_import_allowed"] is True
    assert record["license_review_required"] is True
    assert record["attribution"] == "Example Author"
    assert record["media_type"] == "image"


def test_commons_record_rejects_nonmedia_and_svg():
    assert _file_record({"title": "File:Text.txt", "imageinfo": [{"mime": "text/plain"}]}) is None
    assert _file_record({"title": "File:Diagram.svg", "imageinfo": [{"mime": "image/svg+xml"}]}) is None
