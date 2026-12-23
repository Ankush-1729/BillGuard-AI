from app.integrations.pos.base import BasePosAdapter, NormalizedPosTransaction


class GenericWebhookPosAdapter(BasePosAdapter):
    provider_key = "generic_webhook"

    def normalize_transaction(self, raw: dict) -> NormalizedPosTransaction:
        status = str(raw.get("status", "completed")).lower()
        gross = float(raw.get("gross_amount", 0.0))
        refunded = float(raw.get("refunded_amount", 0.0))
        net = self.compute_net_amount(gross, refunded, status)
        return NormalizedPosTransaction(
            external_tx_id=str(raw["external_tx_id"]),
            gross_amount=gross,
            refunded_amount=refunded,
            net_amount=net,
            currency=str(raw.get("currency", "INR")),
            payment_method=str(raw.get("payment_method", "UPI")),
            status=status,
            occurred_at=self.parse_timestamp(raw.get("occurred_at")),
        )


class DemoPosProvider1Adapter(GenericWebhookPosAdapter):
    provider_key = "demo_pos_provider_1"


class DemoPosProvider2Adapter(GenericWebhookPosAdapter):
    provider_key = "demo_pos_provider_2"


ADAPTER_REGISTRY: dict[str, BasePosAdapter] = {
    "demo pos provider 1": DemoPosProvider1Adapter(),
    "demo pos provider 2": DemoPosProvider2Adapter(),
    "generic webhook": GenericWebhookPosAdapter(),
}


def get_pos_adapter(provider_name: str) -> BasePosAdapter:
    return ADAPTER_REGISTRY.get(provider_name.strip().lower(), GenericWebhookPosAdapter())
