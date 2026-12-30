from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from auditlog.models import HistoryEntry
from billing.models import Invoice
from inventory.models import InventoryMovement, Product
from inventory.services import consume_jobcard_inventory
from jobcards.models import CurrentPart, JobCard
from django.contrib.auth import get_user_model
from users.models import Role, RoleName
from vehicle_management.models import Car, TempCar


class JobCardReopenTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        User = get_user_model()
        admin_role, _ = Role.objects.get_or_create(name=RoleName.ADMIN)
        biller_role, _ = Role.objects.get_or_create(name=RoleName.BILLER)
        self.admin = User.objects.create_user(
            username="admin-reopen",
            email="admin-reopen@example.com",
            password="password123",
        )
        self.admin.roles.add(admin_role)
        self.biller = User.objects.create_user(
            username="biller-reopen",
            email="biller-reopen@example.com",
            password="password123",
        )
        self.biller.roles.add(biller_role)
        self.car = Car.objects.create(
            car_number="MH01TEST01",
            customer_name="Test Owner",
            customer_phone="9999999999",
        )
        self.temp_car = TempCar.objects.create(
            car=self.car,
            car_status=2,
        )
        self.product = Product.objects.create(
            name="Test Bumper Clip",
            hsn="8708",
            quantity=10,
            price=Decimal("100.00"),
            mrp=Decimal("100.00"),
            gst=Decimal("18.00"),
            cgst=Decimal("9.00"),
            sgst=Decimal("9.00"),
        )
        self.jobcard = JobCard.objects.create(
            car_id=str(self.temp_car.id),
            temp_car=self.temp_car,
            car_number=self.car.car_number,
            job_card_status=5,
            workflow_status=JobCard.WorkflowStatus.POST_DELIVERY_INSPECTION_PENDING,
            customer_name="Test Owner",
            customer_phone="9999999999",
            job_card_number=9901,
            gate_pass_pdf="https://example.com/gate.pdf",
            job_card_pdf="https://example.com/jc.pdf",
            post_delivery_checklist=[{"task": "Check"}],
            post_delivery_images=["https://example.com/img1.jpg"],
            post_delivery_completed_at=timezone.now(),
            post_delivery_completed_by="advisor@example.com",
        )
        self.current_part = CurrentPart.objects.create(
            job_card=self.jobcard,
            product=self.product,
            part_id=str(self.product.id),
            part_name=self.product.name,
            part_number="CLIP-01",
            quantity=3,
            mrp=Decimal("100.00"),
            sub_total=Decimal("300.00"),
            total_tax=Decimal("54.00"),
            amount=Decimal("354.00"),
            gst=Decimal("18.00"),
            cgst=Decimal("9.00"),
            sgst=Decimal("9.00"),
        )
        self.invoice = Invoice.objects.create(
            job_card=self.jobcard,
            invoice_series="SER",
            invoice_type="Tax Invoice",
            category="",
            invoice_number=5001,
            invoice_code="SER/5001",
            car_number=self.car.car_number,
            invoice_total=Decimal("354.00"),
            final_amount=Decimal("354.00"),
            invoice_url="https://example.com/inv.pdf",
        )
        consume_jobcard_inventory(self.jobcard, self.invoice)
        self.invoice.inventory_consumed_at = timezone.now()
        self.invoice.save(update_fields=["inventory_consumed_at", "updated_at"])
        self.product.refresh_from_db()
        self.jobcard.refresh_from_db()

    def test_non_admin_is_rejected(self):
        self.client.force_authenticate(user=self.biller)
        res = self.client.post(
            f"/api/compat/jobcards/{self.jobcard.id}/reopen/",
            {"targetStatus": 4, "restoreInventory": True},
            format="json",
        )
        self.assertEqual(res.status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 7)

    def test_invalid_target_status_is_rejected(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            f"/api/compat/jobcards/{self.jobcard.id}/reopen/",
            {"targetStatus": 5},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_reopen_restores_stock_and_is_idempotent(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            f"/api/compat/jobcards/{self.jobcard.id}/reopen/",
            {
                "targetStatus": 4,
                "restoreInventory": True,
                "reason": "Fix labour before re-invoicing",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(len(data["restoredMovements"]), 1)
        self.assertEqual(data["restoredMovements"][0]["restoredQuantity"], 3)
        self.assertEqual(data["restoredMovements"][0]["beforeQuantity"], 7)
        self.assertEqual(data["restoredMovements"][0]["afterQuantity"], 10)

        self.product.refresh_from_db()
        self.jobcard.refresh_from_db()
        self.invoice.refresh_from_db()
        self.temp_car.refresh_from_db()

        self.assertEqual(self.product.quantity, 10)
        self.assertEqual(self.jobcard.job_card_status, 4)
        self.assertEqual(
            self.jobcard.workflow_status,
            JobCard.WorkflowStatus.CUSTOMER_APPROVED,
        )
        self.assertIsNone(self.jobcard.inventory_consumed_at)
        self.assertIsNone(self.jobcard.inventory_consumed_by_id)
        self.assertIsNone(self.invoice.inventory_consumed_at)
        self.assertIsNone(self.jobcard.gate_pass_pdf)
        self.assertIsNone(self.jobcard.post_delivery_completed_at)
        self.assertEqual(self.temp_car.car_status, 1)

        adj = InventoryMovement.objects.filter(
            job_card=self.jobcard, movement_type=InventoryMovement.ADJUSTMENT
        )
        self.assertEqual(adj.count(), 1)
        self.assertEqual(adj.first().quantity_delta, 3)
        self.assertIn("Fix labour before re-invoicing", adj.first().note)

        # History entry written
        self.assertTrue(
            HistoryEntry.objects.filter(object_id=str(self.jobcard.id)).exists()
        )

        # Calling reopen a second time must not double-restore stock
        res2 = self.client.post(
            f"/api/compat/jobcards/{self.jobcard.id}/reopen/",
            {"targetStatus": 0, "restoreInventory": True},
            format="json",
        )
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.json()["restoredMovements"], [])
        self.product.refresh_from_db()
        self.jobcard.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)
        self.assertEqual(self.jobcard.job_card_status, 0)
        self.assertEqual(
            self.jobcard.workflow_status,
            JobCard.WorkflowStatus.JOB_CARD_CREATED,
        )
        self.assertIsNone(self.jobcard.job_card_pdf)

        # Re-consuming after reopen deducts stock cleanly once
        consume_jobcard_inventory(self.jobcard, self.invoice)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 7)

    def test_reopen_without_restore_leaves_stock_and_lock(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            f"/api/compat/jobcards/{self.jobcard.id}/reopen/",
            {"targetStatus": 4, "restoreInventory": False},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.product.refresh_from_db()
        self.jobcard.refresh_from_db()
        self.assertEqual(self.product.quantity, 7)
        self.assertIsNotNone(self.jobcard.inventory_consumed_at)
        self.assertEqual(self.jobcard.job_card_status, 4)
