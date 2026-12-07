from __future__ import annotations
from decimal import Decimal
import pytest

from handler import (
    execute_action,
    handle_webhook,
    validate_cnpj,
    calculate_mdr_and_anticipation,
    calculate_federal_retentions,
    compute_crc16_ccitt,
    _to_decimal
)


def test_calcular_split_liquido_default() -> None:
    """Test default sample payload on primary action calcular_split_liquido."""
    payload = {
        "valor_bruto": 2500.0,
        "taxa_asaas_percentual": 1.99,
        "antecipacao_solicitada": True,
        "aliquota_iss_municipio": 5.0,
        "reter_impostos_federais": True,
        "wallet_destino_id": "wal_998877665544"
    }
    tenant_ctx = {"tenant_id": "tenant_flapp", "access_token": "token_xyz"}

    result = execute_action("calcular_split_liquido", payload, tenant_ctx)

    assert result["status"] == "success"
    assert result["action"] == "calcular_split_liquido"
    assert "timestamp" in result

    summary = result["input_summary"]
    assert summary["valor_bruto"] == 2500.0
    assert summary["taxa_asaas_percentual"] == 1.99
    assert summary["antecipacao_solicitada"] is True
    assert summary["wallet_destino_id"] == "wal_998877665544"

    waterfall = result["waterfall_calculation"]
    # 2500 * 1.99 / 100 = 49.75 MDR
    # 2500 * 1.99 / 100 = 49.75 Anticipation (default monthly 1.99%)
    # Net total = 2500 - 49.75 - 49.75 = 2400.50
    # Marketplace commission (10% of 2500) = 250.00
    # Partner net payout = 2400.50 - 250.00 = 2150.50
    assert waterfall["taxa_mdr_asaas"] == 49.75
    assert waterfall["taxa_antecipacao"] == 49.75
    assert waterfall["valor_liquido_total"] == 2400.50
    assert waterfall["marketplace_commission"] == 250.00
    assert waterfall["partner_net_payout"] == 2150.50

    asaas_ready = result["asaas_payload_ready"]
    assert asaas_ready["walletId"] == "wal_998877665544"
    assert asaas_ready["fixedValue"] == 2150.50
    assert "Split automático" in asaas_ready["description"]


def test_secondary_actions_and_edge_cases() -> None:
    """Test secondary actions (auditar_retencoes_fiscais, sincronizar_webhook_asaas) and CNPJ validation."""
    # Test valid and invalid CNPJ validation helper
    # Standard valid CNPJ pattern test
    assert validate_cnpj("12345678000195") is True
    assert validate_cnpj("00.000.000/0001-00") is False  # all zeros
    assert validate_cnpj("11111111111111") is False    # repeated digits

    # Test auditar_retencoes_fiscais
    payload_audit = {
        "valor_bruto": 10000.0,
        "aliquota_iss_municipio": 3.0,
        "reter_impostos_federais": True,
        "prestador_cnpj": "12345678000195"
    }
    tenant_ctx = {"tenant_id": "tenant_flapp"}
    
    res_audit = execute_action("auditar_retencoes_fiscais", payload_audit, tenant_ctx)
    assert res_audit["status"] == "success"
    assert res_audit["action"] == "auditar_retencoes_fiscais"
    assert res_audit["prestador"]["cnpj_valido"] is True
    
    detalhes = res_audit["auditoria_fiscal"]["detalhes"]
    # ISS: 10000 * 3.0 / 100 = 300.00
    # IRRF: 10000 * 1.5 / 100 = 150.00
    # CSLL: 10000 * 1.0 / 100 = 100.00
    # PIS: 10000 * 0.65 / 100 = 65.00
    # COFINS: 10000 * 3.0 / 100 = 300.00
    # Total = 300 + 150 + 100 + 65 + 300 = 915.00
    assert detalhes["iss"] == 300.00
    assert detalhes["irrf"] == 150.00
    assert detalhes["csll"] == 100.00
    assert detalhes["pis"] == 65.00
    assert detalhes["cofins"] == 300.00
    assert detalhes["total_retencoes"] == 915.00
    assert detalhes["valor_liquido_fiscal"] == 9085.00

    # Test sincronizar_webhook_asaas
    payload_sync = {
        "event": "PAYMENT_CREATED",
        "payment_id": "pay_123456789"
    }
    res_sync = execute_action("sincronizar_webhook_asaas", payload_sync, {"access_token": "valid_token"})
    assert res_sync["status"] == "success"
    assert res_sync["action"] == "sincronizar_webhook_asaas"
    assert res_sync["event_processed"] == "PAYMENT_CREATED"
    assert res_sync["sync_details"]["api_status"] == "live_token_verified"


def test_handle_webhook_integration() -> None:
    """Test handle_webhook(...) with realistic asaas webhook event payloads verifying handled is True."""
    event_type = "PAYMENT_RECEIVED"
    payload = {
        "valor_bruto": 5000.0,
        "taxa_asaas_percentual": 2.0,
        "antecipacao_solicitada": False,
        "payment_id": "pay_webhook_999"
    }
    tenant_ctx = {"tenant_id": "flapp_store_tenant"}

    webhook_response = handle_webhook(event_type, payload, tenant_ctx)

    assert webhook_response["handled"] is True
    assert webhook_response["event_type"] == "PAYMENT_RECEIVED"
    assert webhook_response["normalized_event"] == "PAYMENT_RECEIVED"
    assert webhook_response["tenant_id"] == "flapp_store_tenant"
    assert "timestamp" in webhook_response
    
    exec_res = webhook_response["execution_result"]
    assert exec_res["status"] == "success"
    assert exec_res["action"] == "calcular_split_liquido"
    assert exec_res["input_summary"]["valor_bruto"] == 5000.0

    # Test invoice webhook routing to audit
    invoice_response = handle_webhook("invoice.payment_failed", {"valor_bruto": 1200.0}, tenant_ctx)
    assert invoice_response["handled"] is True
    assert invoice_response["execution_result"]["action"] == "auditar_retencoes_fiscais"


def test_boundary_zero_invalid_resilience() -> None:
    """Test boundary, zero, and invalid value resilience across core helpers and handlers."""
    # Decimal conversion edge cases
    assert _to_decimal(None) == Decimal("0.00")
    assert _to_decimal("invalid_string") == Decimal("0.00")
    assert _to_decimal(Decimal("10.555")) == Decimal("10.56")

    # MDR and anticipation without anticipation
    mdr, ant, net = calculate_mdr_and_anticipation(
        valor_bruto=Decimal("1000.00"),
        taxa_asaas_percentual=Decimal("2.50"),
        antecipacao_solicitada=False
    )
    assert mdr == Decimal("25.00")
    assert ant == Decimal("0.00")
    assert net == Decimal("975.00")

    # Federal retentions without retention
    ret_disabled = calculate_federal_retentions(
        valor_bruto=Decimal("1000.00"),
        reter_impostos=False
    )
    assert ret_disabled["total_retencoes"] == Decimal("0.00")
    assert ret_disabled["valor_liquido_fiscal"] == Decimal("1000.00")

    # CRC16 Checksum check
    crc = compute_crc16_ccitt("000201010212")
    assert isinstance(crc, str)
    assert len(crc) == 4

    # Execute action with non-dict payload raising ValueError
    with pytest.raises(ValueError, match="Payload must be a dictionary."):
        execute_action("calcular_split_liquido", "not_a_dict", {})  # type: ignore

    # Execute action with unknown action defaulting safely
    fallback_res = execute_action("unknown_action_type", {"valor_bruto": 100.0}, {})
    assert fallback_res["status"] == "success"
    assert fallback_res["action"] == "calcular_split_liquido"