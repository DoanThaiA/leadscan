"""Lọc HTML nội dung trang sự kiện (trình soạn thảo kiểu WordPress)."""

import pytest

from app.services.rich_html import clean_html, clean_rich


def test_giu_dinh_dang_co_ban():
    html = '<h3>Tiêu đề</h3><p>Đoạn <strong>đậm</strong> <em>nghiêng</em> <u>gạch</u></p><ul><li>Một</li><li>Hai</li></ul><ol><li>Ba</li></ol>'
    assert clean_html(html) == html


def test_doi_the_tu_word_google_docs():
    out = clean_html('<div><b>Đậm</b> <i>nghiêng</i></div><h1>To</h1><h6>Nhỏ</h6><span style="color:red">chữ</span>')
    assert out == "<p><strong>Đậm</strong> <em>nghiêng</em></p><h3>To</h3><h4>Nhỏ</h4>chữ"


@pytest.mark.parametrize(
    "bad",
    [
        "<script>alert(1)</script>",
        '<img src="x" onerror="alert(1)">',
        '<img src="javascript:alert(1)">',
        '<a href="javascript:alert(1)">bấm</a>',
        '<p onclick="alert(1)" style="x">chữ</p>',
        '<iframe src="https://evil.example"></iframe>',
        '<svg><script>alert(1)</script></svg>',
        '<img src="//evil.example/x.png">',
        "<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>",
    ],
)
def test_chan_chen_ma(bad):
    out = clean_html(bad)
    assert "script>" not in out.replace("&lt;script&gt;", "").replace("&lt;/script&gt;", "")
    for s in ("onerror", "onclick", "javascript:", "style=", "iframe", "//evil"):
        assert s not in out, out


def test_anh_va_link_an_toan_duoc_giu():
    out = clean_html('<p><a href="https://leadscan.net">LeadScan</a> <a href="/su-kien">sự kiện</a></p><img src="/api/jobs/covers/a.webp" alt="Ảnh &quot;1&quot;">')
    assert '<a href="https://leadscan.net" target="_blank" rel="noopener noreferrer nofollow">LeadScan</a>' in out
    assert '<a href="/su-kien">sự kiện</a>' in out
    assert '<img src="/api/jobs/covers/a.webp" alt="Ảnh &quot;1&quot;">' in out


def test_link_khong_an_toan_chi_giu_chu():
    assert clean_html('<p><a href="data:text/html,x">bấm</a></p>') == "<p>bấm</p>"


def test_the_chua_dong_va_rong():
    assert clean_html("<p>Mở <strong>đậm") == "<p>Mở <strong>đậm</strong></p>"
    assert clean_html("<p><br></p><p> </p>") == ""
    assert clean_html('<p><img src="/a.webp" alt=""></p>') == '<p><img src="/a.webp" alt=""></p>'


def test_noi_dung_cu_dinh_dang_nhe_giu_nguyen():
    assert clean_rich("## Tiêu đề\r\n- ý <b>") == "## Tiêu đề\n- ý <b>"
