"""General customs spreadsheet parser and normalizer.

Ingests spreadsheets in CSV, TSV, or JSON format submitted by customs brokers,
normalizes heterogeneous column naming conventions, and consolidates operations
and document discrepancies for auditing by the DataWave Logcomex Agent.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from datawave.schemas import CustomsSpreadsheetItem, ExtractedOperation

logger = logging.getLogger(__name__)

# Common header synonyms in foreign trade spreadsheets (Portuguese & English)
COLUMN_MAP: Dict[str, List[str]] = {
    "ncm": ["ncm", "classificacao_fiscal", "sh", "codigo_ncm", "ncm_code", "posicao_fiscal"],
    "description": ["descricao", "mercadoria", "descricao_mercadoria", "item", "produto", "description", "goods_description"],
    "quantity": ["quantidade", "qtd", "qtde", "quantity", "volume_unidades", "volume"],
    "unit_of_measure": ["unidade", "unidade_medida", "uom", "un", "unit", "unit_of_measure"],
    "unit_value_usd": ["valor_unitario_usd", "valor_unitario", "preco_unitario", "unit_price", "unit_value_usd"],
    "total_value_usd": ["valor_total_usd", "valor_total", "valor_fob", "fob_usd", "valor_aduaneiro_usd", "total_usd", "fob", "valor_lote_usd", "total_value_usd", "batch_value_usd"],
    "net_weight_kg": ["peso_liquido_kg", "peso_liquido", "net_weight", "net_weight_kg", "liquid_weight"],
    "bl_gross_weight_kg": ["peso_bruto_bl_kg", "peso_bruto_bl", "peso_bl", "bl_gross_weight", "bl_weight", "peso_conhecimento", "peso_bruto_conhecimento", "gross_weight_bl", "bl_gross_weight_kg"],
    "packing_gross_weight_kg": ["peso_bruto_packing_kg", "peso_bruto_packing", "peso_packing", "peso_pl", "pl_gross_weight", "packing_weight", "peso_romaneio", "gross_weight_pl", "packing_gross_weight_kg"],
    "incoterm": ["incoterm", "termo_venda", "condicao_venda", "terms"],
    "discharge_port": ["porto", "porto_descarga", "porto_destino", "port_of_discharge", "pod", "recinto", "discharge_port"],
    "origin": ["origem", "pais_origem", "pais_procedencia", "procedencia", "country_of_origin", "origin", "procedencia_pais"],
    "loading_port": ["porto_embarque", "pol", "port_of_loading", "porto_origem", "loading_port"],
    "final_destination": ["destino_final", "destino", "cidade_destino", "uf_destino", "final_destination", "destination", "recinto_destino", "planta_destino"],
    "consignee": ["consignatario", "importador", "consignee", "comprador", "empresa_importadora"],
    "carrier": ["armador", "carrier", "shipping_line", "transportador_maritimo"],
    "container_type": ["tipo_conteiner", "container_type", "equipamento", "tipo_equipamento"],
    "free_time_days": ["free_time", "free_time_dias", "free_time_days", "freetime", "dias_free_time", "demurrage_free_time"],
    "notes": ["observacoes", "obs", "notes", "comentarios"],
}


def _normalize_key(key: str) -> str:
    """Strips accents, spaces, and special characters for flexible matching."""
    clean_key = key.strip().lower()
    clean_key = re.sub(r"[áàãâä]", "a", clean_key)
    clean_key = re.sub(r"[éèêë]", "e", clean_key)
    clean_key = re.sub(r"[íìîï]", "i", clean_key)
    clean_key = re.sub(r"[óòõôö]", "o", clean_key)
    clean_key = re.sub(r"[úùûü]", "u", clean_key)
    clean_key = re.sub(r"[ç]", "c", clean_key)
    clean_key = re.sub(r"[^\w\s]", "_", clean_key)
    return re.sub(r"\s+", "_", clean_key).strip("_")


def _parse_float(value: Any, default: Optional[float] = 0.0) -> Optional[float]:
    """Parses Brazilian (1.234,56) or international (1,234.56) numeric strings."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s:
        return default
    s = s.replace("US$", "").replace("USD", "").replace("R$", "").replace("BRL", "").replace("$", "").replace("kg", "").replace("KG", "").strip()
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return default


def normalize_spreadsheet_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Maps a row's columns to the canonical CustomsSpreadsheetItem dictionary."""
    row_norm = {_normalize_key(k): v for k, v in row.items()}
    final_data: Dict[str, Any] = {}

    for std_field, synonyms in COLUMN_MAP.items():
        for syn in synonyms:
            syn_norm = _normalize_key(syn)
            if syn_norm in row_norm:
                final_data[std_field] = row_norm[syn_norm]
                break

    # Handle declared attributes (any column starting with att_, atributo_, or attribute_)
    attributes: Dict[str, str] = {}
    for k, v in row_norm.items():
        if (k.startswith("att_") or k.startswith("atributo_") or k.startswith("attribute_")) and v is not None and str(v).strip():
            att_code = k.upper().replace("ATRIBUTO_", "ATT_").replace("ATTRIBUTE_", "ATT_")
            attributes[att_code] = str(v).strip()
    final_data["declared_attributes"] = attributes

    return final_data


def parse_csv_spreadsheet(content_or_path: Union[str, Path]) -> List[CustomsSpreadsheetItem]:
    """Reads CSV from a file or text string with delimiter auto-detection (, or ;)."""
    if isinstance(content_or_path, Path) or (isinstance(content_or_path, str) and "\n" not in content_or_path and Path(content_or_path).is_file()):
        path = Path(content_or_path)
        text = path.read_text(encoding="utf-8-sig")
    else:
        text = str(content_or_path)

    first_line = text.splitlines()[0] if text.splitlines() else ""
    delimiter = ";" if ";" in first_line and first_line.count(";") > first_line.count(",") else ","

    f = io.StringIO(text)
    reader = csv.DictReader(f, delimiter=delimiter)

    items: List[CustomsSpreadsheetItem] = []
    for row in reader:
        norm = normalize_spreadsheet_row(row)
        ncm = str(norm.get("ncm", "0000.00.00")).strip()
        description = str(norm.get("description", "Unspecified merchandise")).strip()

        qty = _parse_float(norm.get("quantity"), 1.0) or 1.0
        v_unit = _parse_float(norm.get("unit_value_usd"), 0.0) or 0.0
        v_tot = _parse_float(norm.get("total_value_usd"), 0.0) or 0.0
        if v_tot == 0.0 and v_unit > 0.0 and qty > 0.0:
            v_tot = v_unit * qty

        p_net = _parse_float(norm.get("net_weight_kg"), None) if norm.get("net_weight_kg") is not None else None
        p_bl = _parse_float(norm.get("bl_gross_weight_kg"), None) if norm.get("bl_gross_weight_kg") is not None else None
        p_pl = _parse_float(norm.get("packing_gross_weight_kg"), None) if norm.get("packing_gross_weight_kg") is not None else None

        free_time_raw = norm.get("free_time_days")
        free_time = int(_parse_float(free_time_raw, 5.0) or 5) if free_time_raw is not None else 5

        item = CustomsSpreadsheetItem(
            ncm=ncm,
            description=description,
            quantity=qty,
            unit_of_measure=str(norm.get("unit_of_measure", "UN")).strip(),
            unit_value_usd=v_unit,
            total_value_usd=v_tot,
            net_weight_kg=p_net,
            bl_gross_weight_kg=p_bl,
            packing_gross_weight_kg=p_pl,
            incoterm=str(norm.get("incoterm", "FOB")).strip().upper(),
            discharge_port=str(norm.get("discharge_port", "Santos")).strip(),
            origin=str(norm.get("origin")).strip() if norm.get("origin") else None,
            loading_port=str(norm.get("loading_port")).strip() if norm.get("loading_port") else None,
            final_destination=str(norm.get("final_destination")).strip() if norm.get("final_destination") else None,
            consignee=str(norm.get("consignee")).strip() if norm.get("consignee") else None,
            carrier=str(norm.get("carrier")).strip() if norm.get("carrier") else None,
            container_type=str(norm.get("container_type", "40HC")).strip(),
            free_time_days=free_time,
            declared_attributes=norm.get("declared_attributes", {}),
            notes=str(norm.get("notes")).strip() if norm.get("notes") else None,
        )
        items.append(item)

    return items


def consolidate_operation_from_spreadsheet(items: List[CustomsSpreadsheetItem]) -> Tuple[ExtractedOperation, List[str]]:
    """Consolidates a list of items into an ExtractedOperation with pre-audited document discrepancies."""
    if not items:
        raise ValueError("The spreadsheet contains no valid items to process.")

    first = items[0]
    primary_ncm = first.ncm
    primary_description = first.description
    discharge_port = first.discharge_port or "Santos"
    carrier = first.carrier or "Maersk"
    container_type = first.container_type or "40HC"

    total_value_usd = sum(item.total_value_usd for item in items)
    container_count = max(1, len(set(getattr(item, "container_type", "40HC") for item in items)))

    # Resolve origin and final destination
    resolved_origin = first.origin or first.loading_port or "International Origin"
    loading_port = first.loading_port or (first.origin if first.origin else None)
    final_destination = first.final_destination or first.consignee or "Domestic Destination"
    port_fmt = "Santos/SP" if "santos" in discharge_port.lower() else discharge_port
    formatted_route = f"{resolved_origin} → {port_fmt} → {final_destination}"

    discrepancies: List[str] = []

    # Cross-audit weights on each item
    for idx, item in enumerate(items, 1):
        if item.bl_gross_weight_kg is not None and item.packing_gross_weight_kg is not None:
            weight_diff = abs(item.bl_gross_weight_kg - item.packing_gross_weight_kg)
            if weight_diff > 0.01:
                discrepancies.append(
                    f"Gross weight discrepancy on item {idx} ({item.description}): "
                    f"BL states {item.bl_gross_weight_kg:,.1f} kg, whereas Packing List states {item.packing_gross_weight_kg:,.1f} kg "
                    f"(difference of {weight_diff:,.1f} kg)."
                )

        # Incoterm discrepancy
        if item.incoterm and item.incoterm not in ("FOB", "CIF", "CFR", "EXW", "FCA", "CPT", "CIP", "DAP", "DPU", "DDP"):
            discrepancies.append(f"Irregular or unapproved Incoterm on item {idx}: '{item.incoterm}'")

    op = ExtractedOperation(
        ncm=primary_ncm,
        description=primary_description if len(items) == 1 else f"{primary_description} (+ {len(items) - 1} additional items)",
        batch_value_usd=round(total_value_usd, 2),
        container_count=container_count,
        container_type=container_type,
        incoterm=first.incoterm or "FOB",
        loading_port=loading_port,
        discharge_port=discharge_port,
        carrier=carrier,
        origin=resolved_origin,
        final_destination=final_destination,
        full_route=formatted_route,
        discrepancies=discrepancies,
    )

    return op, discrepancies
