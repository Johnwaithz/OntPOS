from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Branch, User, Role
from integrations import mpesa
from integrations.models import MpesaSTKRequest


class _Resp:
    def __init__(self, data, ok=True):
        self._data, self.ok = data, ok

    def json(self):
        return self._data


@override_settings(MPESA_CONSUMER_KEY="k", MPESA_CONSUMER_SECRET="s",
                   MPESA_SHORTCODE="174379", MPESA_PASSKEY="p")
class StkQueryTests(TestCase):
    def test_query_states(self):
        with mock.patch.object(mpesa, "get_access_token", return_value="tok"), \
                mock.patch.object(mpesa.requests, "post") as post:
            post.return_value = _Resp({"errorCode": "500.001.1001",
                                       "errorMessage": "The transaction is being processed"})
            self.assertEqual(mpesa.query_stk_status("ws_CO_1")["state"], "pending")
            post.return_value = _Resp({"ResultCode": "0", "ResultDesc": "ok"})
            self.assertEqual(mpesa.query_stk_status("ws_CO_1")["state"], "success")
            post.return_value = _Resp({"ResultCode": "1032", "ResultDesc": "Request cancelled by user"})
            r = mpesa.query_stk_status("ws_CO_1")
            self.assertEqual((r["state"], r["description"]), ("failed", "Request cancelled by user"))

    def _setup(self):
        branch = Branch.objects.create(name="B", code="B1")
        user = User.objects.create_user("u", password="pw", role=Role.CASHIER, branch=branch)
        stk = MpesaSTKRequest.objects.create(checkout_request_id="ws_CO_9", branch=branch,
                                             phone="254700000000", amount=10)
        self.client.force_login(user)
        return stk

    @override_settings(MPESA_QUERY_FALLBACK=True)
    def test_status_view_uses_fallback(self):
        stk = self._setup()
        with mock.patch.object(mpesa, "query_stk_status",
                               return_value={"state": "success", "description": ""}) as q:
            resp = self.client.get(reverse("integrations:mpesa_status", args=["ws_CO_9"]))
        self.assertEqual(resp.json()["status"], "success")
        q.assert_called_once()
        stk.refresh_from_db()
        self.assertEqual(stk.status, "success")

    @override_settings(MPESA_QUERY_FALLBACK=False)
    def test_status_view_fallback_off_by_default(self):
        self._setup()
        with mock.patch.object(mpesa, "query_stk_status") as q:
            resp = self.client.get(reverse("integrations:mpesa_status", args=["ws_CO_9"]))
        self.assertEqual(resp.json()["status"], "pending")
        q.assert_not_called()
