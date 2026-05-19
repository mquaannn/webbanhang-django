"""
VNPay Sandbox Payment Gateway Utility
Sandbox credentials from: https://sandbox.vnpayment.vn/devreg/
"""
import hashlib
import hmac
import urllib.parse
from datetime import datetime


class VNPay:
    """
    Utility class for VNPay payment gateway (sandbox).
    Reference: https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.md
    """

    def __init__(self, config: dict):
        self.tmn_code = config['VNPAY_TMN_CODE']
        self.secret_key = config['VNPAY_HASH_SECRET_KEY']
        self.payment_url = config.get('VNPAY_PAYMENT_URL', 'https://sandbox.vnpayment.vn/paymentv2/vpcpay.html')
        self.return_url = config['VNPAY_RETURN_URL']

    def get_payment_url(self, order_id: int, amount: int, order_desc: str, ip_addr: str = '127.0.0.1') -> str:
        """Build a signed redirect URL to VNPay payment page."""
        now = datetime.now()
        params = {
            'vnp_Version': '2.1.0',
            'vnp_Command': 'pay',
            'vnp_TmnCode': self.tmn_code,
            'vnp_Amount': amount * 100,            # VNPay expects amount * 100
            'vnp_CurrCode': 'VND',
            'vnp_TxnRef': str(order_id),
            'vnp_OrderInfo': order_desc,
            'vnp_OrderType': 'other',
            'vnp_Locale': 'vn',
            'vnp_ReturnUrl': self.return_url,
            'vnp_IpAddr': ip_addr,
            'vnp_CreateDate': now.strftime('%Y%m%d%H%M%S'),
        }

        # Sort params alphabetically and build query string
        sorted_params = sorted(params.items())
        query_string = urllib.parse.urlencode(sorted_params)
        secure_hash = self._hmac_sha512(self.secret_key, query_string)
        return f"{self.payment_url}?{query_string}&vnp_SecureHash={secure_hash}"

    def verify_return(self, params: dict) -> bool:
        """Verify the HMAC-SHA512 hash on VNPay's return data."""
        received_hash = params.get('vnp_SecureHash', '')
        filtered = {k: v for k, v in params.items()
                    if k not in ('vnp_SecureHash', 'vnp_SecureHashType')}
        sorted_params = sorted(filtered.items())
        query_string = urllib.parse.urlencode(sorted_params)
        expected_hash = self._hmac_sha512(self.secret_key, query_string)
        return hmac.compare_digest(expected_hash.lower(), received_hash.lower())

    @staticmethod
    def _hmac_sha512(key: str, data: str) -> str:
        return hmac.new(key.encode('utf-8'), data.encode('utf-8'), hashlib.sha512).hexdigest()
