"""Site-independent tests for the Tenant Admin order register query policy."""

import unittest

from netryx.tenant_api.order_register_policy import ORDER_CONFIGS, normalize_order_query


class TestOrderRegisterPolicy(unittest.TestCase):
	def test_purchase_and_sales_types_are_normalized(self):
		self.assertEqual(ORDER_CONFIGS["purchase"][0], "Purchase Order")
		self.assertEqual(ORDER_CONFIGS["sales"][0], "Sales Order")
		self.assertEqual(normalize_order_query("purchase", " PO-1 ", "25", "0"), ("purchase", "PO-1", 25, 0))
		self.assertEqual(normalize_order_query("sales", None, 25, 50), ("sales", "", 25, 50))

	def test_caller_cannot_select_an_arbitrary_doctype(self):
		with self.assertRaises(ValueError):
			normalize_order_query("User", "", 25, 0)

	def test_invalid_search_and_pagination_are_rejected(self):
		for args in (
			("purchase", object(), 25, 0),
			("purchase", "x" * 121, 25, 0),
			("purchase", "", "many", 0),
			("purchase", "", 0, 0),
			("purchase", "", 101, 0),
			("purchase", "", 25, -1),
			("sales", "", 25, 1_000_001),
		):
			with self.subTest(args=args), self.assertRaises(ValueError):
				normalize_order_query(*args)


if __name__ == "__main__":
	unittest.main()
