"""
MoMo Sandbox Payment Gateway Utility
Sandbox credentials from: https://developers.momo.vn/#/docs/en/aiov2/?id=payment-method
"""
import hashlib
import hmac
import json
import uuid
import urllib.request


class MoMo:
    """
    Utility class for MoMo payment gateway (sandbox).
    Uses the capture-wallet (ATM/QR) payment method.
    Reference: https://developers.momo.vn/v3/vi/docs/payment/api/wallet/initiate
    """

    SANDBOX_ENDPOINT = 'https://test-payment.momo.vn/v2/gateway/api/create'

    def __init__(self, config: dict):
        self.partner_code = config['MOMO_PARTNER_CODE']
        self.access_key = config['MOMO_ACCESS_KEY']
        self.secret_key = config['MOMO_SECRET_KEY']
        self.return_url = config['MOMO_RETURN_URL']
        self.notify_url = config['MOMO_NOTIFY_URL']

    def get_payment_url(self, order_id: int, amount: int, order_desc: str) -> str:
        """
        Sends a payment request to MoMo sandbox and returns the redirect URL.
        Returns empty string on failure.
        """
        request_id = str(uuid.uuid4())
        order_ref = f"ORDER-{order_id}-{request_id[:8]}"
        extra_data = ''
        request_type = 'captureWallet'

        raw_signature = (
            f"accessKey={self.access_key}"
            f"&amount={amount}"
            f"&extraData={extra_data}"
            f"&ipnUrl={self.notify_url}"
            f"&orderId={order_ref}"
            f"&orderInfo={order_desc}"
            f"&partnerCode={self.partner_code}"
            f"&redirectUrl={self.return_url}"
            f"&requestId={request_id}"
            f"&requestType={request_type}"
        )
        signature = hmac.new(
            self.secret_key.encode('utf-8'),
            raw_signature.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()

        payload = {
            'partnerCode': self.partner_code,
            'accessKey': self.access_key,
            'requestId': request_id,
            'amount': amount,
            'orderId': order_ref,
            'orderInfo': order_desc,
            'redirectUrl': self.return_url,
            'ipnUrl': self.notify_url,
            'extraData': extra_data,
            'requestType': request_type,
            'signature': signature,
            'lang': 'vi',
        }

        try:
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(
                self.SANDBOX_ENDPOINT,
                data=data,
                headers={'Content-Type': 'application/json'},
                method='POST'
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode('utf-8'))
                return result.get('payUrl', '')
        except Exception:
            return ''

    def verify_return(self, params: dict) -> bool:
        """Verify the HMAC-SHA256 signature on MoMo's return/notify data."""
        received_sig = params.get('signature', '')

        raw_signature = (
            f"accessKey={self.access_key}"
            f"&amount={params.get('amount', '')}"
            f"&extraData={params.get('extraData', '')}"
            f"&message={params.get('message', '')}"
            f"&orderId={params.get('orderId', '')}"
            f"&orderInfo={params.get('orderInfo', '')}"
            f"&orderType={params.get('orderType', '')}"
            f"&partnerCode={params.get('partnerCode', '')}"
            f"&payType={params.get('payType', '')}"
            f"&requestId={params.get('requestId', '')}"
            f"&responseTime={params.get('responseTime', '')}"
            f"&resultCode={params.get('resultCode', '')}"
            f"&transId={params.get('transId', '')}"
        )
        expected = hmac.new(
            self.secret_key.encode('utf-8'),
            raw_signature.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, received_sig)
