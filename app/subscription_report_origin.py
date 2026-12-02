"""Read the original contract without fabricating a Webpay transaction."""


def report_snapshot(report):
    if report.payment_order_id is not None:
        return report.payment_order.subscription_snapshot
    return report.payment.suscripcion_snapshot


def report_started_at(report):
    if report.payment_order_id is not None:
        order = report.payment_order
        if order.status == "TEST_COMPLETED":
            return order.sandbox_completed_at
        return order.commercial_fulfilled_at
    return report.payment.fulfilled_at
