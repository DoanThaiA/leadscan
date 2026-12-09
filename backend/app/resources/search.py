"""Tìm tài liệu trong thư viện: theo từ (có dấu / không dấu, từ đồng nghĩa ngành) + xếp theo độ khớp + đoạn trích; không ra kết quả
thì tìm theo nghĩa (vector).

Khớp: mỗi từ của câu tìm phải có trong tài liệu (tiêu đề, mô tả, thẻ, diễn giả… hoặc trong một đoạn nội dung — kể cả phần khoá).
Gõ không dấu khớp mọi dấu ("dung" ra cả "đúng", "dùng"); gõ có dấu thì phải đúng dấu. Từ cuối câu khớp đầu từ (đang gõ dở).
Từ đồng nghĩa lấy từ bảng khái niệm của so khớp cơ hội (services/embedding.py): "thùng giấy" tìm ra cả tài liệu ghi "carton".
Điểm: khớp ở tiêu đề > thẻ / công ty / diễn giả > mô tả > tóm tắt > nội dung; khớp đúng chữ đã gõ hơn khớp từ đồng nghĩa.
Đoạn trích: chỉ lấy đoạn public (phần ai cũng xem). Chỉ khớp trong phần khoá → báo "khớp trong phần mở khoá", không trích chữ.
Theo nghĩa: chỉ khi tìm theo từ ra 0 kết quả; câu tìm nhúng qua Cohere có hạn mức riêng mỗi tháng (không ăn vào hạn mức so khớp cơ hội).
"""

import re
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass, field

from sqlalchemy import Float, bindparam, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import EmbeddingVector
from app.models_resources import CHUNK_SECTIONS, Resource, ResourceChunk
from app.resources.content import fold
from app.services import embedding as emb

MAX_WORDS = 8
MIN_SYNONYM_LEN = 3  # bỏ từ đồng nghĩa quá ngắn ("ai", "it", "pp") — khớp nhầm nhiều hơn khớp đúng
SYNONYM_FACTOR = 0.6
FIELD_WEIGHTS = (("title", 6.0), ("meta", 4.0), ("subtitle", 3.0), ("summary", 2.0))
CHUNK_WEIGHT = {True: 1.5, False: 1.0}  # đoạn public / đoạn trong phần khoá
TITLE_PHRASE_BONUS = 6.0
SECTION_RANK = {"lesson": 0, "takeaway": 1, "captions": 2, "slides": 2, "text": 2, "number": 3, "summary": 4, "caveat": 5}
SNIPPET_BEFORE, SNIPPET_AFTER = 10, 22  # số từ quanh chỗ khớp
SEMANTIC_LIMIT = 12
SEMANTIC_MIN = {"hash": 0.08, "cohere": 0.30}  # cosine tối thiểu để coi là "gần nghĩa"


def _synonyms() -> dict[str, tuple[str, ...]]:
    groups: dict[str, set[str]] = {}
    for term, concept in emb._REV.items():
        groups.setdefault(concept, {concept}).add(term)
    return {term: tuple(sorted(groups[concept])) for term, concept in emb._REV.items()}


SYNONYMS = _synonyms()


def lowered(text: str) -> str:
    """" chữ thường giữ dấu " — để kiểm từ gõ có dấu ("đúng" không khớp "dùng")."""
    return f" {' '.join(_WORD.findall(unicodedata.normalize('NFC', (text or '').lower())))} "


_WORD = re.compile(r"[^\W_]+")


@dataclass(frozen=True)
class Group:
    """1 ý trong câu tìm.

    typed     chữ đã gõ, bỏ dấu — khớp trọn từ; từ cuối câu khớp đầu từ (prefix) để gõ dở "đàm ph" vẫn ra
    exact     chữ đã gõ giữ dấu, chỉ có khi người tìm gõ có dấu → phải khớp đúng dấu (không dấu thì khớp mọi dấu)
    synonyms  từ đồng nghĩa (bỏ dấu, khớp trọn từ, điểm thấp hơn)
    """

    typed: str
    exact: str = ""
    prefix: bool = False
    synonyms: tuple[str, ...] = ()

    def _needle(self, word: str) -> str:
        return f" {word}" if self.prefix else f" {word} "

    def needles(self) -> list[str]:
        """Chuỗi khớp lỏng (bỏ dấu) cho bước lọc SQL."""
        return [self._needle(self.typed), *(f" {s} " for s in self.synonyms)]

    def weight(self, folded: str, lower: str) -> float:
        if self._needle(self.typed) in folded and (not self.exact or self._needle(self.exact) in lower):
            return 1.0
        return SYNONYM_FACTOR if any(f" {s} " in folded for s in self.synonyms) else 0.0

    def starts(self) -> list[tuple[str, bool]]:
        """(từ đầu, khớp đầu từ?) — để tìm chỗ bắt đầu đoạn trích."""
        return [(self.typed.split()[0], self.prefix), *((s.split()[0], False) for s in self.synonyms)]


def parse(q: str) -> list[Group]:
    orig = _WORD.findall(unicodedata.normalize("NFC", q.lower()))
    pairs = [(fold(w), w) for w in orig if fold(w)][:MAX_WORDS]
    words = [f for f, _ in pairs]
    out, i = [], 0
    while i < len(words):
        for n in (3, 2, 1):  # cụm dài trước: "thung giay" là 1 khái niệm, không phải "thung" + "giay"
            term = " ".join(words[i : i + n])
            if i + n <= len(words) and (term in SYNONYMS or n == 1):
                typed_exact = " ".join(w for _, w in pairs[i : i + n])
                out.append(Group(
                    term, exact=typed_exact if typed_exact != term else "", prefix=n == 1 and i + 1 == len(words) and term not in SYNONYMS,
                    synonyms=tuple(s for s in SYNONYMS.get(term, ()) if s != term and len(s) >= MIN_SYNONYM_LEN),
                ))
                i += n
                break
    return out


def _cond(col, g: Group):
    return or_(*(col.contains(n, autoescape=True) for n in g.needles()))


def where(groups: list[Group]) -> list:
    """Bước lọc SQL (lỏng, bỏ dấu): mỗi ý phải có ở mức tài liệu hoặc trong 1 đoạn nội dung. rank() kiểm lại đúng dấu."""
    return [
        or_(_cond(Resource.search_text, g), Resource.id.in_(select(ResourceChunk.resource_id).where(_cond(ResourceChunk.folded, g))))
        for g in groups
    ]


@dataclass
class Hit:
    resource: Resource
    score: float = 0.0
    chunks: list[tuple[ResourceChunk, list[float]]] = field(default_factory=list)  # đoạn khớp + điểm từng ý


def rank(db: Session, rows: list[Resource], groups: list[Group]) -> list[Hit]:
    """Kiểm khớp đúng dấu + chấm điểm (thư viện vài trăm tài liệu → chấm trong Python, không cần chỉ mục toàn văn).
    Tài liệu thiếu 1 ý (vd gõ "đúng" mà chỉ có "dùng") bị loại."""
    ids = [r.id for r in rows]
    chunks: dict[int, list[ResourceChunk]] = {}
    any_group = or_(*(_cond(ResourceChunk.folded, g) for g in groups))
    for c in db.scalars(select(ResourceChunk).where(ResourceChunk.resource_id.in_(ids), any_group).order_by(ResourceChunk.ord)):
        chunks.setdefault(c.resource_id, []).append(c)
    phrase = " ".join(g.typed for g in groups)
    hits = []
    for r in rows:
        meta = " ".join([r.company_name, *(t.name for t in r.tags), *(p.person.name for p in r.people)])
        fields = {f: (f" {fold(t)} ", lowered(t)) for f, t in (("title", r.title), ("subtitle", r.subtitle), ("summary", r.summary), ("meta", meta))}
        mine = [(c, [g.weight(c.folded, lowered(c.text)) for g in groups]) for c in chunks.get(r.id, [])]
        mine = [(c, ws) for c, ws in mine if any(ws)]
        best = [
            max(max(w * g.weight(*fields[f]) for f, w in FIELD_WEIGHTS), max((CHUNK_WEIGHT[c.public] * ws[k] for c, ws in mine), default=0.0))
            for k, g in enumerate(groups)
        ]
        if not all(best):
            continue
        bonus = TITLE_PHRASE_BONUS if len(groups) > 1 and f" {phrase}" in fields["title"][0] else 0.0
        hits.append(Hit(r, sum(best) + bonus + (0.5 if r.is_featured else 0.0), mine))
    hits.sort(key=lambda h: (-h.score, -_ts(h.resource), -h.resource.id))
    return hits


def _ts(r: Resource) -> float:
    return r.published_at.timestamp() if r.published_at else 0.0


def by_newest(hits: list[Hit]) -> list[Hit]:
    return sorted(hits, key=lambda h: (-_ts(h.resource), -h.resource.id))


def _excerpt(text: str, groups: list[Group]) -> str:
    words = " · ".join(line.strip() for line in text.splitlines() if line.strip()).split()  # giữ ranh giới tiêu đề / giải thích / các bước
    starts = [s for g in groups for s in g.starts()]
    at = next((i for i, w in enumerate(words) if (fw := fold(w)) and any(fw == t or (p and fw.startswith(t)) for t, p in starts)), 0)
    start, end = max(0, at - SNIPPET_BEFORE), min(len(words), at + SNIPPET_AFTER)
    return ("… " if start else "") + " ".join(words[start:end]) + (" …" if end < len(words) else "")


def snippet(hit: Hit, groups: list[Group]) -> dict | None:
    """Đoạn trích chỗ khớp tốt nhất. Chỉ trích đoạn public; chỉ khớp trong phần khoá → {locked: True} không kèm chữ."""
    if not hit.chunks:
        return None

    def key(item: tuple[ResourceChunk, list[float]]):
        c, ws = item
        return (-sum(1 for w in ws if w), -sum(ws), SECTION_RANK.get(c.section, 9), c.ord)

    public = sorted((x for x in hit.chunks if x[0].public), key=key)
    if not public:
        best = min(hit.chunks, key=key)[0]
        return {"locked": True, "section": best.section, "label": CHUNK_SECTIONS[best.section]}
    c = public[0][0]
    label = CHUNK_SECTIONS[c.section] + (f" {c.ref + 1}" if c.section == "lesson" and c.ref is not None else "")
    return {"locked": False, "section": c.section, "label": label, "text": _excerpt(c.text, groups), "at": c.at, "slide": c.slide}


# ------------------------------------------------------------------ theo nghĩa (khi theo từ không ra)

_QUERY_CACHE: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
QUERY_CACHE_SIZE = 500


def _query_vector(q: str) -> tuple[list[float], str] | None:
    from app.services import usage

    cfg = get_settings()
    model = emb.current_model(cfg)
    key = (model, " ".join(fold(q).split()))
    if key in _QUERY_CACHE:
        _QUERY_CACHE.move_to_end(key)
        return _QUERY_CACHE[key], model
    if cfg.cohere_api_key and not usage.reserve_call("cohere-resource-search", cfg.resource_semantic_monthly):
        return None  # hết hạn mức tìm theo nghĩa của tháng → chỉ tìm theo từ
    try:
        [vec], model = emb.embed_queries(cfg, [q])
    except emb.EmbeddingError:
        return None
    _QUERY_CACHE[key] = vec
    if len(_QUERY_CACHE) > QUERY_CACHE_SIZE:
        _QUERY_CACHE.popitem(last=False)
    return vec, model


def nearest(db: Session, vec: list[float], model: str, scope: list, limit: int) -> list[tuple[float, int]]:
    """[(cosine, id)] các tài liệu có vector cùng mô hình gần nhất với vec, trong phạm vi scope."""
    scope = [*scope, Resource.embedding_model == model, Resource.embedding.is_not(None)]
    if db.get_bind().dialect.name == "postgresql":  # pgvector: <=> là khoảng cách cosine (1 - cosine)
        dist = Resource.embedding.op("<=>", return_type=Float)(bindparam("qv", vec, type_=EmbeddingVector(emb.EMBED_DIM)))
        return [(1 - float(d), rid) for rid, d in db.execute(select(Resource.id, dist).where(*scope).order_by(dist).limit(limit))]
    rows = db.execute(select(Resource.id, Resource.embedding).where(*scope)).all()  # SQLite (test): vector JSON → tính trong Python
    return sorted(((emb.cosine(vec, v), rid) for rid, v in rows), reverse=True)[:limit]


def semantic(db: Session, q: str, scope: list) -> list[Resource]:
    """Tài liệu gần nghĩa nhất với câu tìm, trong phạm vi bộ lọc đang chọn."""
    if len(fold(q)) < 4:
        return []
    got = _query_vector(q)
    if not got:
        return []
    vec, model = got
    floor = SEMANTIC_MIN["hash" if model == emb.HASH_MODEL else "cohere"]
    best = nearest(db, vec, model, scope, SEMANTIC_LIMIT)
    ids = [rid for cos, rid in best if cos >= floor]
    by_id = {r.id: r for r in db.scalars(select(Resource).where(Resource.id.in_(ids)))}
    return [by_id[i] for i in ids if i in by_id]
