from cleaner import build_document, html_to_markdown


def test_keeps_headings_code_blocks_and_relative_links():
    html = (
        '<h2 id="x">Install</h2>'
        "<pre><code>curl -s https://example.com | sh</code></pre>"
        '<p>See <a href="/hc/en-us/articles/1-Other">the other guide</a> '
        'or <a href="#Install">this section</a>.</p>'
    )
    markdown = html_to_markdown(html)

    assert "## Install" in markdown
    assert "```\ncurl -s https://example.com | sh\n```" in markdown
    assert "[the other guide](/hc/en-us/articles/1-Other)" in markdown
    assert "[this section](#Install)" in markdown


def test_drops_table_of_contents_but_keeps_real_lists():
    html = (
        '<ul><li><a href="#a">A</a></li><li><a href="#b">B</a></li></ul>'
        '<ul><li>Open the app</li><li>Read <a href="#a">A</a> first</li></ul>'
    )
    markdown = html_to_markdown(html)

    assert "[B](#b)" not in markdown
    assert "- Open the app" in markdown
    assert "- Read [A](#a) first" in markdown


def test_strips_inline_styling_and_scripts():
    html = '<p><span style="color:red">Hello</span></p><script>track()</script>'

    assert html_to_markdown(html) == "Hello"


def test_embed_becomes_link():
    html = '<iframe src="https://www.youtube.com/embed/abc"></iframe>'

    assert html_to_markdown(html) == "[Embedded video](https://www.youtube.com/embed/abc)"


def test_one_column_table_becomes_blockquote_and_data_table_stays():
    callout = "<table><tr><td><strong>NOTE</strong></td></tr><tr><td>Careful.</td></tr></table>"
    data = "<table><tr><th>Plan</th><th>Limit</th></tr><tr><td>Pro</td><td>5</td></tr></table>"

    assert html_to_markdown(callout) == "> **NOTE**\n>\n> Careful."
    assert "| Plan | Limit |" in html_to_markdown(data)


def test_textless_heading_and_split_bold_are_repaired():
    html = '<h2></h2><h3><img src="a.png" alt="shot"></h3><p><strong>Fold</strong><strong>er</strong></p>'
    markdown = html_to_markdown(html)

    assert "#" not in markdown
    assert "![shot](a.png)" in markdown
    assert "**Folder**" in markdown


def test_document_starts_with_title_and_citable_url():
    document = build_document(" Add YouTube ", "https://s.example/hc/1-Add", "<p>Body</p>")

    assert document == "# Add YouTube\n\nArticle URL: https://s.example/hc/1-Add\n\nBody\n"
