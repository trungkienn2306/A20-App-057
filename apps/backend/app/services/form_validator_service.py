"""
Form validation service — Ground Truth §6.2.

Validates submitted E-Form data against the DocumentType's form_schema.
Uses JSON Schema Draft-7 semantics: required fields, type checking, enum values.

All validation is performed server-side — client-side validation is UX only.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.services.auth_guard import ValidationException


def validate_form_data(
    form_data: Dict[str, Any],
    form_schema: Optional[Dict[str, Any]],
) -> None:
    """
    Validate form_data against the document type's form_schema.

    Supported schema formats:

    1) Legacy format (subset of JSON Schema):
    {
        "fields": [
            {
                "name": "student_id",
                "type": "string",
                "required": true,
                "label": "Mã sinh viên"
            },
            {
                "name": "semester",
                "type": "string",
                "required": true,
                "enum": ["2024-1", "2024-2", "2025-1"],
                "label": "Học kỳ"
            },
            {
                "name": "gpa",
                "type": "number",
                "required": false,
                "label": "GPA"
            }
        ]
    }

    2) Dynamic Form Builder format:
    {
        "fields": [
            {
                "id": "full_name",
                "type": "SHORT_TEXT",
                "required": true,
                "label": "Họ và tên",
                "options": ["..."]  # for choice fields
            }
        ]
    }

    Raises:
        ValidationException: when any required field is missing, type mismatch
                             is detected, or an enum constraint is violated.
    """
    schema_obj = form_schema
    if schema_obj is not None and hasattr(schema_obj, "model_dump"):
        schema_obj = schema_obj.model_dump()

    if not schema_obj:
        # No schema defined — accept any data (permissive mode)
        return

    fields: List[Dict[str, Any]] = schema_obj.get("fields", [])
    if not fields:
        return

    errors: List[str] = []

    for field_def in fields:
        name: str = field_def.get("name") or field_def.get("id") or ""
        if not name:
            continue

        required: bool = field_def.get("required", False)
        raw_type = field_def.get("type", "string")
        field_type: str = _normalize_field_type(raw_type)
        if isinstance(raw_type, str) and raw_type.upper() == "FILE_UPLOAD":
            field_type = "array" if field_def.get("allow_multiple", False) else "string"
        enum_values: Optional[List[Any]] = field_def.get("enum") or field_def.get("options")
        label: str = field_def.get("label", name)

        value = form_data.get(name)

        # Required check
        if required and (value is None or value == ""):
            errors.append(f"Trường '{label}' là bắt buộc.")
            continue  # Skip further checks for missing required fields

        # Optional field with no value — skip type/enum checks
        if value is None:
            continue

        # Type check
        type_error = _check_type(value, field_type, label)
        if type_error:
            errors.append(type_error)
            continue

        # Enum constraint
        if enum_values is not None and value not in enum_values:
            readable_options = ", ".join(str(v) for v in enum_values)
            errors.append(
                f"Trường '{label}' phải là một trong: {readable_options}. "
                f"Nhận được: '{value}'."
            )

    if errors:
        raise ValidationException(
            error_code="VALIDATION_FORM_DATA_INVALID",
            message="Dữ liệu biểu mẫu không hợp lệ: " + " | ".join(errors),
        )


def _check_type(value: Any, field_type: str, label: str) -> Optional[str]:
    """
    Return an error string if `value` does not match `field_type`, else None.

    Supported types: string, number, integer, boolean, array, object.
    """
    type_map: Dict[str, type | tuple] = {
        "string": str,
        "number": (int, float),
        "integer": int,
        "boolean": bool,
        "array": list,
        "object": dict,
    }
    expected = type_map.get(field_type)
    if expected is None:
        return None  # Unknown type — skip check

    # Special case: booleans are ints in Python, exclude bool when checking int/number
    if field_type in ("number", "integer") and isinstance(value, bool):
        return f"Trường '{label}' phải là số, không phải boolean."

    if not isinstance(value, expected):
        return (
            f"Trường '{label}' phải có kiểu {field_type}, "
            f"nhận được {type(value).__name__}."
        )
    return None


def _normalize_field_type(raw_type: Any) -> str:
    """
    Normalize form builder types to JSON-like primitive types used by validator.
    """
    if not isinstance(raw_type, str):
        return "string"

    mapped = {
        "SHORT_TEXT": "string",
        "PARAGRAPH": "string",
        "SINGLE_CHOICE": "string",
        "DROPDOWN": "string",
        "DATE": "string",
        "EMAIL": "string",
        "NUMBER": "number",
        "SCALE": "number",
        "MULTI_CHOICE": "array",
        "FILE_UPLOAD": "string",
    }
    upper = raw_type.upper()
    return mapped.get(upper, raw_type.lower())
