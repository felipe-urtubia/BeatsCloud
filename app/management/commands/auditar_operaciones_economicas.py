"""Trusted host command; no provider requests or state changes."""
import json
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from app.subscription_economic_reconciliation import reconciliation_page


class Command(BaseCommand):
    help = "Read-only economic audit. Run only from an authorized server shell."

    def add_arguments(self, parser):
        parser.add_argument("--actor-id", type=int, required=True)
        parser.add_argument("--after-id", type=int, default=0)
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, *args, **options):
        try:
            result = reconciliation_page(actor_id=options["actor_id"],
                after_id=options["after_id"], limit=options["limit"])
        except ValidationError as exc:
            raise CommandError("Conciliacion no autorizada o parametros invalidos.") from exc
        self.stdout.write(json.dumps(result, ensure_ascii=True, sort_keys=True))
