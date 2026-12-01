"""Tests for the general customs spreadsheet parser."""
import pytest
from datawave.engine.spreadsheet_parser import (
    consolidate_operation_from_spreadsheet,
    parse_csv_spreadsheet,
)


def test_parse_standard_comma_csv():
    csv_content = """ncm,description,quantity,unit_value_usd,total_value_usd,bl_gross_weight_kg,packing_gross_weight_kg,incoterm,discharge_port
2204.21.00,Fine Red Wine,1200,57.08,68500.0,14500.0,14150.0,FOB,Santos
"""
    items = parse_csv_spreadsheet(csv_content)
    assert len(items) == 1
    item = items[0]
    assert item.ncm == "2204.21.00"
    assert item.bl_gross_weight_kg == 14500.0
    assert item.packing_gross_weight_kg == 14150.0
    assert item.discharge_port == "Santos"

    op, discrepancies = consolidate_operation_from_spreadsheet(items)
    assert op.batch_value_usd == 68500.0
    assert len(discrepancies) == 1
    assert "difference of 350.0 kg" in discrepancies[0] or "350" in discrepancies[0]


def test_parse_brazilian_semicolon_csv():
    csv_content = """Classificação Fiscal;Descrição Mercadoria;Quantidade;Preço Unitário;Valor Total;Peso BL;Peso PL;Termo Venda;Porto Destino;ATT_14200
8481.80.95;Industrial Control Valves;10;6850,00;68500,00;14.500,0;14.050,0;FOB;Santos;07
"""
    items = parse_csv_spreadsheet(csv_content)
    assert len(items) == 1
    item = items[0]
    assert item.ncm == "8481.80.95"
    assert item.bl_gross_weight_kg == 14500.0
    assert item.packing_gross_weight_kg == 14050.0
    assert item.declared_attributes.get("ATT_14200") == "07"

    op, discrepancies = consolidate_operation_from_spreadsheet(items)
    assert op.batch_value_usd == 68500.0
    assert len(discrepancies) == 1
    assert "450" in discrepancies[0]


def test_consolidate_empty_operation_raises_error():
    with pytest.raises(ValueError, match="no valid items"):
        consolidate_operation_from_spreadsheet([])


def test_parse_csv_with_full_route_and_destination():
    csv_content = """ncm,description,quantity,total_value_usd,bl_gross_weight_kg,packing_gross_weight_kg,origin,discharge_port,final_destination
3808.93.29,Glyphosate Herbicide,500,128500.0,24000.0,24000.0,China (Qingdao),Santos,Anapolis/GO (DAA)
"""
    items = parse_csv_spreadsheet(csv_content)
    assert len(items) == 1
    assert items[0].origin == "China (Qingdao)"
    assert items[0].final_destination == "Anapolis/GO (DAA)"

    op, discrepancies = consolidate_operation_from_spreadsheet(items)
    assert op.origin == "China (Qingdao)"
    assert op.final_destination == "Anapolis/GO (DAA)"
    assert "China (Qingdao)" in op.full_route
    assert "Santos/SP" in op.full_route
    assert "Anapolis/GO (DAA)" in op.full_route
