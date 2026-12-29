"""Concurrency guarantees: no oversell and idempotent duplicate requests (BR-INV-04, BR-SAL-02)."""

import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from django.db import close_old_connections, connection
from django.test import TransactionTestCase

from accounts.models import User
from core.errors import InsufficientStock, OverpaymentRejected
from customers.services import create_customer
from inventory.models import StockBalance, StockMovement
from sales.models import Payment, Sale
from sales.services import add_payment, create_sale
from shops.models import Shop
from tests.helpers_sales import line, make_product, make_tenant


class SalesConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self) -> None:
        self.owner, self.shop = make_tenant("Baraka")
        self.product = make_product(
            self.shop,
            self.owner,
            "Shakar",
            retail="10000.00",
            stock="1.000",
        )

    def _run_two(self, first: Any, second: Any) -> list[Any]:
        barrier = threading.Barrier(2)
        results: list[Any] = [None, None]

        def worker(index: int, fn: Any) -> None:
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:
                    results[index] = ("ok", fn())
                except Exception as exc:
                    results[index] = ("error", exc)
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker, 0, first), pool.submit(worker, 1, second)]
            for future in futures:
                future.result()
        return results

    def _create(self, operation_id: UUID, quantity: str = "1") -> tuple[Sale, bool]:
        return create_sale(
            self.shop,
            self.owner,
            operation_id=operation_id,
            items=[line(self.product, quantity)],
            payments=[{"method": "cash", "amount": Decimal("10000.00")}],
        )

    def test_two_parallel_sales_of_last_unit_cannot_oversell(self) -> None:
        results = self._run_two(
            lambda: self._create(uuid4()),
            lambda: self._create(uuid4()),
        )
        outcomes = [result[0] for result in results]
        assert sorted(outcomes) == ["error", "ok"], results

        errors = [result[1] for result in results if result[0] == "error"]
        assert len(errors) == 1
        assert isinstance(errors[0], InsufficientStock)

        assert Sale.objects.filter(shop=self.shop).count() == 1
        assert StockMovement.objects.filter(shop=self.shop, movement_type="sale").count() == 1
        balance = StockBalance.objects.get(shop=self.shop, product=self.product)
        assert balance.quantity == Decimal("0.000")

        winner = next(result[1] for result in results if result[0] == "ok")
        assert isinstance(winner, tuple)
        sale = winner[0]
        assert sale.paid_amount == Decimal("10000.00")
        assert sale.outstanding == Decimal("0.00")

    def test_two_parallel_requests_with_same_operation_id_create_one_sale(self) -> None:
        operation_id = uuid4()
        results = self._run_two(
            lambda: self._create(operation_id),
            lambda: self._create(operation_id),
        )
        assert all(result[0] == "ok" for result in results), results

        outcomes = [result[1] for result in results]
        sale_ids = {str(sale.pk) for sale, _dedupe in outcomes}
        dedupe_flags = sorted(dedupe for _sale, dedupe in outcomes)
        assert len(sale_ids) == 1
        assert dedupe_flags == [False, True]

        assert Sale.objects.filter(shop=self.shop).count() == 1
        assert Payment.objects.filter(shop=self.shop).count() == 1
        assert StockMovement.objects.filter(shop=self.shop, movement_type="sale").count() == 1
        balance = StockBalance.objects.get(shop=self.shop, product=self.product)
        assert balance.quantity == Decimal("0.000")

    def test_two_parallel_payments_cannot_overpay(self) -> None:
        customer = create_customer(
            self.shop,
            self.owner,
            name="Aziz Karimov",
            phone="901234567",
        )
        sale, _ = create_sale(
            self.shop,
            self.owner,
            operation_id=uuid4(),
            customer_id=customer.pk,
            items=[line(self.product, "1")],
        )
        assert sale.outstanding == Decimal("10000.00")

        def pay() -> tuple[Sale, bool]:
            return add_payment(
                self.shop,
                self.owner,
                sale.pk,
                operation_id=uuid4(),
                method="cash",
                amount=Decimal("7000.00"),
            )

        results = self._run_two(pay, pay)
        outcomes = [result[0] for result in results]
        assert sorted(outcomes) == ["error", "ok"], results

        errors = [result[1] for result in results if result[0] == "error"]
        assert len(errors) == 1
        assert isinstance(errors[0], OverpaymentRejected)

        refreshed = Sale.objects.get(pk=sale.pk)
        assert refreshed.paid_amount == Decimal("7000.00")
        assert refreshed.outstanding == Decimal("3000.00")
        assert Payment.objects.filter(sale=sale).count() == 1

    def test_parallel_sales_across_two_shops_are_independent(self) -> None:
        owner_b, shop_b = make_tenant("Boshqa")
        product_b = make_product(
            shop_b,
            owner_b,
            "Tuz",
            retail="5000.00",
            stock="1.000",
        )

        def create_for(
            shop: Shop,
            owner: User,
            product: Any,
            amount: Decimal,
        ) -> tuple[Sale, bool]:
            return create_sale(
                shop,
                owner,
                operation_id=uuid4(),
                items=[line(product, "1")],
                payments=[{"method": "cash", "amount": amount}],
            )

        results = self._run_two(
            lambda: create_for(self.shop, self.owner, self.product, Decimal("10000.00")),
            lambda: create_for(shop_b, owner_b, product_b, Decimal("5000.00")),
        )
        assert all(result[0] == "ok" for result in results), results
        assert Sale.objects.filter(shop=self.shop).count() == 1
        assert Sale.objects.filter(shop=shop_b).count() == 1
        assert StockBalance.objects.get(shop=self.shop, product=self.product).quantity == Decimal(
            "0.000"
        )
        assert StockBalance.objects.get(shop=shop_b, product=product_b).quantity == Decimal("0.000")
