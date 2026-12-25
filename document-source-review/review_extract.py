"""Offline source-boundary review of one frozen synthetic pickup slip."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
import types
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).absolute().parent.parent
FULL = "cue-lab-docai-extract-source-input/1"
VISIBLE = "cue-lab-docai-visible-fields-input/1"
FULL_RESULT = "cue-lab-docai-extract-source-review/1"
VISIBLE_RESULT = "cue-lab-docai-visible-fields-review/1"
FIXTURE = "synthetic-pickup-order/1"
FILENAME = "synthetic-pickup-order.pdf"
PDF_SHA = "812cfeb0bd62cd09d6eb43a7a7b044353e2b21f7cb7625f629c6fba9924a59ea"
SCHEMA_SHA = "726196e6ad3ed72cc191131c39bea43dd62d030775e763b83ed1b1d45a84cfa5"
REGIONS_SHA = "b80f4f33e30438fdf3d6a922b48798222b41f71048e432c5c2c9661071b7bc0c"
EXPECTED = {"pickup_code": "0017", "collection_date": "2027-01-08", "collection_time": "21:46",
            "service_fee": "INR 42.01", "backup_code": None}
REQUIRED = tuple(EXPECTED)
PRESENT = REQUIRED[:-1]
# Fixed source keys only. No caller path, importing from an unverified path,
# or rereading a provider-associated document.
FIXED = {
    "pdf": (("document-source-review", "fixture", FILENAME), PDF_SHA, 2449),
    "schema": (("document-source-review", "fixture", "schema.json"), SCHEMA_SHA, 773),
    "regions": (("document-source-review", "fixture", "expected-regions.json"), REGIONS_SHA, 1660),
    "core_worker": (("public-transcription", "review_transcript.py"),
                    "8d46242ba8314afb20488fa1416747cf43c3b7c5dd76027d85aa4e7539bb75c5", 17862),
    "batch": (("field-batch", "typed_batch_v2.py"),
              "37567bffe241f3b9b1f1b89ec98d365f138a0e695e10c19129d87331288f1872", 11028),
}
MAX_INNER_BYTES = 128 * 1024
MAX_INPUT_BYTES = 512 * 1024
MAX_OUTPUT_BYTES = 16 * 1024
MAX_NODES = 8192
MAX_DEPTH = 16
CODE = re.compile(r"[0-9]{1,32}", re.ASCII)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
CLOCK = re.compile(r"[0-9]{2}:[0-9]{2}", re.ASCII)
FEE = re.compile(r"INR [0-9]{1,9}(?:\.[0-9]{1,2})?", re.ASCII)
DOC_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", re.ASCII)
THRESHOLD = re.compile(r"(?:0(?:\.[0-9]{1,6})?|1(?:\.0{1,6})?)", re.ASCII)
USAGE = b"Usage: python -I -S -B document-source-review/review_extract.py < verified-envelope.json\n"


class Refusal(Exception):
    """Fixed local refusal code; no input text or path echoed."""
    def __init__(self, reason, exit_code=2):
        super().__init__(reason)
        self.reason, self.exit_code = reason, exit_code


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_ctime_ns, info.st_mtime_ns)


def _read_fixed(key):
    try:
        parts, expected, size = FIXED[key]
        path = ROOT.joinpath(*parts)
        selected = os.lstat(path)
        if not stat.S_ISREG(selected.st_mode) or selected.st_nlink != 1 or selected.st_size != size:
            raise Refusal("fixed_source_integrity", 3)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            if _fingerprint(os.fstat(fd)) != _fingerprint(selected):
                raise Refusal("fixed_source_integrity", 3)
            raw = bytearray()
            while len(raw) <= size:
                part = os.read(fd, min(8192, size + 1 - len(raw)))
                if not part:
                    break
                raw.extend(part)
            if (len(raw) != size or digest(raw) != expected
                    or _fingerprint(os.fstat(fd)) != _fingerprint(selected)
                    or _fingerprint(os.lstat(path)) != _fingerprint(selected)):
                raise Refusal("fixed_source_integrity", 3)
        finally:
            os.close(fd)
        return bytes(raw)
    except Exception:
        raise Refusal("fixed_source_integrity", 3) from None


def _module(key):
    raw = _read_fixed(key)
    try:
        module = types.ModuleType("_cue_lab_document_" + key)
        module.__file__ = str(ROOT.joinpath(*FIXED[key][0]))
        exec(compile(raw, "<cue_lab_document_" + key + ">", "exec"), module.__dict__)
        return module
    except Exception:
        raise Refusal("fixed_source_integrity", 3) from None


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise Refusal("duplicate_json_key")
        out[key] = value
    return out


def _parse_int(token):
    if len(token) > 18:
        raise Refusal("invalid_json_number")
    return int(token)


def _parse_decimal(token):
    # Decimal exactness prevents float rounding of >1 or underflow to 0.
    exponent = re.search(r"[eE]([+-]?[0-9]+)$", token)
    if len(token) > 64 or (exponent and (len(exponent.group(1).lstrip("+-")) > 3
                                          or abs(int(exponent.group(1))) > 100)):
        raise Refusal("invalid_json_number")
    try:
        value = Decimal(token)
        if not value.is_finite():
            raise Refusal("invalid_json_number")
        return value
    except InvalidOperation:
        raise Refusal("invalid_json_number") from None


def _constant(_):
    raise Refusal("invalid_json_number")


def _parse(raw, cap):
    if type(raw) is not bytes or not 0 < len(raw) <= cap:
        raise Refusal("input_limit")
    try:
        obj = json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=_unique,
                         parse_int=_parse_int, parse_float=_parse_decimal, parse_constant=_constant)
        stack = [(obj, 0)]
        seen = 0
        while stack:
            value, depth = stack.pop()
            seen += 1
            if seen > MAX_NODES or depth > MAX_DEPTH:
                raise Refusal("json_structure_limit")
            if type(value) is str:
                value.encode("utf-8", "strict")
            elif type(value) is dict:
                for k, v in value.items():
                    k.encode("utf-8", "strict")
                    stack.append((v, depth + 1))
            elif type(value) is list:
                stack.extend((v, depth + 1) for v in value)
        return obj
    except (UnicodeError, ValueError, RecursionError):
        raise Refusal("invalid_json") from None


def _number(value):
    return type(value) in (int, Decimal) and 0 <= value <= 1


def _box(value):
    return (type(value) is list and len(value) == 4 and all(_number(v) for v in value)
            and value[0] < value[2] and value[1] < value[3])


def _inside(box, region):
    return region[0] <= box[0] < box[2] <= region[2] and region[1] <= box[1] < box[3] <= region[3]


def _covers_center(box, exact_text_box):
    # This conservative location heuristic additionally refuses a source
    # entirely in the padding. It is not validation of the actual pixels.
    x = (exact_text_box[0] + exact_text_box[2]) / 2
    y = (exact_text_box[1] + exact_text_box[3]) / 2
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def _regions():
    # Validate exactly the independently frozen synthetic document, schema,
    # and pre-output regions, not any file named by the result.
    _read_fixed("pdf")
    _read_fixed("schema")
    obj = _parse(_read_fixed("regions"), 4096)
    if obj.get("pdf_sha256") != PDF_SHA or obj.get("absent") != "backup_code" or set(obj.get("regions", {})) != set(PRESENT):
        raise Refusal("fixed_source_integrity", 3)
    regions = {}
    for field in PRESENT:
        item = obj["regions"][field]
        zone = item["predeclared_padded_value_region"]
        exact = item["exact_value_text_box"]
        if item["page_num"] != 1 or not _box(zone) or not _box(exact) or not _inside(exact, zone):
            raise Refusal("fixed_source_integrity", 3)
        for previous, _ in regions.values():
            if max(previous[0], zone[0]) < min(previous[2], zone[2]) and max(previous[1], zone[1]) < min(previous[3], zone[3]):
                raise Refusal("fixed_source_integrity", 3)
        regions[field] = (tuple(zone), tuple(exact))
    return regions


def _envelope(raw):
    req = _parse(raw, MAX_INPUT_BYTES)
    if type(req) is not dict:
        raise Refusal("invalid_envelope")
    base = {"schema", "declared_document_sha256", "declared_schema_sha256"}
    if req.get("schema") == FULL:
        if set(req) != base | {"declared_regions_sha256", "minimum_confidence", "extract_json_utf8"}:
            raise Refusal("invalid_envelope")
        if req.get("declared_regions_sha256") != REGIONS_SHA:
            raise Refusal("declared_digest_mismatch")
        policy = req["minimum_confidence"]
        if type(policy) is not str or not THRESHOLD.fullmatch(policy) or Decimal(policy) <= 0:
            raise Refusal("invalid_confidence_policy")
        key = "extract_json_utf8"
    elif req.get("schema") == VISIBLE:
        if set(req) != base | {"visible_fields_json_utf8"}:
            raise Refusal("invalid_envelope")
        policy, key = None, "visible_fields_json_utf8"
    else:
        raise Refusal("invalid_envelope")
    if req.get("declared_document_sha256") != PDF_SHA or req.get("declared_schema_sha256") != SCHEMA_SHA:
        raise Refusal("declared_digest_mismatch")
    if type(req[key]) is not str:
        raise Refusal("invalid_envelope")
    inner = req[key].encode("utf-8", "strict")
    value = _parse(inner, MAX_INNER_BYTES)
    if type(value) is not dict:
        raise Refusal("invalid_result_record")
    return req["schema"], policy, value, digest(inner)


def _all_fields(obj):
    return type(obj) is dict and set(obj) == set(REQUIRED)


def _literal(field, value):
    if value is not None and type(value) is not str:
        return None
    return value == EXPECTED[field]


def _row(field, decision, reason, literal, source, trace=None):
    return {"field": field, "decision": decision, "reason": reason,
            "literal_match": literal, "source_check": source, "comparison": trace}


def _hold(field, reason, value, source="unverified"):
    return _row(field, "ABSTAIN", reason, _literal(field, value), source)


def _all_hold(reason, values=None):
    values = values if type(values) is dict else {}
    return [_hold(field, reason, values.get(field)) if field in values
            else _row(field, "ABSTAIN", reason, None, "unverified") for field in REQUIRED]


def _written(field, value, modules, source):
    literal = _literal(field, value)
    if field == "backup_code":
        if value is None:
            return _row(field, "ACCEPT", "expected_null_value", True, source)
        if type(value) is str and CODE.fullmatch(value):
            return _row(field, "REJECT", "unexpected_backup_code", False, source)
        return _hold(field, "unsupported_backup_value", value, source)
    if value is None:
        return _hold(field, "missing_value", value, source)
    patterns = {"pickup_code": CODE, "collection_date": DATE, "collection_time": CLOCK, "service_fee": FEE}
    if type(value) is not str or not patterns[field].fullmatch(value):
        return _hold(field, "unsupported_literal_shape", value, source)
    try:
        if field in ("pickup_code", "collection_time"):
            if "core_worker" not in modules:
                modules["core_worker"] = _module("core_worker")
            if field == "pickup_code":
                prefix, kind, cue = "The pickup code is ", "identifier", "0017"
            else:
                prefix, kind, cue = "Collection starts at ", "clock", "21:46"
            trace = modules["core_worker"]._compare(kind, prefix + EXPECTED[field] + ".", prefix + value + ".", cue)
            state = trace["state"].upper()
        else:
            if "batch" not in modules:
                modules["batch"] = _module("batch")
            if field == "collection_date":
                prefix, route = "Workshop enrollment date [YMD]: ", "civil_date"
                row = {"stipulated_date": [2027, 1, 8]}
            else:
                prefix, route, row = "The booking fee is ", "inr_numeric", {}
            row.update(id=field, route=route, reference=prefix + EXPECTED[field] + ".", candidate=prefix + value + ".")
            report = modules["batch"].compare_batch_v2({"schema": "cue-lab-typed-batch-input/2", "rows": [row]})
            if report["schema"] != "cue-lab-typed-batch-result/2" or len(report["rows"]) != 1 or report["rows"][0]["id"] != field:
                raise Refusal("comparison_failed", 3)
            trace = report["rows"][0]["comparison"]
            state = trace["decision"]
        if state not in ("ACCEPT", "REJECT", "ABSTAIN"):
            raise Refusal("comparison_failed", 3)
    except Refusal:
        raise
    except Exception:
        raise Refusal("comparison_failed", 3) from None
    # The extraction schema asks for the printed surface exactly. A
    # matching typed value in a different literal shape remains a hold.
    if state == "ACCEPT" and not literal:
        return _row(field, "ABSTAIN", "literal_surface_changed", literal, source, trace)
    return _row(field, state, "typed_written_check", literal, source, trace)


def _document_metadata(obj):
    if obj.get("type") != "extract" or obj.get("status") != "completed":
        return None, "job_not_completed_extract"
    if obj.get("error") is not None:
        return None, "contradictory_job_error"
    version = obj.get("version")
    if type(version) is not int or version < 1:
        return None, "missing_result_version"
    job_id = obj.get("job_id")
    if type(job_id) is not str or not DOC_ID.fullmatch(job_id):
        return None, "missing_result_id"
    usage = obj.get("usage")
    if (type(usage) is not dict or any(type(usage.get(k)) is not int or usage[k] != expected
            for k, expected in (("pages_total", 1), ("pages_processed", 1), ("pages_succeeded", 1), ("pages_failed", 0)))):
        return None, "page_usage_unverified"
    docs = obj.get("documents")
    if type(docs) is not list or len(docs) != 1 or type(docs[0]) is not dict:
        return None, "single_document_unverified"
    doc = docs[0]
    if doc.get("error") is not None:
        return None, "contradictory_document_error"
    if (doc.get("filename") != FILENAME or type(doc.get("page_count")) is not int or doc["page_count"] != 1
            or doc.get("status") != "completed" or doc.get("partial", False) is not False
            or doc.get("warnings", []) != []):
        return None, "single_document_unverified"
    mapping = obj.get("source_map")
    if type(mapping) is not dict or len(mapping) != 1:
        return None, "source_map_unverified"
    key, entry = next(iter(mapping.items()))
    if type(entry) is not dict or entry.get("filename") != FILENAME:
        return None, "source_map_unverified"
    doc_id = entry.get("document_id")
    if type(doc_id) is not str or not DOC_ID.fullmatch(doc_id) or key not in (doc_id, doc_id + ":1"):
        return None, "source_map_unverified"
    # The official full example has no extra identity/page members. These
    # are NOT required or interpreted as documented aliases; for this
    # one-file profile, don't ignore an explicitly conflicting extension.
    language = doc.get("language")
    if (language is not None and (type(language) is not str or language != "en-IN")
            or any(k in doc and (type(doc[k]) is not str or doc[k] != doc_id)
                   for k in ("document_id", "id"))
            or any(k in entry and (type(entry[k]) is not int or entry[k] != 1)
                   for k in ("page_num", "page"))):
        return None, "optional_document_metadata_conflict"
    return doc_id, None


def _annotation(field, value, annotation, doc_id, regions, threshold):
    if type(annotation) is not dict:
        return None, "annotation_missing"
    confidence, sources = annotation.get("confidence"), annotation.get("sources")
    if not _number(confidence) or type(sources) is not list:
        return None, "annotation_invalid"
    if value is None:
        if confidence != 0 or sources:
            return None, "inconsistent_null_annotation"
        if field == "backup_code":
            return "declared_null_no_sources", None
        return None, "missing_value"
    if confidence < threshold or confidence == 0:
        return None, "confidence_below_policy"
    if len(sources) != 1 or type(sources[0]) is not dict:
        return None, "single_source_unverified"
    src = sources[0]
    if (src.get("document_id") != doc_id or src.get("filename") != FILENAME
            or type(src.get("page_num")) is not int or src["page_num"] != 1):
        return None, "source_identity_unverified"
    # Wider region_norm is not an exact bbox. Do not silently use it, or
    # a normalized_value annotation, instead of the raw result field.
    bbox = src.get("bbox_norm")
    if not _box(bbox):
        return None, "source_bbox_unverified"
    if field == "backup_code":
        # No expected value region exists for an independently absent field.
        return "declared_source_matches_document_only", None
    zone, exact = regions[field]
    if not _inside(bbox, zone):
        return None, "source_bbox_outside_region"
    if not _covers_center(bbox, exact):
        return None, "source_bbox_misses_value_center"
    return "declared_bbox_within_region_and_covers_center", None


def evaluate(raw):
    schema, policy, obj, blob_hash = _envelope(raw)
    regions = _regions()
    modules = {}
    if schema == VISIBLE:
        # A visible-only record is explicitly caller-transcribed data, not a
        # complete result and never an observed source annotation.
        if not _all_fields(obj):
            rows = _all_hold("visible_required_fields_unverified", obj)
        else:
            rows = [_written(field, obj[field], modules, "annotations_not_supplied") for field in REQUIRED]
        result = {"schema": VISIBLE_RESULT, "fixture": FIXTURE,
                  "declared_document_sha256": PDF_SHA, "declared_schema_sha256": SCHEMA_SHA,
                  "declared_fixture_digests_match": True, "visible_fields_json_sha256": blob_hash,
                  "scope": "caller_visible_written_checks_only",
                  "review_status": "HOLD_MISSING_ANNOTATIONS", "rows": rows}
        code = 11
    else:
        values = obj.get("result")
        annotations = obj.get("annotations")
        doc_id, reason = _document_metadata(obj)
        if reason is None and not _all_fields(values):
            reason = "required_values_unverified"
        if reason is None and not _all_fields(annotations):
            reason = "missing_annotations"
        if reason is not None:
            rows = _all_hold(reason, values)
        else:
            rows = []
            for field in REQUIRED:
                source, problem = _annotation(field, values[field], annotations[field], doc_id, regions, Decimal(policy))
                rows.append(_hold(field, problem, values[field]) if problem else
                            _written(field, values[field], modules, source))
        states = {row["decision"] for row in rows}
        if "REJECT" in states:
            status, code = "BLOCK_DOCUMENT_FIELD_REJECT", 10
        elif "ABSTAIN" in states:
            status, code = "HOLD_UNRESOLVED_SOURCE_REVIEW", 11
        else:
            status, code = "ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED", 0
        result = {"schema": FULL_RESULT, "fixture": FIXTURE,
                  "declared_document_sha256": PDF_SHA, "declared_schema_sha256": SCHEMA_SHA,
                  "declared_regions_sha256": REGIONS_SHA, "declared_fixture_digests_match": True,
                  "extract_json_sha256": blob_hash, "minimum_confidence_policy": policy,
                  "scope": "declared_source_metadata_and_written_checks_only",
                  "review_status": status, "rows": rows}
    return result, code


def main(args):
    try:
        if args == ["--help"]:
            raw = USAGE
            code = 0
        else:
            if args:
                raise Refusal("invalid_arguments")
            if os.isatty(0):
                raise Refusal("stdin_tty")
            data = bytearray()
            while len(data) <= MAX_INPUT_BYTES:
                part = os.read(0, min(8192, MAX_INPUT_BYTES + 1 - len(data)))
                if not part:
                    break
                data.extend(part)
            report, code = evaluate(bytes(data))
            raw = (json.dumps(report, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n").encode("ascii")
        if len(raw) > MAX_OUTPUT_BYTES or os.write(1, raw) != len(raw):
            raise Refusal("output_io", 3)
        return code
    except Refusal as exc:
        try: os.write(2, (exc.reason + "\n").encode("ascii"))
        except OSError: pass
        return exc.exit_code
    except Exception:
        try: os.write(2, b"local_review_failed\n")
        except OSError: pass
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
