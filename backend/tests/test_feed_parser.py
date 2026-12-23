from app.api.routes.workflow import _feed_entries


def test_feed_parser_reads_rss_entries_and_plain_text_links():
    document = b"""<?xml version='1.0'?>
    <rss version='2.0'><channel><item><title>Sample topic</title>
    <link>https://example.test/story</link><description>A sourced summary.</description>
    </item></channel></rss>"""

    assert _feed_entries(document, 10) == [{
        "title": "Sample topic",
        "link": "https://example.test/story",
        "summary": "A sourced summary.",
    }]


def test_feed_parser_reads_namespaced_atom_entries_and_alternate_links():
    document = b"""<?xml version='1.0'?>
    <feed xmlns='http://www.w3.org/2005/Atom'><entry><title>Atom topic</title>
    <link rel='self' href='https://example.test/feed'/>
    <link rel='alternate' href='https://example.test/atom-story'/>
    <summary>Atom description</summary></entry></feed>"""

    assert _feed_entries(document, 10) == [{
        "title": "Atom topic",
        "link": "https://example.test/atom-story",
        "summary": "Atom description",
    }]


def test_feed_parser_obeys_limit():
    document = b"<rss><channel><item><title>A</title><link>https://a.test</link></item>" \
        b"<item><title>B</title><link>https://b.test</link></item></channel></rss>"

    assert len(_feed_entries(document, 1)) == 1
