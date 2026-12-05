"""APIBridge AI - Intelligent Compatibility Analyzer, Gemini Reasoner,
Transformation Engine, and Fix Validation.

Evaluates contract-level compatibility, uses Google Gemini for root-cause reasoning
and suspected rename discovery, executes safe payload transformations, and validates
fixes against target OpenAPI v2 schemas.
"""

from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union
import copy
import json
import os
import re
from pydantic import BaseModel, Field

from diff_engine import ChangeCategory, ChangeDetail, DiffSummary


# ============================================================================
# Enums and Data Models
# ============================================================================

class CompatibilityStatus(str, Enum):
    COMPATIBLE = "COMPATIBLE"
    POTENTIALLY_BREAKING = "POTENTIALLY_BREAKING"
    INCOMPATIBLE = "INCOMPATIBLE"
    INCONCLUSIVE = "INCONCLUSIVE"


class FixStatus(str, Enum):
    NONE = "NONE"
    FIX_GENERATED = "FIX_GENERATED"
    FIX_VALIDATED = "FIX_VALIDATED"
    MANUAL_INTERVENTION_REQUIRED = "MANUAL_INTERVENTION_REQUIRED"


class TransformationActionType(str, Enum):
    RENAME_FIELD = "rename_field"
    MAP_FIELD = "map_field"
    CONVERT_TYPE = "convert_type"
    SPLIT_STRING = "split_string"
    COMBINE_FIELDS = "combine_fields"
    SET_DEFAULT = "set_default"


class TransformationInstruction(BaseModel):
    action: TransformationActionType
    from_field: Optional[str] = None
    to_field: Optional[str] = None
    from_fields: Optional[List[str]] = None
    to_fields: Optional[List[str]] = None
    target_type: Optional[str] = None
    default_value: Optional[Any] = None
    delimiter: Optional[str] = " "
    description: str
    is_safe: bool = True
    manual_intervention_reason: Optional[str] = None


class CompatibilityItem(BaseModel):
    change_id: str
    change_type: str
    location: str
    path: Optional[str] = None
    method: Optional[str] = None
    is_request: bool
    is_response: bool
    compatibility_status: CompatibilityStatus
    compatibility_reason: str
    can_automate_fix: bool
    missing_information: Optional[str] = None
    gemini_explanation: Optional[str] = None
    gemini_impact: Optional[str] = None
    suspected_rename: Optional[str] = None
    suggested_fix: Optional[str] = None
    suggested_transformations: List[TransformationInstruction] = Field(default_factory=list)
    fix_status: FixStatus = FixStatus.NONE


class PayloadValidationResult(BaseModel):
    is_valid: bool
    validation_errors: List[str] = Field(default_factory=list)
    checked_properties: List[str] = Field(default_factory=list)
    notes: str


class CompatibilityAnalysisResponse(BaseModel):
    total_changes: int
    compatible_count: int
    potentially_breaking_count: int
    incompatible_count: int
    inconclusive_count: int
    fixes_generated_count: int
    fixes_validated_count: int
    manual_intervention_count: int
    overall_compatibility: CompatibilityStatus
    summary_message: str
    items: List[CompatibilityItem]
    sample_request_original: Optional[Dict[str, Any]] = None
    sample_request_transformed: Optional[Dict[str, Any]] = None
    payload_validation: Optional[PayloadValidationResult] = None
    ai_provider: str = "none"


class AnalyzeFixesRequest(BaseModel):
    spec_v1: str
    spec_v2: str
    sample_request: Optional[Dict[str, Any]] = None
    target_path: Optional[str] = "/users"
    target_method: Optional[str] = "POST"


# ============================================================================
# 1. Compatibility Analyzer (Contract-Level Rules)
# ============================================================================

def evaluate_change_compatibility(change: ChangeDetail) -> Tuple[CompatibilityStatus, str, bool, Optional[str]]:
    """Evaluates whether a structural change affects backward compatibility.

    Returns:
        (status, reason, can_automate, missing_info)
    """
    ctype = change.change_type
    loc = change.location.lower()
    is_req = "request" in loc or "parameters" in loc or ctype.startswith("PARAM_") or ctype.startswith("REQUEST_")
    is_resp = "response" in loc or ctype.startswith("RESPONSE_")

    # 1. Endpoints & Methods removed: Hard Incompatibility
    if ctype in ("PATH_REMOVED", "METHOD_REMOVED"):
        return (
            CompatibilityStatus.INCOMPATIBLE,
            f"Endpoint or HTTP method was removed. Existing clients sending requests to this route will receive HTTP 404 or 405.",
            False,
            "Target endpoint route is missing in the new service.",
        )

    # 2. Endpoints & Methods added: Compatible
    if ctype in ("PATH_ADDED", "METHOD_ADDED"):
        return (
            CompatibilityStatus.COMPATIBLE,
            "New endpoint or method was added. Existing clients are completely unaffected.",
            False,
            None,
        )

    # 3. Optional Request Additions: Compatible
    if ctype in ("PARAM_OPTIONAL_ADDED", "REQUEST_BODY_FIELD_OPTIONAL_ADDED", "REQUEST_BODY_OPTIONAL_ADDED"):
        return (
            CompatibilityStatus.COMPATIBLE,
            "New optional request field added. Old clients that do not supply this field will be accepted by the server.",
            False,
            None,
        )

    # 4. Response Additions: Compatible for lenient clients
    if ctype in ("RESPONSE_FIELD_ADDED", "RESPONSE_CODE_ADDED"):
        return (
            CompatibilityStatus.COMPATIBLE,
            "New response field or status code added. Compatible for clients that safely ignore unmodeled attributes.",
            False,
            None,
        )

    # 5. Required Request Field Added / Made Required: Potentially Breaking
    if ctype in ("PARAM_REQUIRED_ADDED", "REQUEST_BODY_FIELD_REQUIRED_ADDED", "REQUEST_BODY_FIELD_MADE_REQUIRED", "PARAM_MADE_REQUIRED", "REQUEST_BODY_MADE_REQUIRED"):
        return (
            CompatibilityStatus.POTENTIALLY_BREAKING,
            "A required request field was introduced. Existing clients will fail server schema validation unless a value or default is supplied.",
            True,
            "Requires identifying whether a safe default value exists or if client code must supply new data.",
        )

    # 6. Response Field Removed: Potentially Breaking
    if ctype in ("RESPONSE_FIELD_REMOVED", "RESPONSE_CODE_REMOVED"):
        return (
            CompatibilityStatus.POTENTIALLY_BREAKING,
            "Response field or success code was removed. Clients that read or serialize this attribute may experience runtime null/undefined errors.",
            False,
            "Upstream service no longer computes or returns this response property.",
        )

    # 7. Request Field Removed: Potentially Breaking (Could be a renamed field)
    if ctype in ("REQUEST_BODY_FIELD_REMOVED", "PARAM_REMOVED"):
        return (
            CompatibilityStatus.POTENTIALLY_BREAKING,
            "Request field was removed in v2. The field may have been renamed or refactored into alternative fields.",
            True,
            "Need to determine if the field was renamed, split, or permanently deprecated.",
        )

    # 8. Type Changed: Potentially Breaking / Incompatible
    if "TYPE_CHANGED" in ctype:
        return (
            CompatibilityStatus.POTENTIALLY_BREAKING,
            f"Field data type migrated from '{change.v1_value}' to '{change.v2_value}'. Clients sending or expecting the legacy type will encounter validation or deserialization errors.",
            True,
            f"Requires type casting/conversion between {change.v1_value} and {change.v2_value}.",
        )

    # 9. Optional transitions
    if ctype in ("REQUEST_BODY_FIELD_MADE_OPTIONAL", "PARAM_MADE_OPTIONAL"):
        return (
            CompatibilityStatus.COMPATIBLE,
            "Field requirement was relaxed from required to optional. Old clients providing it remain fully functional.",
            False,
            None,
        )

    return (
        CompatibilityStatus.INCONCLUSIVE,
        "Structural difference detected with indeterminate runtime impact without live schema inspection.",
        False,
        "Insufficient contract context to confirm failure.",
    )


# ============================================================================
# 2. Transformation Engine (Safe, Predefined Python Functions)
# ============================================================================

# Fields considered sensitive/personal user data that must NEVER be invented:
RESTRICTED_PII_KEYWORDS = {
    "address", "phone", "telephone", "mobile", "ssn", "social_security",
    "credit_card", "password", "secret", "national_id", "passport", "dob",
    "birth_date", "identity"
}


def _has_nested_field(payload: Dict[str, Any], field_path: str) -> bool:
    """Checks whether a flat or dot-separated field path exists in payload."""
    if "." not in field_path:
        return field_path in payload
    cur: Any = payload
    for part in field_path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False
        cur = cur[part]
    return True


def _get_nested_field(payload: Dict[str, Any], field_path: str) -> Tuple[bool, Any]:
    """Retrieves a value at a flat or dot-separated field path without removing it."""
    if "." not in field_path:
        return (field_path in payload, payload.get(field_path))
    cur: Any = payload
    for part in field_path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        cur = cur[part]
    return True, cur


def _pop_nested_field(payload: Dict[str, Any], field_path: str) -> Tuple[bool, Any]:
    """Removes and returns a value at a flat or dot-separated path, pruning empty dicts."""
    if "." not in field_path:
        if field_path in payload:
            return True, payload.pop(field_path)
        return False, None

    parts = field_path.split(".")
    parents: List[Tuple[Dict[str, Any], str]] = []
    cur: Any = payload
    for part in parts[:-1]:
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        parents.append((cur, part))
        cur = cur[part]

    leaf = parts[-1]
    if not isinstance(cur, dict) or leaf not in cur:
        return False, None

    val = cur.pop(leaf)
    # Prune empty intermediate dictionaries created by nested extraction
    for parent_dict, key in reversed(parents):
        child = parent_dict.get(key)
        if isinstance(child, dict) and not child:
            parent_dict.pop(key, None)
        else:
            break
    return True, val


def _set_nested_field(payload: Dict[str, Any], field_path: str, value: Any) -> None:
    """Sets a value at a flat or dot-separated path, creating intermediate dicts if needed."""
    if "." not in field_path:
        payload[field_path] = value
        return
    parts = field_path.split(".")
    cur: Dict[str, Any] = payload
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = value


def apply_transformations(
    payload: Dict[str, Any],
    transformations: List[TransformationInstruction],
) -> Tuple[Dict[str, Any], List[str]]:
    """Applies a sequence of safe predefined transformations to a payload.

    Supports both flat keys and nested dot-separated field paths (e.g. 'customer.name').

    Returns:
        (transformed_payload, applied_messages)
    """
    res = copy.deepcopy(payload)
    applied_logs: List[str] = []

    for instr in transformations:
        if not instr.is_safe:
            applied_logs.append(f"SKIPPED (Unsafe): {instr.description}")
            continue

        action = instr.action

        # Action: Rename field
        if action == TransformationActionType.RENAME_FIELD and instr.from_field and instr.to_field:
            found, val = _pop_nested_field(res, instr.from_field)
            if found:
                _set_nested_field(res, instr.to_field, val)
                applied_logs.append(f"Renamed '{instr.from_field}' -> '{instr.to_field}'")

        # Action: Map field (without deleting original if needed, or copy)
        elif action == TransformationActionType.MAP_FIELD and instr.from_field and instr.to_field:
            found, val = _get_nested_field(res, instr.from_field)
            if found:
                _set_nested_field(res, instr.to_field, copy.deepcopy(val))
                applied_logs.append(f"Mapped '{instr.from_field}' to '{instr.to_field}'")

        # Action: Convert data type
        elif action == TransformationActionType.CONVERT_TYPE and instr.from_field and instr.target_type:
            target_key = instr.to_field or instr.from_field
            found, val = _get_nested_field(res, target_key)
            if found:
                converted = convert_primitive_type(val, instr.target_type)
                _set_nested_field(res, target_key, converted)
                applied_logs.append(f"Converted '{target_key}' to {instr.target_type} ({val!r} -> {converted!r})")

        # Action: Split string into multiple fields
        elif action == TransformationActionType.SPLIT_STRING and instr.from_field and instr.to_fields:
            found, raw_val = _get_nested_field(res, instr.from_field)
            if found and isinstance(raw_val, str):
                _, orig_str = _pop_nested_field(res, instr.from_field)
                delim = instr.delimiter or " "
                parts = orig_str.split(delim)

                if len(instr.to_fields) == 2:
                    _set_nested_field(res, instr.to_fields[0], parts[0] if len(parts) > 0 else "")
                    _set_nested_field(res, instr.to_fields[1], delim.join(parts[1:]) if len(parts) > 1 else "")
                else:
                    for i, target_field in enumerate(instr.to_fields):
                        _set_nested_field(res, target_field, parts[i] if i < len(parts) else "")

                applied_logs.append(
                    f"Split '{instr.from_field}' ('{orig_str}') into {instr.to_fields}"
                )

        # Action: Combine multiple fields into one
        elif action == TransformationActionType.COMBINE_FIELDS and instr.from_fields and instr.to_field:
            values_to_join = []
            for f in instr.from_fields:
                found, val = _pop_nested_field(res, f)
                if found:
                    values_to_join.append(str(val))
            if values_to_join:
                sep = instr.delimiter or " "
                _set_nested_field(res, instr.to_field, sep.join(values_to_join))
                applied_logs.append(
                    f"Combined {instr.from_fields} into '{instr.to_field}'"
                )

        # Action: Set safe default value
        elif action == TransformationActionType.SET_DEFAULT and instr.to_field:
            # Enforce safety check: Never invent personal user identity info
            field_lower = instr.to_field.lower()
            if any(pii in field_lower for pii in RESTRICTED_PII_KEYWORDS):
                applied_logs.append(
                    f"REJECTED: Default value for PII field '{instr.to_field}' cannot be automatically generated."
                )
                continue

            if not _has_nested_field(res, instr.to_field) and instr.default_value is not None:
                _set_nested_field(res, instr.to_field, instr.default_value)
                applied_logs.append(f"Set default for '{instr.to_field}': {instr.default_value!r}")

    return res, applied_logs


def convert_primitive_type(val: Any, target_type: str) -> Any:
    """Safely converts primitive data types."""
    target = target_type.lower()
    if target == "string":
        return str(val) if val is not None else ""
    elif target in ("integer", "int"):
        try:
            return int(float(val))
        except (ValueError, TypeError):
            return 0
    elif target in ("number", "float"):
        try:
            return float(val)
        except (ValueError, TypeError):
            return 0.0
    elif target in ("boolean", "bool"):
        if isinstance(val, str):
            return val.strip().lower() in ("true", "1", "yes")
        return bool(val)
    return val


# ============================================================================
# 3. Schema Validation Engine
# ============================================================================

def validate_payload_against_schema(
    payload: Dict[str, Any],
    schema: Dict[str, Any],
) -> PayloadValidationResult:
    """Validates a request dictionary against an OpenAPI/JSON schema.

    Checks:
    - Required properties
    - Data types (string, integer, number, boolean, array, object)
    - Nested object schemas
    """
    errors: List[str] = []
    checked_props: List[str] = []

    if not isinstance(schema, dict):
        return PayloadValidationResult(
            is_valid=True,
            validation_errors=[],
            checked_properties=[],
            notes="No formal JSON schema available for verification.",
        )

    # 1. Verify required properties
    required_keys = schema.get("required", []) or []
    for req_key in required_keys:
        checked_props.append(req_key)
        if req_key not in payload:
            errors.append(f"Missing required property '{req_key}'")
        elif payload[req_key] is None:
            errors.append(f"Required property '{req_key}' cannot be null")

    # 2. Verify property types
    properties = schema.get("properties", {}) or {}
    for prop_name, prop_spec in properties.items():
        if prop_name in payload:
            val = payload[prop_name]
            if prop_name not in checked_props:
                checked_props.append(prop_name)

            if val is not None and isinstance(prop_spec, dict):
                expected_type = prop_spec.get("type")
                if expected_type:
                    valid, err = _check_value_type(val, expected_type, prop_name)
                    if not valid and err:
                        errors.append(err)

                # Recursive check for nested objects
                if expected_type == "object" and isinstance(val, dict):
                    nested_res = validate_payload_against_schema(val, prop_spec)
                    errors.extend(nested_res.validation_errors)

    is_valid = len(errors) == 0
    notes = (
        "Payload satisfies the OpenAPI v2 request schema. Note: Schema validity confirms structural adherence; business rule correctness requires runtime API execution."
        if is_valid
        else f"Payload failed schema validation with {len(errors)} error(s)."
    )

    return PayloadValidationResult(
        is_valid=is_valid,
        validation_errors=errors,
        checked_properties=checked_props,
        notes=notes,
    )


def _check_value_type(val: Any, expected_type: str, prop_name: str) -> Tuple[bool, Optional[str]]:
    """Checks whether a value matches the specified OpenAPI schema type."""
    t = expected_type.lower()
    if t == "string":
        if not isinstance(val, str):
            return False, f"Property '{prop_name}' expected string, got {type(val).__name__}"
    elif t in ("integer", "int"):
        if not isinstance(val, int) or isinstance(val, bool):
            return False, f"Property '{prop_name}' expected integer, got {type(val).__name__}"
    elif t in ("number", "float"):
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            return False, f"Property '{prop_name}' expected number, got {type(val).__name__}"
    elif t in ("boolean", "bool"):
        if not isinstance(val, bool):
            return False, f"Property '{prop_name}' expected boolean, got {type(val).__name__}"
    elif t == "array":
        if not isinstance(val, list):
            return False, f"Property '{prop_name}' expected array/list, got {type(val).__name__}"
    elif t == "object":
        if not isinstance(val, dict):
            return False, f"Property '{prop_name}' expected object/dict, got {type(val).__name__}"
    return True, None


# ============================================================================
# 4. Gemini AI Compatibility Reasoner & Heuristic Fallback
# ============================================================================

class GeminiChangeAnalysis(BaseModel):
    change_id: str
    explanation: str
    impact: str
    suspected_rename: Optional[str] = None
    suggested_fix: str
    can_automate: bool
    missing_information: Optional[str] = None
    transformation_action: Optional[str] = None
    from_field: Optional[str] = None
    to_field: Optional[str] = None
    from_fields: Optional[List[str]] = None
    to_fields: Optional[List[str]] = None
    target_type: Optional[str] = None
    default_value: Optional[str] = None


class GeminiBatchOutput(BaseModel):
    analysis_items: List[GeminiChangeAnalysis]


def reason_with_gemini(
    changes: List[ChangeDetail],
    v1_schema_info: Dict[str, Any],
    v2_schema_info: Dict[str, Any],
) -> Tuple[Dict[str, GeminiChangeAnalysis], str]:
    """Uses Google Gemini to analyze breaking changes and generate structured fixes.

    If GEMINI_API_KEY is not set or API call fails, falls back to the deterministic
    heuristic reasoner so the application remains robust and testable offline.
    """
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("LLM_API_KEY")
    if not api_key:
        # Local rule-based compatibility engine when no API key is configured
        return generate_heuristic_reasoning(changes, v1_schema_info, v2_schema_info), "Rule-Based Compatibility Engine"

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        model_name = os.getenv("GEMINI_MODEL") or os.getenv("LLM_MODEL") or "gemini-3.8-flash"

        # Prepare prompt
        change_summaries = []
        for c in changes:
            change_summaries.append({
                "id": c.id,
                "type": c.change_type,
                "location": c.location,
                "description": c.description,
                "breaking_reason": c.breaking_reason,
                "v1_value": c.v1_value,
                "v2_value": c.v2_value,
            })

        prompt = f"""
You are an expert API compatibility engineer.
Analyze the following breaking and potentially breaking changes detected between OpenAPI v1 and OpenAPI v2:

DETECTED CHANGES:
{json.dumps(change_summaries, indent=2)}

V1 RELEVANT SCHEMA:
{json.dumps(v1_schema_info, indent=2)}

V2 RELEVANT SCHEMA:
{json.dumps(v2_schema_info, indent=2)}

CRITICAL INSTRUCTIONS:
1. Explain the technical root-cause and client impact of each change.
2. Identify likely rename or restructuring relationships between removed and newly added fields (including nested fields using dot notation such as 'customer.name' <-> 'customer_name', or splits such as 'full_name' -> 'first_name' + 'last_name'). Mark uncertain matches explicitly as 'suspected renames', not confirmed facts.
3. Directional rule for 'from_field' and 'to_field':
   - For REQUEST changes (adapting legacy v1 client requests into v2 format): 'from_field' MUST be the v1 field name and 'to_field' MUST be the v2 field name.
   - For RESPONSE changes (adapting modern v2 server responses back into legacy v1 client format): 'from_field' MUST be the v2 field name and 'to_field' MUST be the v1 field name.
4. Suggest concrete fixes using ONLY these transformation_action values:
   - 'rename_field'
   - 'map_field'
   - 'split_string'
   - 'combine_fields'
   - 'convert_type'
   - 'set_default' (ONLY for static parameters such as tenant_id or flags; NEVER invent personal user information like address, phone, or identity).
5. When a removed field and an added field are paired as a rename, put the transformation on the REMOVED field change and set transformation_action=null on the paired ADDED change to avoid duplicate rules.
6. If personal information is missing or the change cannot be resolved automatically, set can_automate=false, explain why, and document missing_information.
7. Return a structured JSON response matching the requested schema.
"""

        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema=GeminiBatchOutput.model_json_schema(),
            ),
        )

        parsed_json = json.loads(response.text)
        batch = GeminiBatchOutput.model_validate(parsed_json)
        ai_map = {item.change_id: item for item in batch.analysis_items}
        # Fill any gaps or sanitize response directions using deterministic safety checks
        fallback = generate_heuristic_reasoning(changes, v1_schema_info, v2_schema_info)
        for chg in changes:
            item = ai_map.get(chg.id)
            if item is None and chg.id in fallback:
                ai_map[chg.id] = fallback[chg.id]
            elif item is not None and item.transformation_action == "rename_field":
                is_resp = "response" in chg.location.lower() or chg.change_type.startswith("RESPONSE_")
                if is_resp and isinstance(chg.v1_value, str) and item.from_field == chg.v1_value and item.to_field:
                    # Normalize response direction to V2 -> V1 if LLM returned V1 -> V2
                    item.from_field, item.to_field = item.to_field, item.from_field
        return ai_map, f"Google Gemini ({model_name})"

    except Exception as exc:
        # Clean fallback when external AI API is unreachable or rejected
        print(f"[APIBridge AI] Gemini API unavailable ({type(exc).__name__}); using rule-based compatibility engine.")
        fallback = generate_heuristic_reasoning(changes, v1_schema_info, v2_schema_info)
        return fallback, "Rule-Based Compatibility Engine"


_SYNONYM_GROUPS = [
    {"total", "amount", "sum", "price", "cost", "value"},
    {"status", "state", "stage"},
    {"id", "identifier", "key", "code"},
    {"name", "title", "label"},
    {"qty", "quantity", "count"},
    {"desc", "description", "summary"},
]


def _tokenize_field_name(field_name: str) -> List[str]:
    """Splits camelCase, snake_case, and dotted paths into lowercase tokens."""
    parts = re.split(r"[._/\-]+", field_name)
    tokens: List[str] = []
    for part in parts:
        sub = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", part)
        tokens.extend(t.lower() for t in sub.split("_") if t)
    return tokens


def _extract_field_meta(change: ChangeDetail, schema_info: Dict[str, Any], is_v1: bool) -> Dict[str, Any]:
    """Extracts field type/enum metadata attached on ChangeDetail or schema_info."""
    meta: Dict[str, Any] = {}
    if isinstance(schema_info, dict):
        direction_key = "_paired_v1_fields" if is_v1 else "_paired_v2_fields"
        field_name = change.v1_value if is_v1 else change.v2_value
        if isinstance(field_name, str) and direction_key in schema_info:
            meta = schema_info[direction_key].get(field_name, {}) or {}
    return meta


def _score_field_similarity(
    f1: str,
    meta1: Dict[str, Any],
    f2: str,
    meta2: Dict[str, Any],
) -> float:
    """Computes a domain-agnostic similarity score between two schema fields."""
    t1 = _tokenize_field_name(f1)
    t2 = _tokenize_field_name(f2)
    set1, set2 = set(t1), set(t2)

    type1 = (meta1.get("type") or "").lower()
    type2 = (meta2.get("type") or "").lower()
    numeric_types = {"integer", "int", "number", "float"}
    if type1 and type2 and type1 != type2:
        if not (type1 in numeric_types and type2 in numeric_types):
            return 0.0

    score = 0.0
    # 1. Exact flattened token match (e.g. 'customer_name' vs 'customer.name')
    if t1 and t1 == t2:
        score += 10.0
    elif set1 and set1 == set2:
        score += 8.0

    # 2. Shared enum values (strong semantic match for status/category fields)
    enum1 = set(str(x).lower() for x in (meta1.get("enum") or []))
    enum2 = set(str(x).lower() for x in (meta2.get("enum") or []))
    if enum1 and enum2:
        jaccard = len(enum1 & enum2) / len(enum1 | enum2)
        if jaccard > 0:
            score += 6.0 * jaccard

    # 3. Shared tokens or leaf suffix (e.g. 'order_id' vs 'id', 'order_status' vs 'status')
    overlap = set1 & set2
    if overlap:
        score += 3.0 * (len(overlap) / max(len(set1), len(set2)))
        if t1 and t2 and t1[-1] == t2[-1]:
            score += 2.0

    # 4. General synonym groups (e.g. 'total' <-> 'amount')
    for group in _SYNONYM_GROUPS:
        if (set1 & group) and (set2 & group):
            score += 3.5
            break

    # Minor bonus for identical explicit primitive types
    if type1 and type1 == type2 and score > 0:
        score += 0.5

    return score


def _match_renamed_field_pairs(
    removed_changes: List[ChangeDetail],
    added_changes: List[ChangeDetail],
    v1_schema_info: Dict[str, Any],
    v2_schema_info: Dict[str, Any],
) -> Dict[str, Tuple[str, float]]:
    """Performs greedy 1-to-1 bipartite matching between removed and added fields."""
    candidates: List[Tuple[float, str, str]] = []
    for rem in removed_changes:
        if not isinstance(rem.v1_value, str):
            continue
        meta1 = _extract_field_meta(rem, v1_schema_info, is_v1=True)
        for add in added_changes:
            if not isinstance(add.v2_value, str):
                continue
            meta2 = _extract_field_meta(add, v2_schema_info, is_v1=False)
            score = _score_field_similarity(rem.v1_value, meta1, add.v2_value, meta2)
            if score >= 2.5:
                candidates.append((score, rem.id, add.v2_value))

    candidates.sort(key=lambda x: x[0], reverse=True)
    matched_rem: Dict[str, Tuple[str, float]] = {}
    used_added: set = set()
    for score, rem_id, added_field in candidates:
        if rem_id in matched_rem or added_field in used_added:
            continue
        matched_rem[rem_id] = (added_field, score)
        used_added.add(added_field)
    return matched_rem


def _normalize_versioned_path(path: str) -> str:
    """Strips explicit API version segments (e.g. /v1, /v2) for route pairing."""
    normalized = re.sub(r"/v\d+(?:\.\d+)?(?=/|$)", "", path.strip())
    return normalized or "/"


def _flatten_schema_fields(
    schema: Dict[str, Any],
    prefix: str = "",
) -> Tuple[Dict[str, Dict[str, Any]], set]:
    """Flattens object schemas into dot-separated field maps (e.g. 'customer.name')."""
    fields: Dict[str, Dict[str, Any]] = {}
    required_fields: set = set()
    if not isinstance(schema, dict):
        return fields, required_fields

    # Unwrap top-level array item schema (e.g., GET /orders returning List[Order])
    if schema.get("type") == "array" and isinstance(schema.get("items"), dict):
        return _flatten_schema_fields(schema["items"], prefix=prefix)

    props = schema.get("properties")
    if not isinstance(props, dict):
        return fields, required_fields

    req_list = set(schema.get("required") or [])
    for prop_name, prop_schema in props.items():
        if not isinstance(prop_schema, dict):
            continue
        full_name = f"{prefix}.{prop_name}" if prefix else prop_name
        prop_type = prop_schema.get("type")
        nested_props = prop_schema.get("properties")
        if (prop_type == "object" or isinstance(nested_props, dict)) and isinstance(nested_props, dict):
            sub_fields, sub_req = _flatten_schema_fields(prop_schema, prefix=full_name)
            fields.update(sub_fields)
            if prop_name in req_list:
                required_fields.update(sub_req if sub_req else sub_fields.keys())
        else:
            fields[full_name] = {
                "type": prop_type or "string",
                "enum": prop_schema.get("enum"),
                "required": prop_name in req_list,
            }
            if prop_name in req_list:
                required_fields.add(full_name)
    return fields, required_fields


def _extract_paired_route_changes(
    doc1: Dict[str, Any],
    doc2: Dict[str, Any],
    existing_changes: List[ChangeDetail],
) -> Tuple[List[ChangeDetail], Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Detects version-migrated endpoint pairs (e.g. /api/v1/orders <-> /api/v2/orders)
    and synthesizes field-level ChangeDetail entries for their request & response schemas.
    """
    removed_paths = [c.path for c in existing_changes if c.change_type == "PATH_REMOVED" and c.path]
    added_paths = [c.path for c in existing_changes if c.change_type == "PATH_ADDED" and c.path]

    if not removed_paths or not added_paths:
        return [], {}, {}

    added_by_norm: Dict[str, str] = {}
    for p2 in added_paths:
        added_by_norm[_normalize_versioned_path(p2)] = p2

    paths_v1 = doc1.get("paths", {}) or {}
    paths_v2 = doc2.get("paths", {}) or {}
    http_methods = ("get", "post", "put", "patch", "delete")

    synthetic_changes: List[ChangeDetail] = []
    v1_field_meta: Dict[str, Dict[str, Any]] = {}
    v2_field_meta: Dict[str, Dict[str, Any]] = {}
    seen_field_events = set()
    counter = len(existing_changes)

    def next_chg_id() -> str:
        nonlocal counter
        counter += 1
        return f"CHG-{counter:04d}"

    for p1 in removed_paths:
        norm = _normalize_versioned_path(p1)
        p2 = added_by_norm.get(norm)
        if not p2 or p1 == p2:
            continue

        op_map_1 = paths_v1.get(p1, {}) or {}
        op_map_2 = paths_v2.get(p2, {}) or {}

        for m in http_methods:
            op1 = op_map_1.get(m)
            op2 = op_map_2.get(m)
            if not isinstance(op1, dict) or not isinstance(op2, dict):
                continue

            # 1. Compare Request Body schemas
            req1 = ((op1.get("requestBody") or {}).get("content") or {}).get("application/json", {}).get("schema")
            req2 = ((op2.get("requestBody") or {}).get("content") or {}).get("application/json", {}).get("schema")
            if isinstance(req1, dict) and isinstance(req2, dict):
                f1_map, req1_set = _flatten_schema_fields(req1)
                f2_map, req2_set = _flatten_schema_fields(req2)
                v1_field_meta.update(f1_map)
                v2_field_meta.update(f2_map)

                for fname in sorted(f1_map.keys() - f2_map.keys()):
                    ev = ("req_rem", fname)
                    if ev in seen_field_events:
                        continue
                    seen_field_events.add(ev)
                    synthetic_changes.append(
                        ChangeDetail(
                            id=next_chg_id(),
                            category=ChangeCategory.BREAKING,
                            change_type="REQUEST_BODY_FIELD_REMOVED",
                            path=p2,
                            method=m.upper(),
                            location=f"{m.upper()} {p1}->{p2}.requestBody.schema.properties.{fname}",
                            description=f"Request field '{fname}' from '{p1}' is absent in '{p2}'.",
                            breaking_reason=f"Legacy clients sending '{fname}' will fail or lose data against '{p2}'.",
                            v1_value=fname,
                            v2_value=None,
                        )
                    )

                for fname in sorted(f2_map.keys() - f1_map.keys()):
                    is_req_field = fname in req2_set or f2_map[fname].get("required", False)
                    ctype = "REQUEST_BODY_FIELD_REQUIRED_ADDED" if is_req_field else "REQUEST_BODY_FIELD_OPTIONAL_ADDED"
                    ev = ("req_add", fname)
                    if ev in seen_field_events:
                        continue
                    seen_field_events.add(ev)
                    synthetic_changes.append(
                        ChangeDetail(
                            id=next_chg_id(),
                            category=ChangeCategory.BREAKING if is_req_field else ChangeCategory.NON_BREAKING,
                            change_type=ctype,
                            path=p2,
                            method=m.upper(),
                            location=f"{m.upper()} {p1}->{p2}.requestBody.schema.properties.{fname}",
                            description=f"Request field '{fname}' was added in '{p2}'.",
                            breaking_reason=(
                                f"Legacy clients built for '{p1}' do not send newly required '{fname}'."
                                if is_req_field
                                else None
                            ),
                            v1_value=None,
                            v2_value=fname,
                        )
                    )

            # 2. Compare Success Response schemas (200 / 201)
            for code in ("200", "201"):
                resp1 = (((op1.get("responses") or {}).get(code) or {}).get("content") or {}).get("application/json", {}).get("schema")
                resp2 = (((op2.get("responses") or {}).get(code) or {}).get("content") or {}).get("application/json", {}).get("schema")
                if not (isinstance(resp1, dict) and isinstance(resp2, dict)):
                    continue

                r1_map, _ = _flatten_schema_fields(resp1)
                r2_map, _ = _flatten_schema_fields(resp2)
                v1_field_meta.update(r1_map)
                v2_field_meta.update(r2_map)

                for fname in sorted(r1_map.keys() - r2_map.keys()):
                    ev = ("resp_rem", fname)
                    if ev in seen_field_events:
                        continue
                    seen_field_events.add(ev)
                    synthetic_changes.append(
                        ChangeDetail(
                            id=next_chg_id(),
                            category=ChangeCategory.BREAKING,
                            change_type="RESPONSE_FIELD_REMOVED",
                            path=p2,
                            method=m.upper(),
                            location=f"{m.upper()} {p1}->{p2}.responses['{code}'].schema.properties.{fname}",
                            description=f"Response field '{fname}' from '{p1}' is missing in '{p2}'.",
                            breaking_reason=f"Legacy clients expecting '{fname}' from '{p1}' will fail when reading '{p2}' responses.",
                            v1_value=fname,
                            v2_value=None,
                        )
                    )

                for fname in sorted(r2_map.keys() - r1_map.keys()):
                    ev = ("resp_add", fname)
                    if ev in seen_field_events:
                        continue
                    seen_field_events.add(ev)
                    synthetic_changes.append(
                        ChangeDetail(
                            id=next_chg_id(),
                            category=ChangeCategory.NON_BREAKING,
                            change_type="RESPONSE_FIELD_ADDED",
                            path=p2,
                            method=m.upper(),
                            location=f"{m.upper()} {p1}->{p2}.responses['{code}'].schema.properties.{fname}",
                            description=f"Response field '{fname}' was added in '{p2}'.",
                            breaking_reason=None,
                            v1_value=None,
                            v2_value=fname,
                        )
                    )

    return synthetic_changes, v1_field_meta, v2_field_meta


def generate_heuristic_reasoning(
    changes: List[ChangeDetail],
    v1_schema_info: Dict[str, Any],
    v2_schema_info: Dict[str, Any],
) -> Dict[str, GeminiChangeAnalysis]:
    """Deterministic fallback reasoner to infer suspected renames, type conversions,

    and safe default transformations when Gemini is unavailable.
    """
    results: Dict[str, GeminiChangeAnalysis] = {}

    # Extract removed and added request fields to identify suspected renames/splits
    removed_req_fields = set()
    added_req_fields = set()
    req_removed_changes: List[ChangeDetail] = []
    req_added_changes: List[ChangeDetail] = []
    resp_removed_changes: List[ChangeDetail] = []
    resp_added_changes: List[ChangeDetail] = []

    for c in changes:
        if c.change_type == "REQUEST_BODY_FIELD_REMOVED" and isinstance(c.v1_value, str):
            removed_req_fields.add(c.v1_value)
            req_removed_changes.append(c)
        elif c.change_type in ("REQUEST_BODY_FIELD_REQUIRED_ADDED", "REQUEST_BODY_FIELD_OPTIONAL_ADDED") and isinstance(c.v2_value, str):
            added_req_fields.add(c.v2_value)
            req_added_changes.append(c)
        elif c.change_type == "RESPONSE_FIELD_REMOVED" and isinstance(c.v1_value, str):
            resp_removed_changes.append(c)
        elif c.change_type == "RESPONSE_FIELD_ADDED" and isinstance(c.v2_value, str):
            resp_added_changes.append(c)

    # Precompute general 1-to-1 field rename candidates for request & response directions
    req_rename_matches = _match_renamed_field_pairs(req_removed_changes, req_added_changes, v1_schema_info, v2_schema_info)
    resp_rename_matches = _match_renamed_field_pairs(resp_removed_changes, resp_added_changes, v1_schema_info, v2_schema_info)
    paired_req_added_fields = {pair[0] for pair in req_rename_matches.values()}
    paired_resp_added_fields = {pair[0] for pair in resp_rename_matches.values()}

    for c in changes:
        cid = c.id
        ctype = c.change_type
        loc = c.location

        # Scenario: Field split / rename (e.g. full_name -> first_name + last_name)
        if ctype == "REQUEST_BODY_FIELD_REMOVED" and c.v1_value == "full_name" and {"first_name", "last_name"}.issubset(added_req_fields):
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation="Field 'full_name' was removed from the request schema.",
                impact="Legacy clients sending 'full_name' will have this field rejected or omitted.",
                suspected_rename="Suspected rename/split: 'full_name' appears split into 'first_name' and 'last_name'.",
                suggested_fix="Split 'full_name' into 'first_name' and 'last_name' using whitespace delimiter.",
                can_automate=True,
                transformation_action="split_string",
                from_field="full_name",
                to_fields=["first_name", "last_name"],
            )

        # Scenario: Required added field corresponding to the split (last_name)
        elif ctype == "REQUEST_BODY_FIELD_REQUIRED_ADDED" and c.v2_value == "last_name" and "full_name" in removed_req_fields:
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation="Field 'last_name' is newly required in v2 request body.",
                impact="Old clients omit 'last_name' and will be rejected with HTTP 400/422.",
                suspected_rename="Suspected dependency: derived from baseline 'full_name' attribute.",
                suggested_fix="Populated automatically when splitting 'full_name'.",
                can_automate=True,
                transformation_action="split_string",
                from_field="full_name",
                to_fields=["first_name", "last_name"],
            )

        # Scenario: Generic rename (e.g. name -> full_name)
        elif ctype == "REQUEST_BODY_FIELD_REMOVED" and c.v1_value in ("name", "user_name") and "full_name" in added_req_fields:
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation=f"Legacy property '{c.v1_value}' removed.",
                impact="Target service expects 'full_name'.",
                suspected_rename=f"Suspected rename: '{c.v1_value}' was renamed to 'full_name'.",
                suggested_fix=f"Rename '{c.v1_value}' to 'full_name'.",
                can_automate=True,
                transformation_action="rename_field",
                from_field=str(c.v1_value),
                to_field="full_name",
            )

        # Scenario: General schema-matched request field rename/restructuring (V1 -> V2)
        elif ctype == "REQUEST_BODY_FIELD_REMOVED" and cid in req_rename_matches:
            target_v2_field, _score = req_rename_matches[cid]
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation=f"Request property '{c.v1_value}' was removed/restructured in v2.",
                impact=f"Target v2 contract expects '{target_v2_field}' instead of '{c.v1_value}'.",
                suspected_rename=f"Suspected rename/restructure: v1 '{c.v1_value}' -> v2 '{target_v2_field}'.",
                suggested_fix=f"Rename request field '{c.v1_value}' to '{target_v2_field}'.",
                can_automate=True,
                transformation_action="rename_field",
                from_field=str(c.v1_value),
                to_field=target_v2_field,
            )

        # Paired newly required request field already satisfied by rename rule
        elif ctype in ("REQUEST_BODY_FIELD_REQUIRED_ADDED", "REQUEST_BODY_FIELD_OPTIONAL_ADDED") and c.v2_value in paired_req_added_fields:
            matched_v1 = next((rc.v1_value for rc in req_removed_changes if rc.id in req_rename_matches and req_rename_matches[rc.id][0] == c.v2_value), None)
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation=f"Request field '{c.v2_value}' was added in v2.",
                impact=f"Satisfied automatically by mapping legacy field '{matched_v1}' -> '{c.v2_value}'.",
                suspected_rename=f"Suspected rename target paired with v1 '{matched_v1}'." if matched_v1 else None,
                suggested_fix=f"Populated by renaming '{matched_v1}' to '{c.v2_value}'.",
                can_automate=True,
            )

        # Scenario: General schema-matched response field rename/restructuring (V2 -> V1)
        elif ctype == "RESPONSE_FIELD_REMOVED" and cid in resp_rename_matches:
            source_v2_field, _score = resp_rename_matches[cid]
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation=f"Legacy response field '{c.v1_value}' was replaced by '{source_v2_field}' in v2.",
                impact=f"Legacy clients reading '{c.v1_value}' will receive null/missing field errors unless '{source_v2_field}' is adapted back.",
                suspected_rename=f"Suspected rename/restructure: v2 '{source_v2_field}' -> legacy v1 '{c.v1_value}'.",
                suggested_fix=f"Map response field '{source_v2_field}' back to legacy '{c.v1_value}'.",
                can_automate=True,
                transformation_action="rename_field",
                from_field=source_v2_field,
                to_field=str(c.v1_value),
            )

        # Paired response field addition already mapped back to legacy name
        elif ctype == "RESPONSE_FIELD_ADDED" and c.v2_value in paired_resp_added_fields:
            matched_v1 = next((rc.v1_value for rc in resp_removed_changes if rc.id in resp_rename_matches and resp_rename_matches[rc.id][0] == c.v2_value), None)
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation=f"Response field '{c.v2_value}' was introduced in v2.",
                impact="Compatible addition; also serves as source for legacy compatibility mapping.",
                suspected_rename=f"Suspected rename source for legacy v1 '{matched_v1}'." if matched_v1 else None,
                suggested_fix=f"Mapped back to '{matched_v1}' for legacy v1 consumers.",
                can_automate=True,
            )

        # Scenario: Type migration (e.g. id integer -> string, or age integer -> string)
        elif "TYPE_CHANGED" in ctype:
            target_t = str(c.v2_value) if c.v2_value else "string"
            field_name = loc.split(".")[-2] if "." in loc else "field"
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation=f"Field type changed from {c.v1_value} to {c.v2_value}.",
                impact=f"Clients serializing as {c.v1_value} will fail strict {c.v2_value} validation.",
                suspected_rename=None,
                suggested_fix=f"Convert field value from {c.v1_value} to {c.v2_value}.",
                can_automate=True,
                transformation_action="convert_type",
                from_field=field_name,
                target_type=target_t,
            )

        # Scenario: Required multi-tenancy / system parameter added (tenant_id)
        elif ctype in ("PARAM_REQUIRED_ADDED", "REQUEST_BODY_FIELD_REQUIRED_ADDED") and any(k in loc.lower() for k in ("tenant_id", "client_id", "version", "org_id")):
            param_name = "tenant_id" if "tenant_id" in loc else (c.v2_value if isinstance(c.v2_value, str) else "tenant_id")
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation=f"Required system parameter '{param_name}' was added.",
                impact="Old clients do not supply this value.",
                suspected_rename=None,
                suggested_fix=f"Inject default static identifier ('default') for backward compatibility.",
                can_automate=True,
                transformation_action="set_default",
                to_field=str(param_name),
                default_value="default",
            )

        # Scenario: Missing Personal / PII Information (e.g., required address or phone)
        elif ctype in ("PARAM_REQUIRED_ADDED", "REQUEST_BODY_FIELD_REQUIRED_ADDED") and any(pii in loc.lower() for pii in RESTRICTED_PII_KEYWORDS):
            param_name = c.v2_value if isinstance(c.v2_value, str) else "sensitive_field"
            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation=f"Newly required personal information field '{param_name}' added in v2.",
                impact="Old clients do not possess or send this data.",
                suspected_rename=None,
                suggested_fix="Cannot safely auto-generate personal identity information.",
                can_automate=False,
                missing_information=f"Client application update required to collect user '{param_name}'.",
            )

        # Default analysis: always provide a useful, concrete suggested action for breaking changes
        else:
            is_break = c.category == ChangeCategory.BREAKING
            missing_info: Optional[str] = None
            if not is_break:
                suggestion = "No action required; backward compatible."
            elif ctype == "PATH_REMOVED":
                target_label = c.path or c.v1_value or loc
                suggestion = (
                    f"Restore route alias '{target_label}' in a gateway/proxy or migrate legacy callers "
                    f"to the replacement v2 endpoint."
                )
            elif ctype == "METHOD_REMOVED":
                method_label = (c.method or "HTTP method").upper()
                path_label = c.path or loc
                suggestion = (
                    f"Retain a deprecation handler for {method_label} '{path_label}' or update clients "
                    f"to use a supported v2 operation."
                )
            elif ctype == "RESPONSE_CODE_REMOVED":
                path_label = c.path or loc
                suggestion = (
                    f"Map v2 HTTP status codes back to '{c.v1_value}' in a compatibility proxy on "
                    f"'{path_label}' or update client status checks."
                )
            elif ctype == "REQUEST_BODY_FIELD_REMOVED":
                field_label = c.v1_value or "field"
                suggestion = (
                    f"Drop deprecated request field '{field_label}' before forwarding to v2, or add a "
                    f"manual rename rule if it maps to a new property."
                )
            elif ctype == "RESPONSE_FIELD_REMOVED":
                field_label = c.v1_value or "field"
                suggestion = (
                    f"Supply a derived fallback for '{field_label}' in the response adapter if computable, "
                    f"or update legacy consumers to stop reading '{field_label}'."
                )
            elif ctype in ("PARAM_REQUIRED_ADDED", "REQUEST_BODY_FIELD_REQUIRED_ADDED"):
                field_label = c.v2_value or "parameter"
                suggestion = (
                    f"Update client payloads to supply required '{field_label}', or configure a safe "
                    f"static default value if applicable."
                )
                missing_info = f"Client or configuration input required to supply '{field_label}'."
            else:
                suggestion = (
                    f"Review breaking contract change on '{c.path or loc}' and apply an endpoint-specific "
                    f"adapter rule or client update."
                )

            results[cid] = GeminiChangeAnalysis(
                change_id=cid,
                explanation=c.description,
                impact=c.breaking_reason or "No breaking client impact detected.",
                suspected_rename=None,
                suggested_fix=suggestion,
                can_automate=False,
                missing_information=missing_info,
            )

    return results


# ============================================================================
# 5. Master Orchestrator: End-to-End Analysis & Fix Pipeline
# ============================================================================

def analyze_and_generate_fixes(
    diff_summary: DiffSummary,
    v1_spec_raw: str,
    v2_spec_raw: str,
    sample_request: Optional[Dict[str, Any]] = None,
    target_path: Optional[str] = None,
    target_method: Optional[str] = None,
) -> CompatibilityAnalysisResponse:
    """Orchestrates compatibility evaluation, AI reasoning, transformation generation,

    transformation execution, and payload schema validation.
    """
    items: List[CompatibilityItem] = []
    request_transformations: List[TransformationInstruction] = []

    # Parse specs to extract target schemas for validation
    from diff_engine import OpenAPIDiffEngine
    engine = OpenAPIDiffEngine()
    doc1 = engine.resolve_references(engine.parse_and_validate(v1_spec_raw, "Spec v1"))
    doc2 = engine.resolve_references(engine.parse_and_validate(v2_spec_raw, "Spec v2"))

    # Extract target request body schema from v2 for validation
    v2_paths = doc2.get("paths", {}) or {}
    target_p = target_path or "/users"
    target_m = (target_method or "post").lower()
    if target_p not in v2_paths:
        # Fallback to first path supporting the requested method with a JSON requestBody
        for candidate_p, candidate_ops in v2_paths.items():
            if isinstance(candidate_ops, dict) and isinstance(candidate_ops.get(target_m), dict):
                if "requestBody" in candidate_ops[target_m]:
                    target_p = candidate_p
                    break

    v2_target_schema = (
        v2_paths
        .get(target_p, {})
        .get(target_m, {})
        .get("requestBody", {})
        .get("content", {})
        .get("application/json", {})
        .get("schema", {})
    ) or {}

    v1_schema_info = dict(doc1.get("components", {}).get("schemas", {}) or {})
    v2_schema_info = dict(doc2.get("components", {}).get("schemas", {}) or {})

    # Enrich version-migrated endpoint pairs (e.g., /api/v1/orders -> /api/v2/orders)
    paired_changes, paired_v1_fields, paired_v2_fields = _extract_paired_route_changes(
        doc1, doc2, diff_summary.changes
    )
    all_changes = list(diff_summary.changes) + paired_changes
    if paired_v1_fields:
        v1_schema_info["_paired_v1_fields"] = paired_v1_fields
    if paired_v2_fields:
        v2_schema_info["_paired_v2_fields"] = paired_v2_fields

    # 1. Run Gemini / Heuristic Reasoner on all changes
    ai_analyses, ai_provider = reason_with_gemini(all_changes, v1_schema_info, v2_schema_info)

    # 2. Build Compatibility Items
    for change in all_changes:
        status, reason, can_auto, missing_info = evaluate_change_compatibility(change)
        loc = change.location.lower()
        is_req = "request" in loc or "parameters" in loc or change.change_type.startswith("PARAM_") or change.change_type.startswith("REQUEST_")
        is_resp = "response" in loc or change.change_type.startswith("RESPONSE_")

        ai_item = ai_analyses.get(change.id)
        gemini_exp = ai_item.explanation if ai_item else None
        gemini_impact = ai_item.impact if ai_item else change.breaking_reason
        suspected_rename = ai_item.suspected_rename if ai_item else None
        suggested_fix = ai_item.suggested_fix if ai_item else None

        transformations_for_change: List[TransformationInstruction] = []
        fix_status = FixStatus.NONE
        ai_automated = bool(ai_item and ai_item.can_automate and ai_item.transformation_action)

        if ai_item and ai_item.transformation_action:
            act_type = TransformationActionType(ai_item.transformation_action)
            instr = TransformationInstruction(
                action=act_type,
                from_field=ai_item.from_field,
                to_field=ai_item.to_field,
                from_fields=ai_item.from_fields,
                to_fields=ai_item.to_fields,
                target_type=ai_item.target_type,
                default_value=ai_item.default_value,
                description=ai_item.suggested_fix,
                is_safe=ai_item.can_automate,
            )
            transformations_for_change.append(instr)
            if not is_resp:
                request_transformations.append(instr)
            fix_status = FixStatus.FIX_GENERATED if ai_item.can_automate else FixStatus.MANUAL_INTERVENTION_REQUIRED
        elif ai_item and ai_item.can_automate:
            fix_status = FixStatus.FIX_GENERATED
        elif ai_item and ai_item.missing_information and not ai_item.can_automate:
            fix_status = FixStatus.MANUAL_INTERVENTION_REQUIRED
        elif status == CompatibilityStatus.POTENTIALLY_BREAKING and not can_auto and not (ai_item and ai_item.can_automate) and not (ai_item and ai_item.suggested_fix):
            fix_status = FixStatus.MANUAL_INTERVENTION_REQUIRED

        effective_can_auto = (can_auto and (ai_item.can_automate if ai_item else True)) or ai_automated

        items.append(
            CompatibilityItem(
                change_id=change.id,
                change_type=change.change_type,
                location=change.location,
                path=change.path,
                method=change.method,
                is_request=is_req,
                is_response=is_resp,
                compatibility_status=status,
                compatibility_reason=reason,
                can_automate_fix=effective_can_auto,
                missing_information=None if effective_can_auto else (missing_info or (ai_item.missing_information if ai_item else None)),
                gemini_explanation=gemini_exp,
                gemini_impact=gemini_impact,
                suspected_rename=suspected_rename,
                suggested_fix=suggested_fix,
                suggested_transformations=transformations_for_change,
                fix_status=fix_status,
            )
        )

    # 3. Apply Transformations to Sample Request Payload (if provided or default sample)
    effective_sample = sample_request
    if effective_sample is None and "CreateUserRequest" in str(v1_spec_raw):
        # Default baseline sample for User service demo
        effective_sample = {
            "full_name": "Jane Doe",
            "email": "jane.doe@example.com",
            "age": 28,
        }

    transformed_payload = None
    validation_report = None

    if effective_sample is not None and request_transformations:
        transformed_payload, _ = apply_transformations(effective_sample, request_transformations)
        if v2_target_schema:
            validation_report = validate_payload_against_schema(transformed_payload, v2_target_schema)

            # Update item statuses to FIX_VALIDATED if validation passed
            if validation_report.is_valid:
                for itm in items:
                    if itm.fix_status == FixStatus.FIX_GENERATED and not itm.is_response:
                        itm.fix_status = FixStatus.FIX_VALIDATED

    # 4. Compute Counts & Summary
    comp_cnt = sum(1 for i in items if i.compatibility_status == CompatibilityStatus.COMPATIBLE)
    pot_cnt = sum(1 for i in items if i.compatibility_status == CompatibilityStatus.POTENTIALLY_BREAKING)
    incomp_cnt = sum(1 for i in items if i.compatibility_status == CompatibilityStatus.INCOMPATIBLE)
    inconc_cnt = sum(1 for i in items if i.compatibility_status == CompatibilityStatus.INCONCLUSIVE)

    fix_gen_cnt = sum(1 for i in items if i.fix_status == FixStatus.FIX_GENERATED)
    fix_val_cnt = sum(1 for i in items if i.fix_status == FixStatus.FIX_VALIDATED)
    manual_cnt = sum(1 for i in items if i.fix_status == FixStatus.MANUAL_INTERVENTION_REQUIRED)

    overall_status = CompatibilityStatus.COMPATIBLE
    if incomp_cnt > 0:
        overall_status = CompatibilityStatus.INCOMPATIBLE
    elif pot_cnt > 0:
        overall_status = CompatibilityStatus.POTENTIALLY_BREAKING
    elif inconc_cnt > 0:
        overall_status = CompatibilityStatus.INCONCLUSIVE

    summary_msg = (
        f"Compatibility Analysis: {comp_cnt} compatible, {pot_cnt} potentially breaking, "
        f"{incomp_cnt} incompatible changes. {fix_gen_cnt + fix_val_cnt} fix(es) generated."
    )

    return CompatibilityAnalysisResponse(
        total_changes=len(items),
        compatible_count=comp_cnt,
        potentially_breaking_count=pot_cnt,
        incompatible_count=incomp_cnt,
        inconclusive_count=inconc_cnt,
        fixes_generated_count=fix_gen_cnt,
        fixes_validated_count=fix_val_cnt,
        manual_intervention_count=manual_cnt,
        overall_compatibility=overall_status,
        summary_message=summary_msg,
        items=items,
        sample_request_original=effective_sample,
        sample_request_transformed=transformed_payload,
        payload_validation=validation_report,
        ai_provider=ai_provider,
    )

