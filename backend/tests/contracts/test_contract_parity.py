from __future__ import annotations

import inspect
import re
from pathlib import Path
from types import UnionType
from typing import Annotated, Literal, Union, get_args, get_origin, get_type_hints

from pydantic import BaseModel

import app.contracts as contracts_pkg
from app.contracts import common, events, location, telemetry

BACKEND_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_CONTRACTS_DIR = BACKEND_ROOT.parent / "frontend" / "src" / "contracts"
FRONTEND_ROOT = BACKEND_ROOT.parent / "frontend"


def _is_nullable_annotation(annotation: object) -> bool:
    origin = get_origin(annotation)
    if origin is Annotated:
        return _is_nullable_annotation(get_args(annotation)[0])
    if origin in (Union, UnionType):
        return any(
            arg is type(None) or _is_nullable_annotation(arg) for arg in get_args(annotation)
        )
    return annotation is type(None)


def _collect_backend_models_and_literals() -> tuple[
    dict[str, type[BaseModel]], dict[str, tuple[str, ...]]
]:
    models: dict[str, type[BaseModel]] = {}
    literals: dict[str, tuple[str, ...]] = {}

    for module in (common, location, telemetry, events):
        for name, obj in vars(module).items():
            if name.startswith("_"):
                continue
            if (
                isinstance(obj, type)
                and issubclass(obj, BaseModel)
                and obj is not BaseModel
                and obj.__name__ != "ContractModel"
                and obj.__module__ == module.__name__
            ):
                models[name] = obj
            elif get_origin(obj) is Literal:
                args = get_args(obj)
                if all(isinstance(a, str) for a in args):
                    literals[name] = tuple(args)

    return models, literals


def _parse_ts_contracts() -> tuple[
    dict[str, dict[str, tuple[bool, str]]], dict[str, tuple[str, ...]]
]:
    interfaces: dict[str, dict[str, tuple[bool, str]]] = {}
    type_unions: dict[str, tuple[str, ...]] = {}

    interface_re = re.compile(
        r"export\s+interface\s+([A-Za-z0-9_]+)\s*\{([^}]*)\}",
        re.MULTILINE | re.DOTALL,
    )
    field_re = re.compile(r"^\s*([A-Za-z0-9_]+)(\??)\s*:\s*(.+?);?\s*$")
    type_re = re.compile(
        r"export\s+type\s+([A-Za-z0-9_]+)\s*=\s*([^;]+);",
        re.MULTILINE | re.DOTALL,
    )
    literal_str_re = re.compile(r'"([^"]+)"')

    for ts_file in ("common.ts", "location.ts", "telemetry.ts", "events.ts"):
        content = (FRONTEND_CONTRACTS_DIR / ts_file).read_text(encoding="utf-8")

        for match in interface_re.finditer(content):
            iface_name, body = match.group(1), match.group(2)
            fields: dict[str, tuple[bool, str]] = {}
            for raw_line in body.splitlines():
                line = raw_line.strip()
                if not line or line.startswith("//"):
                    continue
                fmatch = field_re.match(line)
                assert fmatch is not None, f"Unparseable TS interface line in {ts_file}: {line}"
                fname, optional_q, ftype = fmatch.group(1), fmatch.group(2), fmatch.group(3)
                fields[fname] = (optional_q == "?", ftype.rstrip(";").strip())
            interfaces[iface_name] = fields

        for match in type_re.finditer(content):
            tname, texpr = match.group(1), match.group(2).strip()
            # Only collect pure string-literal unions (each branch is quoted)
            parts = [p.strip() for p in texpr.split("|") if p.strip()]
            if parts and all(literal_str_re.fullmatch(p) for p in parts):
                type_unions[tname] = tuple(literal_str_re.findall(" ".join(parts)))

    return interfaces, type_unions


def test_all_backend_and_frontend_contract_models_have_1_to_1_parity() -> None:
    backend_models, backend_literals = _collect_backend_models_and_literals()
    ts_interfaces, ts_unions = _parse_ts_contracts()

    assert set(backend_models.keys()) == set(ts_interfaces.keys()), (
        f"Model/Interface mismatch. "
        f"Only in BE: {set(backend_models) - set(ts_interfaces)}; "
        f"Only in FE: {set(ts_interfaces) - set(backend_models)}"
    )

    for lit_name, lit_values in backend_literals.items():
        assert lit_name in ts_unions, f"Missing TS union for {lit_name}"
        assert set(lit_values) == set(ts_unions[lit_name]), (
            f"Literal values mismatch for {lit_name}: BE={lit_values} vs FE={ts_unions[lit_name]}"
        )

    for model_name, model_cls in backend_models.items():
        ts_fields = ts_interfaces[model_name]
        be_fields = model_cls.model_fields
        assert set(be_fields.keys()) == set(ts_fields.keys()), (
            f"Fields mismatch in {model_name}: "
            f"BE-only={set(be_fields) - set(ts_fields)}, "
            f"FE-only={set(ts_fields) - set(be_fields)}"
        )

        hints = get_type_hints(model_cls, include_extras=True)
        for field_name, field_info in be_fields.items():
            ts_is_optional, ts_type = ts_fields[field_name]
            be_nullable = _is_nullable_annotation(hints[field_name])
            be_required = field_info.is_required()

            ts_has_null = bool(re.search(r"\bnull\b", ts_type))
            assert be_nullable == ts_has_null, (
                f"Nullability mismatch on {model_name}.{field_name}: "
                f"BE nullable={be_nullable}, TS type='{ts_type}'"
            )

            if be_required:
                assert not ts_is_optional, (
                    f"Required BE field {model_name}.{field_name} must not be optional in TS"
                )
            else:
                assert ts_is_optional, (
                    f"Optional BE field {model_name}.{field_name} should be optional in TS"
                )


def test_contract_barrels_export_all_modules() -> None:
    index_ts = (FRONTEND_CONTRACTS_DIR / "index.ts").read_text(encoding="utf-8")
    for module_name in ("common", "location", "telemetry", "events"):
        assert f'export * from "./{module_name}";' in index_ts

    backend_models, backend_literals = _collect_backend_models_and_literals()
    exported = set(contracts_pkg.__all__)
    for name in (*backend_models.keys(), *backend_literals.keys()):
        assert name in exported, f"{name} missing from app.contracts.__all__"


def test_core_contracts_and_frontend_shell_have_no_drone_only_assumptions() -> None:
    forbidden_tokens = ("drone_id", "mavlink", "flight_mode", "rotor_rpm", "battery_cells")
    for module in (common, location, telemetry, events):
        src = inspect.getsource(module).lower()
        for token in forbidden_tokens:
            assert token not in src, (
                f"Forbidden hardware/drone token '{token}' in {module.__name__}"
            )

    index_html = (FRONTEND_ROOT / "index.html").read_text(encoding="utf-8").lower()
    assert "http://" not in index_html
    assert "https://" not in index_html

    app_tsx = (FRONTEND_ROOT / "src" / "app" / "App.tsx").read_text(encoding="utf-8").lower()
    assert "drone" not in app_tsx
