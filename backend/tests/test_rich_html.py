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


# ---------------------------------------------------------------- bài viết (article=True)


def test_bai_viet_giu_muc_luc_anh_chu_thich_va_video():
    html = (
        "<h2>Mục một</h2><p>Đoạn</p><h3>Nhỏ</h3>"
        '<figure><img src="/api/articles/covers/a.webp" alt="Ảnh"><figcaption>Chú thích <strong>đậm</strong></figcaption></figure>'
        '<figure><iframe src="https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ" title="Video"></iframe><figcaption>Video</figcaption></figure>'
        '<figure><video src="https://cdn.example.com/a.mp4"></video></figure>'
    )
    out = clean_html(html, article=True)
    assert out.startswith("<h2>Mục một</h2><p>Đoạn</p><h3>Nhỏ</h3>")
    assert '<figure><img src="/api/articles/covers/a.webp" alt="Ảnh"><figcaption>Chú thích <strong>đậm</strong></figcaption></figure>' in out
    assert '<iframe src="https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ" title="Video" loading="lazy" allowfullscreen' in out
    assert '<video src="https://cdn.example.com/a.mp4" controls preload="metadata" playsinline></video>' in out


def test_bai_viet_doi_tieu_de_tu_word():
    assert clean_html("<h1>A</h1><h4>B</h4><h6>C</h6>", article=True) == "<h2>A</h2><h3>B</h3><h3>C</h3>"


@pytest.mark.parametrize(
    "bad",
    [
        '<iframe src="https://evil.example/embed/x"></iframe>',
        '<iframe src="javascript:alert(1)"></iframe>',
        '<iframe src="https://www.youtube-nocookie.com/embed/abcdef" onload="alert(1)"></iframe>',
        '<iframe srcdoc="<script>alert(1)</script>"></iframe>',
        '<video src="javascript:alert(1).mp4"></video>',
        '<video src="https://x.example/a.mp4" onplay="alert(1)"><source src="//evil"></video>',
    ],
)
def test_bai_viet_chan_video_la(bad):
    out = clean_html(bad, article=True)
    for s in ("evil", "javascript:", "onload", "onplay", "srcdoc", "script"):
        assert s not in out, out


def test_su_kien_van_chan_iframe_va_h2():
    assert clean_html('<h2>A</h2><iframe src="https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"></iframe>') == "<h3>A</h3>"


def test_figure_rong_va_chu_thich_lac():
    assert clean_html("<figure><figcaption> </figcaption></figure><p>x</p>", article=True) == "<p>x</p>"
    assert clean_html("<figcaption>lạc</figcaption>", article=True) == "<p>lạc</p>"


def test_anh_trong_bai_cho_thu_vien_dao_tao():
    from app.services.rich_html import html_images

    html = clean_html('<figure><img src="/a.webp" alt="alt A"><figcaption>Chú thích A</figcaption></figure><p><img src="https://x.vn/b.webp" alt="B"></p><figure><img src="/c.webp" alt="alt C"></figure>', article=True)
    assert html_images(html) == [("/a.webp", "Chú thích A"), ("https://x.vn/b.webp", "B"), ("/c.webp", "alt C")]
