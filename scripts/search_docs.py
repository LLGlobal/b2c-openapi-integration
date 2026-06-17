#!/usr/bin/env python3
"""
LianLian B2C OpenAPI — Offline BM25 search over the bundled API specs.

Runtime dependency-free (Python 3.6+ standard library only). Cross-platform
(macOS / Linux / Windows). Reads the bundled JSON specs in references/specs/.

Usage:
    python search_docs.py search "create payout" [limit]
    python search_docs.py list [category]
    python search_docs.py detail "BIND LIANLIANPAY ACCOUNT"
"""
import json
import math
import os
import re
import sys
from collections import defaultdict

# ==================== Config ====================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REFS_DIR = os.path.join(os.path.dirname(SCRIPT_DIR), "references")
SPECS_DIR = os.path.join(REFS_DIR, "specs")

# spec filename (without .json) -> human category. Drives category boost and routing.
SPEC_CATEGORY = {
    # ---- User API (old, merchant-facing) ----
    "userapi-regular": "User API",
    "userapi-wallet": "User API",
    "userapi-supplier": "User API",
    "userapi-material": "User API",
    "common": "Common Services",
    # ---- Platform API (old, marketplace-facing) ----
    "platform-bulkpayment": "Platform API",
    "platform-bulkpayment-callback": "Platform API",
    "platfrom-billpayment": "Platform API",
    "platform-billpayment-callback": "Platform API",
    "old-platfrom-billpayment": "Platform API",
    "old-platform-billpayment-callback": "Platform API",
    # ---- LLG Payments (new v2, marketplace disbursement) ----
    "merchant": "LLG Payments v2",
    "payment": "LLG Payments v2",
    "client": "LLG Payments v2",
    "user": "LLG Payments v2",
    "error": "LLG Payments v2",
}

CATEGORY_BOOST = {
    "User API": 1.6,
    "LLG Payments v2": 1.5,
    "Platform API": 1.4,
    "Common Services": 1.2,
    "Webhook": 1.15,
}

# ==================== Synonyms (EN + ZH->EN expansion) ====================

SYNONYMS = {
    # English
    "payout": ["payment", "remittance", "supplier", "disbursement"],
    "payment": ["payout", "remittance"],
    "payee": ["beneficiary", "recipient", "supplier", "receiver"],
    "beneficiary": ["payee", "recipient", "supplier"],
    "supplier": ["payee", "beneficiary", "vendor"],
    "withdraw": ["withdrawal", "cashout"],
    "withdrawal": ["withdraw", "cashout"],
    "balance": ["account", "wallet", "fund"],
    "wallet": ["balance", "account", "currency"],
    "transaction": ["flow", "statement", "record"],
    "flow": ["transaction", "statement", "record"],
    "entry": ["collection", "receipt", "incoming"],
    "recharge": ["topup", "deposit"],
    "exchange": ["rate", "fx", "conversion"],
    "rate": ["exchange", "fx"],
    "webhook": ["notification", "callback", "event", "notify"],
    "notification": ["webhook", "callback", "event"],
    "signature": ["sign", "authentication", "auth"],
    "bulk": ["batch", "mass"],
    "vcard": ["virtual", "card"],
    "material": ["document", "attachment", "trade"],
    "merchant": ["seller", "shop", "store"],
    "kyc": ["verification", "identity", "compliance", "holder"],
    "register": ["bind", "signup", "registration"],
    "bind": ["register", "associate"],
    # Chinese -> English
    "付款": ["payout", "payment", "remittance", "supplier"],
    "供应商": ["supplier", "payee", "beneficiary"],
    "收款人": ["payee", "beneficiary", "recipient", "supplier"],
    "批量付款": ["bulk", "batch", "payment", "payout"],
    "账单": ["bill", "billpayment", "payment"],
    "账单支付": ["bill", "billpayment", "payment"],
    "提现": ["withdraw", "withdrawal", "cashout"],
    "余额": ["balance", "account", "wallet"],
    "流水": ["transaction", "flow", "statement", "record"],
    "资金明细": ["transaction", "flow", "statement"],
    "入账": ["entry", "collection", "receipt"],
    "充值": ["recharge", "topup", "deposit"],
    "汇率": ["exchange", "rate", "fx"],
    "换汇": ["exchange", "conversion", "fx"],
    "币种账户": ["wallet", "currency", "account", "balance"],
    "钱包": ["wallet", "balance", "account"],
    "签名": ["signature", "sign", "authentication"],
    "验签": ["signature", "verify", "verification"],
    "回调": ["webhook", "notification", "callback"],
    "通知": ["webhook", "notification", "callback", "event"],
    "虚拟卡": ["vcard", "virtual", "card"],
    "材料": ["material", "document", "attachment", "trade"],
    "贸易材料": ["material", "trade", "document"],
    "商户": ["merchant", "seller", "shop"],
    "店铺": ["shop", "store", "merchant"],
    "注册": ["register", "bind", "registration", "signup"],
    "绑定": ["bind", "register", "associate"],
    "认证": ["authentication", "auth", "kyc", "signature"],
    "余额查询": ["balance", "query", "account"],
    "查询": ["query", "get", "retrieve", "list"],
    "创建": ["create", "post", "apply", "submit"],
    "申请": ["apply", "create", "request"],
    "错误码": ["error", "code"],
}

# ==================== Stop Words ====================

STOP_WORDS = frozenset(
    "a an the of for to in on is are was were be been and or with by at as it its "
    "this that these those from into onto which who whom what when where how can could "
    "may might will would should shall do does did has have had not no yes your you we "
    "our us they their".split()
)

# ==================== Tokenizer ====================


def tokenize(text):
    """Split on non-alnum, lowercase, drop stop words. Supports Chinese."""
    en_tokens = re.findall(r"[a-z0-9]+", text.lower())
    en_tokens = [t for t in en_tokens if t not in STOP_WORDS and (len(t) > 1 or t.isdigit())]
    cn_segments = re.findall(r"[\u4e00-\u9fff]+", text)
    cn_expanded = []
    for seg in cn_segments:
        i = 0
        while i < len(seg):
            matched = False
            # longest-match against known synonym phrases (up to 4 chars)
            for length in range(min(4, len(seg) - i), 0, -1):
                candidate = seg[i:i + length]
                if candidate in SYNONYMS:
                    cn_expanded.append(candidate)
                    i += length
                    matched = True
                    break
            if not matched:
                cn_expanded.append(seg[i])
                i += 1
    return en_tokens + cn_expanded


def expand_query(tokens):
    """Return (primary_tokens, synonym_tokens)."""
    synonyms = []
    for t in tokens:
        if t in SYNONYMS:
            synonyms.extend(SYNONYMS[t])
    return tokens, list(set(synonyms) - set(tokens))


# ==================== BM25 ====================

K1, B = 1.2, 0.75


class BM25Index:
    def __init__(self):
        self.sections = []
        self.doc_freq = defaultdict(int)
        self.avgdl = 1.0

    def add(self, section):
        self.sections.append(section)

    def build(self):
        n = len(self.sections)
        if n == 0:
            return
        total_len = 0
        for s in self.sections:
            total_len += s["token_count"]
            for t in s["token_freq"]:
                self.doc_freq[t] += 1
        self.avgdl = max(total_len / n, 1.0)

    def score(self, section, query_tokens):
        dl = section["token_count"]
        if dl == 0:
            return 0.0
        n = len(self.sections)
        s = 0.0
        for t in query_tokens:
            f = section["token_freq"].get(t, 0)
            if f == 0:
                continue
            df = self.doc_freq.get(t, 0)
            if df == 0:
                continue
            idf = math.log(1.0 + (n - df + 0.5) / (df + 0.5))
            tf_norm = f * (K1 + 1) / (f + K1 * (1 - B + B * dl / self.avgdl))
            s += idf * tf_norm
        return s


# ==================== Section builder ====================


def clean_text(text, max_len=200):
    if not isinstance(text, str):
        text = str(text)
    return text.replace("\\n", " ").replace("\n", " ").replace("\\t", " ").strip()[:max_len]


def make_section(key, category, title, content, section_type="generic"):
    lower_all = "{} {} {}".format(category, title, content).lower()
    tokens = tokenize(lower_all)
    freq = defaultdict(int)
    for t in tokens:
        freq[t] += 1
    return {
        "key": key,
        "section_type": section_type,
        "category": category,
        "title": title,
        "content": content,
        "lower_title": title.lower(),
        "lower_content": content.lower(),
        "title_tokens": set(tokenize(title.lower())),
        "token_freq": dict(freq),
        "token_count": len(tokens),
    }


# ==================== $ref resolution (Swagger 2.0 + OpenAPI 3) ====================


def resolve_ref(ref, doc):
    """Resolve a local $ref against the given doc. Returns dict or None.
    Supports #/definitions/X (Swagger 2.0) and #/components/{group}/{name} (OAS3).
    Cross-file refs (./other.yml#/...) cannot be resolved -> None.
    """
    if not ref or not isinstance(ref, str) or not ref.startswith("#/"):
        return None
    parts = ref[2:].split("/")
    node = doc
    for p in parts:
        if not isinstance(node, dict):
            return None
        node = node.get(p)
        if node is None:
            return None
    return node if isinstance(node, dict) else None


HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}


def join_api_path(base_path, path):
    """Join Swagger basePath and path without producing duplicate slashes."""
    base = base_path or ""
    p = path or ""
    if base and not base.startswith("/"):
        base = "/" + base
    if base != "/":
        base = base.rstrip("/")
    p = "/" + p.lstrip("/")
    joined = p if base in ("", "/") else base + p
    return re.sub(r"/{2,}", "/", joined)


def _append_schema_fields(sb, schema, doc, indent="  ", depth=0):
    if not isinstance(schema, dict) or depth > 4:
        return
    ref = schema.get("$ref")
    if ref:
        resolved = resolve_ref(ref, doc)
        if not resolved:
            sb.append("{}$ref: {}".format(indent, ref))
            return
        schema = resolved

    for comp_key in ("allOf", "anyOf", "oneOf"):
        for variant in schema.get(comp_key, []) or []:
            _append_schema_fields(sb, variant, doc, indent, depth + 1)

    stype = schema.get("type")
    if stype == "array" and isinstance(schema.get("items"), dict):
        sb.append("{}(array of:)".format(indent))
        _append_schema_fields(sb, schema["items"], doc, indent + "  ", depth + 1)
        return

    props = schema.get("properties", {})
    if isinstance(props, dict):
        for name, field in props.items():
            if not isinstance(field, dict):
                continue
            fref = field.get("$ref")
            if fref:
                resolved_field = resolve_ref(fref, doc)
                fdesc = field.get("description") or (
                    resolved_field.get("description", "") if resolved_field else ""
                )
                line = "{}- {} (object)".format(indent, name)
                if fdesc:
                    line += ": {}".format(clean_text(fdesc, 150))
                sb.append(line)
                if resolved_field and depth < 3:
                    nprops = resolved_field.get("properties", {})
                    for nname, nfield in list(nprops.items())[:12]:
                        if not isinstance(nfield, dict):
                            continue
                        nline = "{}    - {}".format(indent, nname)
                        ntype = nfield.get("type", "")
                        if ntype:
                            nline += " ({})".format(ntype)
                        ndesc = nfield.get("description", "")
                        if ndesc:
                            nline += ": {}".format(clean_text(ndesc, 100))
                        sb.append(nline)
                continue
            ftype = field.get("type", "")
            line = "{}- {}".format(indent, name)
            if ftype:
                line += " ({})".format(ftype)
            fdesc = field.get("description", "")
            if fdesc:
                line += ": {}".format(clean_text(fdesc, 150))
            enum = field.get("enum")
            if enum:
                line += " [enum: {}]".format(json.dumps(enum, ensure_ascii=False))
            ex = field.get("example")
            if ex not in (None, ""):
                line += " (e.g. {})".format(clean_text(str(ex), 40))
            sb.append(line)

    req = schema.get("required")
    if req:
        sb.append("{}Required: {}".format(indent, json.dumps(req, ensure_ascii=False)))


def _body_schema(op):
    """Return the request body schema (Swagger 2.0 in:body param, or OAS3 requestBody)."""
    # OpenAPI 3
    rb = op.get("requestBody")
    if isinstance(rb, dict):
        content = rb.get("content", {})
        for ct in ("application/json", "application/x-www-form-urlencoded"):
            if ct in content and isinstance(content[ct], dict):
                return content[ct].get("schema")
    # Swagger 2.0
    for p in op.get("parameters", []) or []:
        if isinstance(p, dict) and p.get("in") == "body":
            return p.get("schema")
    return None


def _resp_schema(op):
    responses = op.get("responses", {})
    if not isinstance(responses, dict):
        return None
    for code in ("200", "201", 200, 201):
        r = responses.get(code)
        if isinstance(r, dict):
            # OAS3
            content = r.get("content", {})
            if isinstance(content, dict):
                js = content.get("application/json")
                if isinstance(js, dict) and js.get("schema"):
                    return js.get("schema")
            # Swagger 2.0
            if r.get("schema"):
                return r.get("schema")
    return None


def index_paths(doc, category, sections, base_path, is_webhook=False):
    paths = doc.get("paths", {})
    if not isinstance(paths, dict):
        return
    for path, methods in paths.items():
        if not isinstance(methods, dict):
            continue
        for method, op in methods.items():
            if method.lower() not in HTTP_METHODS or not isinstance(op, dict):
                continue
            summary = op.get("summary")
            op_id = op.get("operationId")
            title = summary or op_id
            if not title:
                continue
            full_path = join_api_path(base_path, path)
            sb = ["{} {}".format(method.upper(), full_path)]
            if op_id:
                sb.append("operationId: {}".format(op_id))
            tags = op.get("tags")
            if tags:
                sb.append("Tags: {}".format(", ".join(str(t) for t in tags)))
            desc = op.get("description")
            if desc:
                # description often carries the authoritative SANDBOX/PRODUCTION URLs
                sb.append(clean_text(desc, 600))
            # Query / path / header params
            params = [p for p in (op.get("parameters") or []) if isinstance(p, dict)]
            non_body = [p for p in params if p.get("in") != "body"]
            if non_body:
                sb.append("Parameters:")
                for p in non_body:
                    line = "  - {} ({})".format(p.get("name", "?"), p.get("in", "?"))
                    pd = p.get("description")
                    if pd:
                        line += ": {}".format(clean_text(pd, 150))
                    if p.get("required"):
                        line += " [required]"
                    sb.append(line)
            body_schema = _body_schema(op)
            if body_schema:
                sb.append("Request Body:")
                _append_schema_fields(sb, body_schema, doc)
            resp_schema = _resp_schema(op)
            if resp_schema:
                sb.append("Response (200):")
                _append_schema_fields(sb, resp_schema, doc)
            slot = "webhook" if is_webhook else "op"
            stype = "webhook" if is_webhook else "endpoint"
            key = "{}:{}:{}".format(category, slot, op_id or (method + ":" + path))
            sections.append(make_section(key, category, title, "\n".join(sb), stype))


def index_tags(doc, category, sections):
    for tag in doc.get("tags", []) or []:
        if not isinstance(tag, dict):
            continue
        name = tag.get("name")
        desc = tag.get("description")
        if name and desc:
            key = "{}:tag:{}".format(category, name)
            sections.append(make_section(key, category, name, str(desc).replace("\\n", "\n")))


def index_description(doc, category, sections, spec_name):
    info = doc.get("info", {})
    if not isinstance(info, dict):
        return
    desc = info.get("description", "")
    title = info.get("title") or spec_name
    if not isinstance(desc, str) or not desc.strip():
        # still index the title so `list` shows the spec
        sections.append(make_section("{}:desc:{}".format(category, title), category, title, title))
        return
    cleaned = desc.replace("\\n", "\n").replace("\\t", "\t")
    key = "{}:desc:{}".format(category, title)
    sections.append(make_section(key, category, "{} (Overview)".format(title), cleaned[:1500]))


def _classify_definition(sname, schema):
    """object schema | enum/dictionary table | webhook-event model."""
    props = schema.get("properties")
    if isinstance(props, dict) and props:
        return "schema"
    desc = schema.get("description") or ""
    low = desc.lower()
    if sname.lower().endswith("callback") or "webhook" in low or "回调" in desc or "事件" in desc:
        return "webhook"
    return "enum"


def index_definitions(doc, category, sections):
    """Index definitions as first-class sections: object schemas, enum/dictionary
    tables, and webhook-event models (Swagger 2.0 definitions + OAS3 components.schemas).
    Enum tables and webhook models are often referenced only in prose, so they are
    always indexed; plain object schemas are indexed only when referenced by a path
    (to avoid noise)."""
    groups = {}
    if isinstance(doc.get("definitions"), dict):
        groups["definitions"] = doc["definitions"]
    comps = doc.get("components", {})
    if isinstance(comps, dict) and isinstance(comps.get("schemas"), dict):
        groups["schemas"] = comps["schemas"]
    if not groups:
        return
    paths_str = json.dumps(doc.get("paths", {}), ensure_ascii=False)
    referenced = set(re.findall(r"#/(?:definitions|components/schemas)/([\w\-]+)", paths_str))
    for gname, group in groups.items():
        for sname, schema in group.items():
            if not isinstance(schema, dict):
                continue
            kind = _classify_definition(sname, schema)
            if kind == "schema" and referenced and sname not in referenced:
                continue
            title = schema.get("title", sname)
            sd = schema.get("description")
            if kind == "enum":
                if not sd:
                    continue  # nothing useful to index
                disp = "字典/枚举: {}".format(title)
                sb = [disp, clean_text(sd, 600)]
                slot, stype = "enum", "enum"
            elif kind == "webhook":
                disp = "Webhook 事件: {}".format(title)
                sb = [disp]
                if sd:
                    sb.append(clean_text(sd, 600))
                _append_schema_fields(sb, schema, doc, indent="  ")
                slot, stype = "webhook", "webhook"
            else:
                disp = "Schema: {}".format(title)
                sb = [disp]
                if sd:
                    sb.append(clean_text(sd, 400))
                _append_schema_fields(sb, schema, doc, indent="  ")
                slot, stype = "schema", "schema"
            if len(sb) > 1:
                key = "{}:{}:{}".format(category, slot, sname)
                sections.append(make_section(key, category, disp, "\n".join(sb), stype))


# ==================== Index cache ====================

CACHE_FILE = os.path.join(SPECS_DIR, ".index_cache.pkl")


def _index_source_mtime():
    latest = 0.0
    if os.path.isdir(SPECS_DIR):
        for fn in os.listdir(SPECS_DIR):
            if fn.endswith(".json"):
                latest = max(latest, os.path.getmtime(os.path.join(SPECS_DIR, fn)))
    latest = max(latest, os.path.getmtime(__file__))
    return latest


def load_index():
    import pickle
    if os.path.exists(CACHE_FILE):
        try:
            if os.path.getmtime(CACHE_FILE) >= _index_source_mtime():
                with open(CACHE_FILE, "rb") as f:
                    return pickle.load(f)
        except Exception:
            pass
    index = _build_index()
    try:
        with open(CACHE_FILE, "wb") as f:
            pickle.dump(index, f, protocol=4)
    except Exception:
        pass
    return index


def _build_index():
    index = BM25Index()
    if not os.path.isdir(SPECS_DIR):
        return index
    for fn in sorted(os.listdir(SPECS_DIR)):
        if not fn.endswith(".json"):
            continue
        spec_name = fn[:-5]
        category = SPEC_CATEGORY.get(spec_name, "Other")
        try:
            with open(os.path.join(SPECS_DIR, fn), "r", encoding="utf-8") as f:
                doc = json.load(f)
        except Exception:
            continue
        if not isinstance(doc, dict):
            continue
        info = doc.get("info", {}) if isinstance(doc.get("info"), dict) else {}
        spec_title = str(info.get("title") or "")
        is_webhook = (
            "callback" in spec_name.lower()
            or "CALLBACK" in spec_title.upper()
            or "NOTIFICATION" in spec_title.upper()
        )
        if is_webhook:
            category = "Webhook"
        base_path = doc.get("basePath", "") if isinstance(doc.get("basePath"), str) else ""
        secs = []
        index_description(doc, category, secs, spec_name)
        index_tags(doc, category, secs)
        index_paths(doc, category, secs, base_path, is_webhook)
        index_definitions(doc, category, secs)
        for s in secs:
            index.add(s)
    index.build()
    return index


# ==================== Search ====================

SUMMARY_LIMITS = {"webhook": 1500, "op": 1800, "schema": 1200, "enum": 900, "desc": 700, "tag": 400}


def summary_limit(key):
    for k, v in SUMMARY_LIMITS.items():
        if ":{}:".format(k) in key:
            return v
    return 300


def search(index, query, limit=10):
    if not query or not query.strip():
        return index.sections[:limit]
    lower_query = query.lower()
    query_tokens = tokenize(lower_query)
    primary_tokens, synonym_tokens = expand_query(query_tokens)

    path_pattern = re.search(r"/[\w\-/{}]+", query)
    path_needle = path_pattern.group(0).lower() if path_pattern else None

    scores = {}
    for s in index.sections:
        score = index.score(s, primary_tokens)
        if synonym_tokens:
            score += index.score(s, synonym_tokens) * 0.3
        if score <= 0 and not path_needle:
            continue
        title_hits = sum(1 for t in primary_tokens if t in s["title_tokens"])
        score += title_hits * 1.5
        syn_title_hits = sum(1 for t in synonym_tokens if t in s["title_tokens"])
        score += syn_title_hits * 0.8
        if len(primary_tokens) >= 2 and syn_title_hits >= len(primary_tokens):
            score += 3.0
        elif len(primary_tokens) == 1 and syn_title_hits >= 1:
            score += 1.5
        score *= CATEGORY_BOOST.get(s["category"], 1.0)
        if ":tag:" in s["key"]:
            if any(t in s["title"].lower() for t in primary_tokens):
                score += 4.0
        if ":op:" in s["key"]:
            content_hits = sum(1 for t in primary_tokens if t in s["lower_content"])
            if content_hits >= 2:
                score += 2.0
        if s["token_count"] < 25 and ":schema:" in s["key"]:
            score *= 0.6
        if path_needle and path_needle in s["lower_content"]:
            score += 5.0
        if score > 0:
            scores[id(s)] = (s, score)

    # Substring fallback (error codes, abbreviations)
    raw_parts = [lower_query] + [p for p in lower_query.split() if p != lower_query]
    for s in index.sections:
        for part in raw_parts:
            if len(part) < 2:
                continue
            title_hit = part in s["lower_title"]
            content_hit = part in s["lower_content"]
            if not title_hit and not content_hit:
                continue
            add = 2.0 if title_hit else 0.5
            add += min(len(part), 20) * 0.05
            add *= CATEGORY_BOOST.get(s["category"], 1.0)
            existing = scores.get(id(s), (s, 0.0))[1]
            scores[id(s)] = (s, max(existing, add))
            break

    ranked = sorted(scores.values(), key=lambda x: -x[1])
    return [s for s, _ in ranked[:limit]]


def list_sections(index, category=None):
    results = index.sections
    if category:
        cl = category.lower()
        results = [s for s in results if cl in s["category"].lower()]
    return results


def find_by_title(index, title):
    needle = title.strip().lower()
    exact, prefix, contains = [], [], []
    for s in index.sections:
        lt = s["lower_title"]
        if lt == needle:
            exact.append(s)
        elif lt.startswith(needle):
            prefix.append(s)
        elif needle in lt:
            contains.append(s)
    for group in (exact, prefix, contains):
        if len(group) == 1:
            return group[0], []
        if group:
            return None, group[:20]
    return None, []


# ==================== Output ====================


def _version_tag(section):
    cat = section.get("category", "")
    if cat == "LLG Payments v2":
        return "[v2] "
    if cat in ("User API", "Platform API", "Common Services", "Webhook"):
        return "[v1] "
    return ""


def _type_tag(section):
    st = section.get("section_type", "")
    if st == "webhook":
        return "[回调] "
    if st == "enum":
        return "[枚举] "
    return ""


def format_search_results(results, query):
    if not results:
        return (
            "No results for: {}\n\nTips:\n"
            "- Try English keywords (specs are mostly English): payout, payee, withdraw, balance, entry\n"
            "- Chinese also works: 付款, 收款人, 提现, 余额, 入账, 批量付款, 账单支付, 虚拟卡, 签名\n"
            "- Use 'list' to browse sections, or 'detail \"<exact title>\"' for full content".format(query)
        )
    lines = ['Found {} result(s) for "{}":\n'.format(len(results), query)]
    truncated = False
    for i, s in enumerate(results):
        lines.append("[{}] {}{}{} > {}".format(i + 1, _version_tag(s), _type_tag(s), s["category"], s["title"]))
        lim = summary_limit(s["key"])
        content = s["content"]
        if len(content) > lim:
            lines.append(content[:lim] + "...\n")
            truncated = True
        else:
            lines.append(content + "\n")
    if truncated:
        lines.append('\nSome sections truncated. Use: detail "<exact title>" for full content.')
    return "\n".join(lines)


def format_list(results):
    lines = ["Total sections: {}\n".format(len(results))]
    last_cat = None
    for s in results:
        if s["category"] != last_cat:
            lines.append("\n## {}".format(s["category"]))
            last_cat = s["category"]
        lines.append("- {}{}".format(_type_tag(s), s["title"]))
    return "\n".join(lines)


def format_detail(section):
    return "{}{} > {}\n\n{}".format(_type_tag(section), section["category"], section["title"], section["content"])


# ==================== Main ====================


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)
    cmd = sys.argv[1]
    index = load_index()

    if cmd == "search":
        query = sys.argv[2] if len(sys.argv) > 2 else ""
        limit = int(sys.argv[3]) if len(sys.argv) > 3 else 10
        print(format_search_results(search(index, query, min(limit, 20)), query))
    elif cmd == "list":
        category = sys.argv[2] if len(sys.argv) > 2 else None
        print(format_list(list_sections(index, category)))
    elif cmd == "detail":
        title = sys.argv[2] if len(sys.argv) > 2 else ""
        match, candidates = find_by_title(index, title)
        if match:
            print(format_detail(match))
        elif candidates:
            print('Multiple matches for "{}". Be more specific:\n'.format(title))
            for i, s in enumerate(candidates):
                hint = ""
                if ":op:" in s["key"]:
                    hint = " — " + s["content"].split("\n")[0]
                print("  [{}] {} > {}{}".format(i + 1, s["category"], s["title"], hint))
        else:
            print("No section found matching: {}".format(title))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
