# Asaas PixSplit & Retenção Fiscal Auditor (ASAAS)

Automatiza o split dinâmico de comissões líquido de taxas MDR/antecipação no Asaas e calcula retenções federais (ISS, IRRF, CSLL, PIS, COFINS) em NFS-e emitidas via API.

- **Live Cloud Console & OAuth Install:** https://www.cronorio.com.br/platform-hub/apps/asaas/asaas-pixsplit-reten-o-fiscal-auditor
- **REST Execution Endpoint:** `https://www.cronorio.com.br/platform-hub/api/asaas/asaas-pixsplit-reten-o-fiscal-auditor/execute`
- **Webhook Receiver:** `https://www.cronorio.com.br/platform-hub/webhooks/asaas/asaas-pixsplit-reten-o-fiscal-auditor`
- **Commercial License (Stripe / PIX):** https://www.cronorio.com.br/venture-studio/apps/asaas-pixsplit-reten-o-fiscal-auditor/checkout.php?plan=Pro&amount=79

## Run Tests Locally
```bash
pytest test_handler.py -v
```
