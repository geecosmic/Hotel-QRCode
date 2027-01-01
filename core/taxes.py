"""VAT, consumption tax and service charge. Rates of 0 change nothing."""
from decimal import Decimal, ROUND_HALF_UP

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

LIMITS = [MinValueValidator(0), MaxValueValidator(50)]


def rate_field():
    return models.DecimalField(max_digits=5, decimal_places=2, default=0, validators=LIMITS)


class TaxRates(models.Model):
    vat_rate = rate_field()
    consumption_tax_rate = rate_field()
    service_charge_rate = rate_field()
    prices_include_tax = models.BooleanField(default=False)

    class Meta:
        abstract = True


class StayTaxes(TaxRates):
    """Each stay keeps the rates in force when the guest checked in."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self._state.adding:
            for name in ("vat_rate", "consumption_tax_rate",
                         "service_charge_rate", "prices_include_tax"):
                setattr(self, name, getattr(self.hotel, name))
        super().save(*args, **kwargs)

    def base_total(self):
        """Orders plus room charge, at the listed prices."""
        total = (self.requests.exclude(status="cancelled")
                 .aggregate(t=models.Sum("total_amount"))["t"] or Decimal("0"))
        registration = getattr(self, "registration", None)
        if registration:
            total += registration.room_charge
        return total

    @property
    def tax_breakdown(self):
        return self.charges_on(self.base_total())

    def charges_on(self, amount):
        """Tax and service charge on an amount, at this stay's rates."""
        def money(value):
            return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        base = Decimal(amount)
        sc = Decimal(self.service_charge_rate) / 100
        vat = Decimal(self.vat_rate) / 100
        ct = Decimal(self.consumption_tax_rate) / 100

        # VAT applies to price plus service charge; consumption tax to price only.
        net = base
        if self.prices_include_tax:
            net = base / (1 + sc + vat * (1 + sc) + ct)

        rows = [
            ("Service charge", self.service_charge_rate, money(net * sc)),
            ("VAT", self.vat_rate, money(net * (1 + sc) * vat)),
            ("Consumption tax", self.consumption_tax_rate, money(net * ct)),
        ]
        lines = [{"label": label, "rate": f"{Decimal(rate):.2f}".rstrip("0").rstrip("."), "amount": amount}
                 for label, rate, amount in rows if rate]
        charges = sum((line["amount"] for line in lines), Decimal("0"))

        if self.prices_include_tax:
            total, subtotal = money(base), money(base) - charges
        else:
            subtotal = money(base)
            total = subtotal + charges
        return {"subtotal": subtotal, "lines": lines, "total": total}

    def add_taxes(self, total):
        return self.tax_breakdown["total"]


def tax_summary(hotel, start):
    """Charges on stays checked out since the given date."""
    from .models import StaySession

    totals = {}
    stays = StaySession.objects.filter(hotel=hotel, status="checked_out",
                                     checked_out_at__date__gte=start)
    for stay in stays:
        for line in stay.tax_breakdown["lines"]:
            totals[line["label"]] = totals.get(line["label"], 0) + line["amount"]
    return list(totals.items())
