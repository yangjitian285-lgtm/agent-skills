"""Anonymous paper search with conservative author and open-access evidence.

Only the Python standard library is required. API responses are evidence, not
authority: incomplete abstracts, author initials and access status stay explicit.
"""
from __future__ import annotations

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import html
from html.parser import HTMLParser
import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


CROSSREF_URL = "https://api.crossref.org/works"
SEMANTIC_SCHOLAR_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
ARXIV_URL = "https://export.arxiv.org/api/query"
EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
_HOST_LOCKS = {host: threading.Lock() for host in ("api.crossref.org", "api.semanticscholar.org", "export.arxiv.org", "www.ebi.ac.uk")}
_LAST_REQUESTS = {}
_INTERVALS = {"api.crossref.org": 1.0, "export.arxiv.org": 3.05, "api.semanticscholar.org": 1.0, "www.ebi.ac.uk": 1.0}
_CONTEXT = threading.local()
_USER_AGENT = "PaperStudyDesk/2.0 (anonymous educational metadata search)"

GLOSSARY = {
    "合金": "alloy",
    "母相再構築": "parent phase reconstruction", "旧オーステナイト再構築": "prior austenite reconstruction",
    "粒界ピン止め": "grain boundary pinning", "ピン止め": "pinning", "偏析": "segregation",
    "局所ひずみ": "localized strain", "気孔": "porosity", "転位密度": "dislocation density",
    "結晶方位差": "misorientation", "方位差": "misorientation", "小角粒界": "low angle boundary",
    "大角粒界": "high angle boundary", "三次元組織解析": "three dimensional microstructure analysis",
    "三次元観察": "three dimensional observation", "三次元": "three dimensional",
    "パケット": "packet", "サブブロック": "sub block", "ブロック": "block", "ラス": "lath",
    "核生成": "nucleation", "回復": "recovery", "集合組織": "texture", "晶癖面": "habit plane",
    "熱電材料": "thermoelectric materials", "焼結": "sintering", "薄膜": "thin film",
    "単結晶": "single crystal", "多結晶": "polycrystal", "ナノ粒子": "nanoparticles",
    "高温レーザー顕微鏡": "high temperature confocal laser scanning microscopy",
    "日本刀": "Japanese sword", "たたら製鉄": "tatara steel", "ガンマプライム": "gamma prime",
    "γ′相": "gamma prime phase", "γ'相": "gamma prime phase", "γ相": "gamma phase",
    "ニッケル基超合金": "nickel-based superalloy", "Ni基超合金": "nickel-based superalloy",
    "ニッケル基合金": "nickel-based alloy", "Ni基合金": "nickel-based alloy",
    "ラスマルテンサイト": "lath martensite", "旧オーステナイト": "prior austenite",
    "残留オーステナイト": "retained austenite", "オーステナイト": "austenite",
    "マルテンサイト": "martensite", "フェライト": "ferrite", "ベイナイト": "bainite",
    "パーライト": "pearlite", "再結晶": "recrystallization", "動的再結晶": "dynamic recrystallization",
    "静的再結晶": "static recrystallization", "結晶方位関係": "crystallographic orientation relationship",
    "結晶方位": "crystal orientation", "方位関係": "orientation relationship",
    "電子後方散乱回折": "electron backscatter diffraction", "EBSD": "EBSD",
    "バリアント選択": "variant selection", "バリアント": "variant", "炭化物": "carbide",
    "粒成長": "grain growth", "結晶粒微細化": "grain refinement", "結晶粒": "grain",
    "粒界": "grain boundary", "粒内": "intragranular", "その場観察": "in situ observation",
    "積層造形": "additive manufacturing", "金属積層造形": "metal additive manufacturing",
    "選択的レーザー溶融": "selective laser melting", "レーザー粉末床溶融": "laser powder bed fusion",
    "熱処理": "heat treatment", "焼入れ": "quenching", "焼戻し": "tempering",
    "焼なまし": "annealing", "焼鈍": "annealing", "塑性変形": "plastic deformation",
    "加工硬化": "work hardening", "冷間圧延": "cold rolling", "熱間圧延": "hot rolling",
    "圧延": "rolling", "引張": "tensile", "疲労": "fatigue", "クリープ": "creep",
    "破壊靭性": "fracture toughness", "破壊": "fracture", "延性": "ductility",
    "転位": "dislocation", "双晶": "twin", "析出物": "precipitate", "析出": "precipitation",
    "相変態": "phase transformation", "組織形成": "microstructure evolution",
    "微細組織": "microstructure", "組織": "microstructure", "構造材料": "structural materials",
    "ステンレス鋼": "stainless steel", "低炭素鋼": "low carbon steel", "高炭素鋼": "high carbon steel",
    "鉄鋼": "steel", "鋼": "steel", "チタン合金": "titanium alloy", "アルミニウム合金": "aluminum alloy",
    "超合金": "superalloy", "溶接": "welding", "凝固": "solidification", "拡散": "diffusion",
    "計算機シミュレーション": "computer simulation", "分子動力学": "molecular dynamics",
    "機械学習": "machine learning", "深層学習": "deep learning", "画像解析": "image analysis",
    "高エントロピー合金": "high entropy alloy", "中エントロピー合金": "medium entropy alloy",
    "人工知能": "artificial intelligence", "大規模言語モデル": "large language model",
    "自然言語処理": "natural language processing", "情報検索": "information retrieval",
    "コンピュータビジョン": "computer vision", "量子コンピュータ": "quantum computer",
    "量子計算": "quantum computing", "暗号": "cryptography", "ロボット": "robot",
    "認知心理学": "cognitive psychology", "心理学": "psychology", "睡眠": "sleep",
    "記憶": "memory", "注意欠如多動症": "attention deficit hyperactivity disorder",
    "経済学": "economics", "行動経済学": "behavioral economics", "金融": "finance",
    "教育": "education", "言語学": "linguistics", "社会学": "sociology",
    "生物学": "biology", "医学": "medicine", "糖尿病": "diabetes", "がん": "cancer", "癌": "cancer",
    "免疫": "immunity", "タンパク質": "protein", "蛋白質": "protein", "遺伝子": "gene",
    "気候変動": "climate change", "再生可能エネルギー": "renewable energy",
    "太陽電池": "solar cell", "リチウムイオン電池": "lithium ion battery", "電池": "battery",
    "炭素中立": "carbon neutrality", "生物多様性": "biodiversity", "天文学": "astronomy",
    "ブラックホール": "black hole", "磁性材料": "magnetic materials", "磁性": "magnetism",
}
_JP = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]+")
_STOPWORDS = set("a an and are as at be by for from in into is it of on or the to with study studies effect effects analysis investigation research paper papers using via journal based method methods new role observation observations relationship relationships".split())
_SPELLING_VARIANTS = {
    "recrystallisation": "recrystallization", "recrystallisations": "recrystallization",
    "characterisation": "characterization", "characterisations": "characterization",
    "aluminium": "aluminum", "behaviour": "behavior", "behaviours": "behavior",
    "superalloys": "superalloy", "alloys": "alloy", "carbides": "carbide",
    "grains": "grain", "boundaries": "boundary", "orientations": "orientation",
    "variants": "variant", "crystals": "crystal", "dislocations": "dislocation",
    "precipitates": "precipitate", "twins": "twin", "microstructures": "microstructure",
    "transformations": "transformation", "steels": "steel", "nanoparticles": "nanoparticle",
}
_AUTHOR_ALIASES = {}


class _TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        if tag in ("p", "br", "div", "li", "jats:p", "jats:title"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.hidden:
            self.hidden -= 1
        if tag in ("p", "div", "li", "jats:p", "jats:title"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean_text(value):
    """Strip publisher markup without inventing a missing abstract."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = " ".join(str(v) for v in value if v is not None)
    parser = _TextParser()
    try:
        parser.feed(str(value))
        parser.close()
        value = "".join(parser.parts)
    except Exception:
        value = re.sub(r"<[^>]*>", " ", str(value))
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def normalize_doi(value):
    if not value:
        return ""
    value = urllib.parse.unquote(clean_text(value)).strip().lower()
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", "", value)
    return value.strip().rstrip(".,;")


def _normal(value):
    words = re.sub(r"[^\w]+", " ", unicodedata.normalize("NFKC", clean_text(value)).casefold()).strip().split()
    return " ".join(_SPELLING_VARIANTS.get(word, word) for word in words)


def expand_query(query):
    """Expand a small, explicit glossary; never guess unknown Japanese terms."""
    original = unicodedata.normalize("NFKC", str(query or "")).strip()
    translations = []
    pattern = re.compile("|".join(re.escape(k) for k in sorted(GLOSSARY, key=len, reverse=True)))
    # Preserve an entire unknown compound; translating a familiar suffix could
    # otherwise give a misleading impression that we understood the full term.
    covered = set()
    for match in pattern.finditer(original):
        covered.update(range(match.start(), match.end()))
    protected = []
    for match in _JP.finditer(original):
        if any(index not in covered for index in range(match.start(), match.end())):
            protected.append(match.group(0))
    working = original
    for index, block in enumerate(dict.fromkeys(protected)):
        working = working.replace(block, f"ZZUNTRANSLATED{index}ZZ")

    def replace(match):
        source = match.group(0)
        target = GLOSSARY[source]
        if source != target and not any(t["ja"] == source for t in translations):
            translations.append({"ja": source, "en": target})
        return " " + target + " "

    expanded = re.sub(r"\s+", " ", pattern.sub(replace, working)).strip()
    for index, block in enumerate(dict.fromkeys(protected)):
        expanded = expanded.replace(f"ZZUNTRANSLATED{index}ZZ", block)
    unknown = list(dict.fromkeys(_JP.findall(expanded)))
    phrases = [t["en"] for t in translations if not _JP.search(t["en"])]
    # Phrase evidence is useful for English queries too.
    lower_query = _normal(expanded)
    for phrase in dict.fromkeys(GLOSSARY.values()):
        if len(_normal(phrase).split()) > 1 and _normal(phrase) in lower_query:
            phrases.append(phrase)
    tokens = [t for t in lower_query.split() if t not in _STOPWORDS]
    # Unknown Japanese and short field names (AI, C, R) remain searchable. The
    # public API's candidates are retained even if local word evidence is absent.
    if not tokens and lower_query:
        tokens = lower_query.split()
    return {"query": expanded, "translations": translations, "terms": list(dict.fromkeys(phrases + tokens)), "unknown_japanese": unknown}


def _author_spec(author):
    key = _normal(author)
    if key in _AUTHOR_ALIASES:
        return _AUTHOR_ALIASES[key]
    parts = key.split()
    if not parts:
        return None
    return (parts[-1], tuple(parts[:-1]), clean_text(author))


def _author_match(names, author):
    spec = _author_spec(author)
    if spec is None:
        return "not_requested"
    family, given, _ = spec
    uncertain = False
    for name in names or []:
        tokens = _normal(name).split()
        if family not in tokens:
            continue
        other = [t for t in tokens if t != family]
        if not given:
            return "confirmed" if other else "uncertain"
        if all(g in other for g in given):
            return "confirmed"
        # Initials may match, but a contradictory full given name must not.
        expected_initials = [g[0] for g in given]
        if not other:
            uncertain = True
        elif all(len(t) == 1 for t in other) and all(t in expected_initials for t in other):
            uncertain = True
        elif all(t in given or (len(t) == 1 and t in expected_initials) for t in other):
            uncertain = True
    return "uncertain" if uncertain else "no_match"


def _first(value):
    return value[0] if isinstance(value, list) and value else (value if isinstance(value, str) else "")


def _year(item):
    for field in ("published-print", "issued", "published-online", "published"):
        try:
            year = item[field]["date-parts"][0][0]
            return int(year)
        except (KeyError, TypeError, IndexError, ValueError):
            pass
    return None


def _oa_from_crossref(item):
    now = dt.datetime.now(dt.timezone.utc)
    for license_item in item.get("license") or []:
        if not isinstance(license_item, dict):
            continue
        license_url = str(license_item.get("URL") or "")
        parsed = urllib.parse.urlparse(license_url)
        cc = parsed.hostname in ("creativecommons.org", "www.creativecommons.org") and (parsed.path.startswith("/licenses/") or parsed.path.startswith("/publicdomain/"))
        version = str(license_item.get("content-version") or "").casefold().replace("_", " ").replace("-", " ")
        if not cc or version not in ("vor", "version of record"):
            continue
        start = license_item.get("start") or {}
        try:
            if start.get("date-time"):
                date = dt.datetime.fromisoformat(str(start["date-time"]).replace("Z", "+00:00"))
                if date.tzinfo is None:
                    date = date.replace(tzinfo=dt.timezone.utc)
                if date > now:
                    continue
            elif start.get("timestamp") and float(start["timestamp"]) / 1000 > now.timestamp():
                continue
            elif start.get("date-parts"):
                parts = start["date-parts"][0]
                date = dt.date(int(parts[0]), int(parts[1]) if len(parts) > 1 else 1, int(parts[2]) if len(parts) > 2 else 1)
                if date > now.date():
                    continue
        except (TypeError, ValueError):
            continue
        url = item.get("URL") or ("https://doi.org/" + normalize_doi(item.get("DOI")) if item.get("DOI") else "")
        for link in item.get("link") or []:
            if isinstance(link, dict) and str(link.get("content-version", "")).casefold() == "vor" and link.get("content-type") == "application/pdf" and str(link.get("intended-application") or "").casefold() != "text-mining":
                candidate = str(link.get("URL") or "")
                if candidate.startswith(("https://", "http://")):
                    url = candidate
                    break
        return str(url), "licensed_version_of_record", "Crossref: active VoR license " + license_url
    return "", "unknown", ""


def _crossref_paper(item):
    if not isinstance(item, dict):
        return None
    title = clean_text(_first(item.get("title")))
    if not title:
        return None
    doi = normalize_doi(item.get("DOI"))
    authors = []
    for author in item.get("author") or []:
        if isinstance(author, dict):
            name = clean_text(" ".join(str(author.get(k) or "") for k in ("given", "family"))) or clean_text(author.get("name"))
            if name:
                authors.append(name)
    oa_url, oa_kind, evidence = _oa_from_crossref(item)
    count = item.get("is-referenced-by-count")
    count = count if isinstance(count, int) and count >= 0 else None
    return {"id": doi or "crossref:" + _normal(title), "title": title, "authors": authors, "year": _year(item),
            "venue": clean_text(_first(item.get("container-title"))), "doi": doi,
            "url": str(item.get("URL") or ("https://doi.org/" + doi if doi else "")),
            "abstract": clean_text(item.get("abstract")), "oa_url": oa_url, "sources": ["Crossref"],
            "citation_count": count, "citation_count_provider": "Crossref" if count is not None else "",
            "citation_counts": {"Crossref": count} if count is not None else {}, "provider_score": item.get("score"),
            "relevance_score": 0, "matched_terms": [], "author_match": "not_requested", "oa_kind": oa_kind, "oa_evidence": evidence,
            "publication_type": "journal_article", "publication_types": ["journal_article"], "year_kind": "publication"}


def _semantic_paper(item):
    if not isinstance(item, dict):
        return None
    title = clean_text(item.get("title"))
    if not title:
        return None
    ids = item.get("externalIds") or {}
    doi = normalize_doi(ids.get("DOI")) if isinstance(ids, dict) else ""
    oa = item.get("openAccessPdf") or {}
    oa_url = str(oa.get("url") or "") if isinstance(oa, dict) else ""
    if not oa_url.startswith(("https://", "http://")):
        oa_url = ""
    count = item.get("citationCount")
    count = count if isinstance(count, int) and count >= 0 else None
    return {"id": doi or "s2:" + str(item.get("paperId") or _normal(title)), "title": title,
            "authors": [clean_text(a.get("name")) for a in item.get("authors") or [] if isinstance(a, dict) and a.get("name")],
            "year": item.get("year") if isinstance(item.get("year"), int) else None, "venue": clean_text(item.get("venue")),
            "doi": doi, "url": str(item.get("url") or ("https://doi.org/" + doi if doi else "")),
            "abstract": clean_text(item.get("abstract")), "oa_url": oa_url, "sources": ["Semantic Scholar"],
            "citation_count": count, "citation_count_provider": "Semantic Scholar" if count is not None else "",
            "citation_counts": {"Semantic Scholar": count} if count is not None else {}, "provider_score": None,
            "relevance_score": 0, "matched_terms": [], "author_match": "not_requested", "oa_kind": "public_pdf" if oa_url else "unknown",
            "oa_evidence": "Semantic Scholar: openAccessPdf" if oa_url else ""}


_ATOM = {"a": "http://www.w3.org/2005/Atom", "os": "http://a9.com/-/spec/opensearch/1.1/", "ar": "http://arxiv.org/schemas/atom"}


def _safe_web_url(value):
    value = str(value or "").strip()
    parsed = urllib.parse.urlparse(value)
    return value if parsed.scheme in ("http", "https") and parsed.hostname and not parsed.username else ""


def _arxiv_paper(entry):
    text = lambda path: clean_text(entry.findtext(path, default="", namespaces=_ATOM))
    title, identity = text("a:title"), text("a:id")
    if not title or "/api/errors" in identity or title.casefold() == "error":
        raise ValueError("arXiv returned an error feed")
    doi = normalize_doi(text("ar:doi"))
    published, updated = text("a:published"), text("a:updated")
    year = int(published[:4]) if published[:4].isdigit() else None
    pdf = next((_safe_web_url(link.get("href")) for link in entry.findall("a:link", _ATOM)
                if link.get("type") == "application/pdf" or link.get("title") == "pdf"), "")
    return {"id": doi or "arxiv:" + identity.rsplit("/", 1)[-1], "title": title,
            "authors": [clean_text(node.findtext("a:name", default="", namespaces=_ATOM)) for node in entry.findall("a:author", _ATOM)],
            "year": year, "year_kind": "first_arxiv_submission", "published_at": published, "updated_at": updated,
            "venue": text("ar:journal_ref") or "arXiv", "doi": doi, "url": _safe_web_url(identity),
            "abstract": text("a:summary"), "oa_url": pdf, "sources": ["arXiv"], "citation_count": None,
            "citation_count_provider": "", "citation_counts": {}, "provider_score": None,
            "relevance_score": 0, "matched_terms": [], "author_match": "not_requested",
            "oa_kind": "public_preprint" if pdf else "unknown", "oa_evidence": "arXiv: public repository PDF link" if pdf else "",
            "publication_type": "preprint", "publication_types": ["preprint"],
            "publication_note": "arXiv掲載稿（査読前原稿を含みます。査読・雑誌掲載の状況は別途確認）"}


def _europepmc_paper(item):
    if not isinstance(item, dict) or not clean_text(item.get("title")):
        return None
    doi = normalize_doi(item.get("doi"))
    source, identity = str(item.get("source") or "MED"), str(item.get("id") or item.get("pmid") or "")
    authors = []
    author_list = item.get("authorList") or {}
    for author in author_list.get("author", []) if isinstance(author_list, dict) else []:
        if isinstance(author, dict):
            name = clean_text(author.get("fullName")) or clean_text(" ".join(str(author.get(k) or "") for k in ("firstName", "lastName")))
            if name:
                authors.append(name)
    if not authors and item.get("authorString"):
        authors = [name.strip().rstrip(".") for name in str(item["authorString"]).split(",") if name.strip()]
    journal_info = item.get("journalInfo") or {}
    journal = journal_info.get("journal") or {} if isinstance(journal_info, dict) else {}
    year = str(item.get("pubYear") or "")
    fulltext = item.get("fullTextUrlList") or {}
    candidates = fulltext.get("fullTextUrl") or [] if isinstance(fulltext, dict) else []
    free = [link for link in candidates if isinstance(link, dict) and
            (str(link.get("availabilityCode") or "").upper() == "F" or str(link.get("availability") or "").casefold() == "free")
            and _safe_web_url(link.get("url"))]
    free.sort(key=lambda link: str(link.get("documentStyle") or "").lower() != "pdf")
    oa_url = _safe_web_url(free[0].get("url")) if free else ""
    count = item.get("citedByCount")
    count = int(count) if isinstance(count, (str, int)) and str(count).isdigit() else None
    types = item.get("pubTypeList") or {}
    types = types.get("pubType") or [] if isinstance(types, dict) else []
    preprint = source.upper() == "PPR" or any("preprint" in str(t).casefold() for t in types)
    paper_type = "preprint" if preprint else "article"
    return {"id": doi or "europepmc:" + source + ":" + identity, "title": clean_text(item.get("title")), "authors": authors,
            "year": int(year) if year.isdigit() else None, "year_kind": "publication", "published_at": str(item.get("firstPublicationDate") or ""),
            "venue": clean_text(journal.get("title")) if isinstance(journal, dict) else "", "doi": doi,
            "url": "https://europepmc.org/article/" + urllib.parse.quote(source, safe="") + "/" + urllib.parse.quote(identity, safe=""),
            "abstract": clean_text(item.get("abstractText")), "oa_url": oa_url, "sources": ["Europe PMC"],
            "citation_count": count, "citation_count_provider": "Europe PMC" if count is not None else "",
            "citation_counts": {"Europe PMC": count} if count is not None else {}, "provider_score": None,
            "relevance_score": 0, "matched_terms": [], "author_match": "not_requested", "oa_kind": "free_full_text" if oa_url else "unknown",
            "oa_evidence": "Europe PMC: fullTextUrl availability=Free (free reading; reuse license not inferred)" if oa_url else "",
            "is_open_access_reported": str(item.get("isOpenAccess") or "").upper() == "Y",
            "publication_type": paper_type, "publication_types": [paper_type],
            "publication_note": "査読前原稿（Europe PMCのpreprint記録）" if preprint else ""}


def _merge_papers(existing, incoming):
    merged = dict(existing)
    for key, value in incoming.items():
        if key not in merged or merged[key] in (None, "", [], {}):
            merged[key] = value
    for field in ("sources", "authors", "publication_types"):
        merged[field] = list(dict.fromkeys((existing.get(field) or []) + (incoming.get(field) or [])))
    counts = dict(existing.get("citation_counts") or {})
    counts.update(incoming.get("citation_counts") or {})
    merged["citation_counts"] = counts
    if len(str(incoming.get("abstract") or "")) > len(str(existing.get("abstract") or "")):
        merged["abstract"] = incoming["abstract"]
    if incoming.get("oa_url") and not existing.get("oa_url"):
        for field in ("oa_url", "oa_kind", "oa_evidence"):
            merged[field] = incoming.get(field, "")
    if merged.get("doi"):
        merged["id"] = normalize_doi(merged["doi"])
    return merged


def deduplicate_papers(papers):
    """DOI first, title second; two distinct DOIs never merge by title."""
    result = []
    for paper in papers:
        if not isinstance(paper, dict):
            continue
        paper = dict(paper)
        doi = normalize_doi(paper.get("doi"))
        paper["doi"] = doi
        title = _normal(paper.get("title"))
        index = None
        for i, previous in enumerate(result):
            prev_doi = normalize_doi(previous.get("doi"))
            if doi and prev_doi and doi == prev_doi:
                index = i
                break
            if title and title == _normal(previous.get("title")) and not (doi and prev_doi):
                index = i
                break
        if index is None:
            result.append(paper)
        else:
            result[index] = _merge_papers(result[index], paper)
    return result


def filter_papers(papers, year_from=None, year_to=None, author="", oa_only=False):
    result = []
    for paper in papers:
        year = paper.get("year")
        if year_from is not None and (not isinstance(year, int) or year < int(year_from)):
            continue
        if year_to is not None and (not isinstance(year, int) or year > int(year_to)):
            continue
        match = _author_match(paper.get("authors"), author)
        if author and match == "no_match":
            continue
        if oa_only and (not paper.get("oa_url") or paper.get("oa_kind") not in ("public_pdf", "licensed_version_of_record", "public_preprint", "free_full_text")):
            continue
        result.append(dict(paper, author_match=match))
    return result


def rank_papers(papers, query, sort="relevance", author="", retain_unmatched=False):
    expanded = query if isinstance(query, dict) else expand_query(query)
    terms = expanded.get("terms") or []
    ranked = []
    for paper in papers:
        title = " " + _normal(paper.get("title")) + " "
        abstract = " " + _normal(paper.get("abstract")) + " "
        keyword_text = ""
        if paper.get("keywords_audited") or paper.get("keyword_source") == "title":
            keyword_text = " " + _normal(expand_query(clean_text(paper.get("keywords") or []))["query"]) + " "
        score, matches = 0, []
        for term in terms:
            needle = " " + _normal(term) + " "
            # Japanese is not space-delimited. English uses whole words to avoid
            # counting "AI" inside "chair" or "alloy" inside "alloying".
            if _JP.search(str(term)):
                needle = _normal(term)
            title_match, abstract_match = needle in title, needle in abstract
            keyword_match = bool(keyword_text) and needle in keyword_text
            if title_match or abstract_match or keyword_match:
                matches.append(term)
                phrase_weight = 2 if " " in _normal(term) else 1
                score += phrase_weight * ((4 if title_match else 0) + (1 if abstract_match else 0) + (1 if keyword_match else 0))
        # Author matches and provider scores cannot substitute for topic evidence.
        if not matches and not retain_unmatched:
            continue
        match = _author_match(paper.get("authors"), author) if author else paper.get("author_match", "not_requested")
        if author and match == "no_match":
            continue
        ranked.append(dict(paper, relevance_score=score, matched_terms=matches, author_match=match,
                           relevance_evidence="metadata_terms" if matches else "provider_candidate"))
    if sort in ("year", "newest", "year_desc"):
        ranked.sort(key=lambda p: (p.get("year") or 0, p["relevance_score"]), reverse=True)
    elif sort in ("citations", "citation_count"):
        ranked.sort(key=lambda p: (p.get("citation_count") if isinstance(p.get("citation_count"), int) else -1, p["relevance_score"]), reverse=True)
    else:
        ranked.sort(key=lambda p: (p["relevance_score"], p.get("year") or 0), reverse=True)
    return ranked


def _request_bytes(url, timeout=25, accept="application/json"):
    host = urllib.parse.urlparse(url).hostname
    lock = _HOST_LOCKS.get(host)
    if lock is None:
        raise ValueError("Unknown API host")
    deadline = getattr(_CONTEXT, "deadline", time.monotonic() + 30)
    if not lock.acquire(timeout=max(0, deadline - time.monotonic())):
        raise TimeoutError("検索サービスの接続待ちが制限時間を超えました。")
    try:
        pause = max(0, _INTERVALS.get(host, 1.0) - (time.monotonic() - _LAST_REQUESTS.get(host, 0)))
        if time.monotonic() + pause >= deadline:
            raise TimeoutError("検索の制限時間に達しました。")
        if pause:
            time.sleep(pause)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("検索の制限時間に達しました。")
        _LAST_REQUESTS[host] = time.monotonic()
        request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept": accept})
        with urllib.request.urlopen(request, timeout=min(timeout, remaining)) as response:
            raw = response.read(8_000_001)
        if len(raw) > 8_000_000:
            raise ValueError("API応答が大きすぎます。")
        return raw
    finally:
        lock.release()


def _request_json(url, timeout=25):
    data = json.loads(_request_bytes(url, timeout).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("API応答の形式が正しくありません。")
    return data


def _request_xml(url, timeout=25):
    raw = _request_bytes(url, timeout, "application/atom+xml, application/xml")
    # No DTD or entities are needed for the Atom API. Reject them before parsing.
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Unexpected XML declaration")
    return ET.fromstring(raw)


def _failure_message(name, error):
    if isinstance(error, urllib.error.HTTPError):
        if error.code == 429:
            return f"{name}: 利用制限 (HTTP 429) のため取得できませんでした。時間を置いて再検索してください。"
        return f"{name}: サービスが HTTP {error.code} を返しました。"
    if isinstance(error, (TimeoutError, OSError)) and not isinstance(error, urllib.error.URLError):
        return f"{name}: 通信が制限時間内に完了しませんでした。"
    if isinstance(error, (ValueError, json.JSONDecodeError, KeyError, TypeError, ET.ParseError)):
        return f"{name}: API応答を読み取れませんでした。"
    return f"{name}: 通信に失敗しました。接続を確認して再検索してください。"


_PROVIDER_NAMES = {"crossref": "Crossref", "arxiv": "arXiv", "europepmc": "Europe PMC", "semanticscholar": "Semantic Scholar"}
_PROVIDER_KEYS = {"crossref": "crossref", "arxiv": "arxiv", "europepmc": "europepmc", "epmc": "europepmc", "semanticscholar": "semanticscholar", "s2": "semanticscholar"}


def _provider_key(value):
    return _PROVIDER_KEYS.get(re.sub(r"[\s_-]", "", str(value)).casefold())


def _query_units(query):
    # Quoted phrases are kept together, other words become explicit AND units.
    # These APIs have different query languages; raw user syntax is never passed
    # through to accidentally change a date or author constraint.
    return [a or b for a, b in re.findall(r'"([^"\n]+)"|([^\s"]+)', query) if a or b]


def _quoted(value):
    return '"' + str(value).replace('\\', ' ').replace('"', ' ').strip() + '"'


def _nonnegative_int(value, default=0):
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 1_000_000:
        raise ValueError("Invalid continuation offset")
    return value


def _fetch_provider(key, query, limit, year_from, year_to, author, page):
    _CONTEXT.deadline = time.monotonic() + 30
    try:
        if not isinstance(page, dict):
            raise ValueError("Invalid provider cursor")
        position = _nonnegative_int(page.get("offset"), 0)
        total, next_page = None, None
        if key == "crossref":
            filters = ["type:journal-article"]
            if year_from is not None:
                filters.append(f"from-pub-date:{year_from}-01-01")
            if year_to is not None:
                filters.append(f"until-pub-date:{year_to}-12-31")
            token = page.get("cursor", "*")
            if not isinstance(token, str) or not token or len(token) > 30_000:
                raise ValueError("Invalid Crossref cursor")
            params = {"query.bibliographic": query, "rows": limit, "filter": ",".join(filters), "cursor": token,
                      "select": "DOI,title,author,issued,published-print,published-online,container-title,abstract,URL,license,link,is-referenced-by-count,score,subject"}
            if author:
                params["query.author"] = _author_spec(author)[2]
            data = _request_json(CROSSREF_URL + "?" + urllib.parse.urlencode(params))
            message = data.get("message")
            if not isinstance(message, dict) or not isinstance(message.get("items"), list):
                raise ValueError("Invalid Crossref response")
            entries, parser = message["items"], _crossref_paper
            total = message.get("total-results")
            token = message.get("next-cursor")
            if entries and isinstance(token, str) and token and (not isinstance(total, int) or position + len(entries) < total):
                next_page = {"cursor": token, "offset": position + len(entries)}
        elif key == "arxiv":
            clauses = ["all:" + _quoted(unit) for unit in _query_units(query)]
            if year_from is not None or year_to is not None:
                clauses.append(f"submittedDate:[{year_from or 1000}01010000 TO {year_to or 3000}12312359]")
            if author:
                clauses.append("au:" + _quoted(_author_spec(author)[2]))
            start = _nonnegative_int(page.get("start"), 0)
            # arXiv documents a 30,000-result retrieval limit per query.
            if start >= 30_000:
                return [], None, None, "arXivは1検索30,000件までです。語や年で絞り込んでください。"
            params = {"search_query": " AND ".join(clauses), "start": start, "max_results": min(limit, 30_000 - start),
                      "sortBy": "relevance", "sortOrder": "descending"}
            feed = _request_xml(ARXIV_URL + "?" + urllib.parse.urlencode(params))
            if feed.tag != "{" + _ATOM["a"] + "}feed":
                raise ValueError("Invalid arXiv feed")
            entries, parser = feed.findall("a:entry", _ATOM), _arxiv_paper
            raw_total = feed.findtext("os:totalResults", default="", namespaces=_ATOM)
            total = int(raw_total) if raw_total.isdigit() else None
            if entries and (total is None or start + len(entries) < total) and start + len(entries) < 30_000:
                next_page = {"start": start + len(entries)}
        elif key == "europepmc":
            clauses = [_quoted(unit) for unit in _query_units(query)]
            if year_from is not None or year_to is not None:
                clauses.append(f"FIRST_PDATE:[{year_from or 1000}-01-01 TO {year_to or 3000}-12-31]")
            if author:
                clauses.append("AUTH:" + _quoted(_author_spec(author)[2]))
            token = page.get("cursor", "*")
            if not isinstance(token, str) or not token or len(token) > 30_000:
                raise ValueError("Invalid Europe PMC cursor")
            params = {"query": " AND ".join(clauses), "format": "json", "resultType": "core", "pageSize": limit, "cursorMark": token}
            data = _request_json(EUROPE_PMC_URL + "?" + urllib.parse.urlencode(params))
            if data.get("errCode") or data.get("errMsg"):
                raise ValueError("Europe PMC returned an error")
            block = data.get("resultList")
            if not isinstance(block, dict) or not isinstance(block.get("result"), list):
                raise ValueError("Invalid Europe PMC response")
            entries, parser = block["result"], _europepmc_paper
            total = data.get("hitCount")
            new_token = data.get("nextCursorMark")
            if entries and isinstance(new_token, str) and new_token and new_token != token and (not isinstance(total, int) or position + len(entries) < total):
                next_page = {"cursor": new_token, "offset": position + len(entries)}
        else:
            params = {"query": query.replace("-", " "), "limit": limit, "offset": position,
                      "fields": "title,abstract,year,authors,venue,url,externalIds,openAccessPdf,citationCount"}
            if year_from is not None or year_to is not None:
                params["year"] = f"{year_from or ''}:{year_to or ''}"
            data = _request_json(SEMANTIC_SCHOLAR_URL + "?" + urllib.parse.urlencode(params))
            if not isinstance(data.get("data"), list):
                raise ValueError("Invalid Semantic Scholar response")
            entries, parser = data["data"], _semantic_paper
            total = data.get("total")
            following = data.get("next")
            if entries and isinstance(following, int) and following > position and following < 10_000:
                next_page = {"offset": following}
        papers = [paper for item in entries if (paper := parser(item)) is not None]
        return papers, total if isinstance(total, int) and total >= 0 else None, next_page, ""
    finally:
        if hasattr(_CONTEXT, "deadline"):
            del _CONTEXT.deadline


def search_papers(query, limit=30, year_from=None, year_to=None, author="", oa_only=False, sort="relevance", providers=None,
                  english_query="", cursor=None):
    """Fetch one page per source, then deduplicate/filter/rank the full page union.

    ``limit`` is per provider, not a final truncation. Source totals overlap and
    are not a count of unique worldwide papers. Cursor is deliberately opaque
    and valid only for the same query, filters, sources and page size.
    """
    original = str(query or "").strip()
    expanded = expand_query(original)
    helper = str(english_query or "").strip()
    if helper:
        english = expand_query(helper)
        expanded["query"], expanded["terms"] = english["query"], english["terms"]
    warnings, provider_results = [], []
    result = {"papers": [], "warnings": warnings, "query_used": expanded["query"], "original_query": original,
              "english_query": helper, "translations": expanded["translations"], "unknown_japanese": expanded["unknown_japanese"],
              "status": "error", "providers": provider_results, "provider_results": provider_results, "total": 0,
              "total_kind": "returned_candidates_after_filter", "next_cursor": {},
              "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    if expanded["unknown_japanese"]:
        if helper:
            warnings.append("元の入力に未翻訳の日本語があります: " + "、".join(expanded["unknown_japanese"]) + "。今回は英語の検索語を使用します。")
        else:
            warnings.append("未翻訳の日本語をそのまま検索します: " + "、".join(expanded["unknown_japanese"]) + "。英語の検索語を指定すると候補を探しやすくなります。")
    if not original or not expanded["query"].strip() or not re.search(r"[\w]", expanded["query"]):
        warnings.append("調べたいキーワードを入力してください。分野や登録語の制限はありません。")
        return result
    try:
        if isinstance(limit, bool):
            raise ValueError()
        limit = max(1, min(100, int(limit)))
        year_from = int(year_from) if year_from not in (None, "") else None
        year_to = int(year_to) if year_to not in (None, "") else None
        if year_from is not None and not 1000 <= year_from <= 3000 or year_to is not None and not 1000 <= year_to <= 3000:
            raise ValueError()
        if year_from is not None and year_to is not None and year_from > year_to:
            raise ValueError()
        if cursor is not None and (not isinstance(cursor, dict) or len(json.dumps(cursor)) > 150_000):
            raise ValueError()
    except (ValueError, TypeError):
        warnings.append("件数・出版年・続きの指定を確認してください。開始年は終了年以下にしてください。")
        return result
    providers = ["crossref"] if providers is None else ([providers] if isinstance(providers, str) else providers)
    if not isinstance(providers, (list, tuple)) or len(providers) > 12:
        warnings.append("検索サービスの指定を確認してください。")
        return result
    selected, seen = [], set()
    for requested in providers:
        key = _provider_key(requested)
        if not key:
            message = "未対応の検索サービス: " + str(requested)
            warnings.append(message)
            provider_results.append({"name": str(requested), "status": "error", "count": 0, "returned": 0, "total": None, "message": message})
        elif key not in seen:
            seen.add(key)
            if cursor is None or key in cursor:
                selected.append((key, {} if cursor is None else cursor[key]))
    if not selected:
        result["status"] = "error" if provider_results else "ok"
        if not provider_results:
            warnings.append("これ以上の候補はありません。")
        return result
    papers = []
    # One connection per source, independent sources run together. The finite
    # per-source deadline includes that source's rate-limit wait.
    with ThreadPoolExecutor(max_workers=min(4, len(selected))) as executor:
        jobs = [(key, executor.submit(_fetch_provider, key, expanded["query"], limit, year_from, year_to, author, page)) for key, page in selected]
        for key, job in jobs:
            name = _PROVIDER_NAMES[key]
            try:
                parsed, total, following, note = job.result()
                papers.extend(parsed)
                provider_results.append({"name": name, "key": key, "status": "ok", "count": len(parsed), "returned": len(parsed), "total": total, "message": note})
                if following:
                    result["next_cursor"][key] = following
                if note:
                    warnings.append(note)
            except Exception as error:
                message = _failure_message(name, error)
                warnings.append(message)
                provider_results.append({"name": name, "key": key, "status": "error", "count": 0, "returned": 0, "total": None, "message": message})
                # A later page may be retried without restarting sources that
                # failed on the initial search or replaying successful pages.
                if cursor is not None and isinstance(cursor.get(key), dict):
                    result["next_cursor"][key] = dict(cursor[key])
    filtered = filter_papers(deduplicate_papers(papers), year_from, year_to, author, oa_only)
    ranked = rank_papers(filtered, expanded, sort, author, retain_unmatched=True)
    result["papers"], result["total"] = ranked, len(ranked)
    statuses = [p["status"] for p in provider_results]
    result["status"] = "ok" if statuses and all(s == "ok" for s in statuses) else ("partial" if "ok" in statuses else "error")
    if result["status"] != "error" and not ranked:
        warnings.append("今回取得した候補には条件に一致する論文がありませんでした。続きの候補、キーワードや年・著者・公開条件を調整してください。")
    if any(p.get("author_match") == "uncertain" for p in ranked):
        warnings.append("著者名がイニシャルのみの候補を含みます。所属・本人の一致は出版社等で確認してください。")
    if any(p.get("relevance_evidence") == "provider_candidate" for p in ranked):
        warnings.append("検索元が関連候補として返した論文を含みます。タイトル・要旨に入力語の一致がない候補もあり、厳密なAND検索や関連性の保証ではありません。")
    if sort in ("citations", "citation_count"):
        warnings.append("引用数は検索元ごとに集計範囲が異なります。取得した候補内の参考順です。")
    if any("arXiv" in p.get("sources", []) for p in ranked) and (year_from is not None or year_to is not None):
        warnings.append("arXivの年は初版投稿年です。雑誌の出版年とは異なる場合があります。")
    return result
