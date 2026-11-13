"""Applink status codes the integration must branch on.

Decide from `statusCode`, never from the HTTP status. `S` = success, `P` = partial
(in progress), `E` = error. S1000 with an unexpected `subscriptionStatus` is still S1000:
read the state field, not just the code.
"""

from enum import StrEnum

SUCCESS = "S1000"
# CaaS step 1 accepted: the OTP is on its way. NOTHING HAS BEEN CHARGED.
CAAS_OTP_SENT = "P1003"

ACK_BODY = {"statusCode": SUCCESS, "statusDetail": "Success"}


class ApplinkError(StrEnum):
    APP_NOT_ALLOWED_FOR_OPERATOR = "E1301"
    HOST_NOT_ALLOWED = "E1303"  # server egress IP not in the app's allowed host list
    PERMANENT_CHARGING_ERROR = "E1308"
    SERVICE_NOT_PROVISIONED = "E1309"
    MISSING_MANDATORY_FIELD = "E1312"
    AUTHENTICATION_FAILED = "E1313"
    TPS_LIMIT = "E1318"
    TPD_LIMIT = "E1319"
    INSUFFICIENT_BALANCE = "E1326"
    DUPLICATE_REQUEST = "E1337"  # externalTrxId already used: resolve the original charge
    NUMBER_NOT_WHITELISTED = "E1343"  # Limited Production only allows whitelisted numbers
    TEMPORARY_SYSTEM_ERROR = "E1603"
    INVALID_OTP = "E1850"  # re-prompt against the SAME reference
    OTP_EXPIRED = "E1851"  # transaction is dead; start fresh only if the user asks
    INVALID_REFERENCE = "E1855"
    INVALID_REQUEST = "E1856"


def is_success(code: str | None) -> bool:
    return code == SUCCESS


def is_pending(code: str | None) -> bool:
    return bool(code) and code.startswith("P")
